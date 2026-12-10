"""Tests for the swap voice dub (app/dub.py + the swap hook).

The dub runs after a swap completes, only when the job has a voice
picked, and replaces the clip's audio with the same words spoken in
that voice (faster-whisper transcription -> Voicebox TTS per segment
-> mux onto a copy of the finished video, video stream copied).
The original-audio video is always the deliverable: the dub is a
second asset, and any dub failure leaves the swap intact.

Stdlib unittest only, no DB, no network, no spend. ffmpeg calls and
the Voicebox client are mocked; the one real-ffmpeg test (track
build) is skipped when ffmpeg is missing.
Run: python3 -m unittest discover -s tests -v
"""
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import dub
from app.swap import validate_swap_request


def _fake_wav_bytes(seconds=1.0):
    # Minimal valid WAV (16kHz mono 16-bit silence) — enough for
    # probe_duration / ffprobe in the tests that use real ffmpeg.
    import struct
    import wave
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x00" * int(16000 * seconds))
    return buf.getvalue()


class FakeClient:
    """Voicebox stand-in: records calls, returns 1s of WAV per call."""
    def __init__(self, voices=("fatt_matt", "bella")):
        self.voices = list(voices)
        self.calls = []
        self.fail_speak = False

    def get_voices(self):
        return list(self.voices)

    def speak(self, text, voice):
        self.calls.append((text, voice))
        if self.fail_speak:
            raise dub.DubError("boom: TTS down")
        return _fake_wav_bytes(1.0)


class FakeStorage:
    def __init__(self, files, keep_dir):
        self.files = files  # rel_path -> local path
        self.keep_dir = keep_dir
        self.puts = []

    def get_path(self, rel_path):
        return self.files[rel_path]

    def put(self, user_id, brand_id, kind, filename, local_path):
        # Real LocalStorage copies into the store; the fake copies into
        # keep_dir (outside any TemporaryDirectory the code under test
        # deletes) so the stored file survives the call.
        import shutil
        self.puts.append((user_id, brand_id, kind, filename))
        rel = f"dubbed/{filename}"
        dest = os.path.join(self.keep_dir, filename)
        shutil.copyfile(local_path, dest)
        self.files[rel] = dest
        return rel


class FakeCursor:
    def __init__(self):
        self.statements = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        self.statements.append((sql, params))

    def fetchone(self):
        return ["dub-asset-id"]


class FakeConn:
    def __init__(self):
        self.cur = FakeCursor()
        self.commits = 0

    def cursor(self):
        return self.cur

    def commit(self):
        self.commits += 1


def _make_finished_video(tmpdir, with_audio=True):
    """A tiny real mp4 via ffmpeg (skipped by caller when ffmpeg is
    missing). 2s, 320x240, optional sine audio."""
    out = os.path.join(tmpdir, "finished.mp4")
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
           "-i", "color=c=black:s=320x240:d=2"]
    if with_audio:
        cmd += ["-f", "lavfi", "-i", "sine=frequency=440:d=2",
                "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-shortest"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg fixture failed: {res.stderr[:200]}")
    return out


class TestPureHelpers(unittest.TestCase):
    def test_fit_factor_fits(self):
        self.assertEqual(dub.fit_factor(1.0, 2.0), 1.0)
        self.assertEqual(dub.fit_factor(2.0, 2.0), 1.0)

    def test_fit_factor_speeds_up(self):
        self.assertAlmostEqual(dub.fit_factor(3.0, 2.0), 1.5)

    def test_fit_factor_capped_at_2x(self):
        self.assertEqual(dub.fit_factor(9.0, 2.0), 2.0)

    def test_fit_factor_bad_window(self):
        self.assertEqual(dub.fit_factor(5.0, 0), 1.0)

    def test_split_text_short(self):
        self.assertEqual(dub.split_text("hello world"), ["hello world"])

    def test_split_text_long_splits_on_words(self):
        text = " ".join(f"word{i}" for i in range(300))  # ~2000 chars
        chunks = dub.split_text(text)
        self.assertTrue(len(chunks) > 1)
        self.assertTrue(all(len(c) <= dub.SPEAK_CHUNK_CHARS for c in chunks))
        self.assertEqual(" ".join(chunks), text)

    def test_split_text_empty(self):
        self.assertEqual(dub.split_text(""), [])
        self.assertEqual(dub.split_text("   "), [])


class TestVoiceboxClient(unittest.TestCase):
    def _fake_urlopen(self, payload, status=200):
        resp = mock.MagicMock()
        resp.read.return_value = payload
        resp.__enter__.return_value = resp
        resp.__exit__.return_value = False
        return resp

    def test_speak_posts_voice_name_and_format(self):
        client = dub.VoiceboxClient("https://vb.example", "secret")
        seen = {}

        def fake_urlopen(req, timeout=None):
            seen["url"] = req.full_url
            seen["body"] = json.loads(req.data.decode())
            seen["auth"] = req.get_header("Authorization")
            return self._fake_urlopen(b"RIFF....")

        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            out = client.speak("hello", "fatt_matt")
        self.assertEqual(seen["url"], "https://vb.example/speak?format=wav")
        self.assertEqual(seen["body"], {"text": "hello", "voice": "fatt_matt"})
        self.assertEqual(seen["auth"], "Bearer secret")
        self.assertEqual(out, b"RIFF....")

    def test_get_voices_parses_names(self):
        client = dub.VoiceboxClient("https://vb.example", "secret")
        payload = json.dumps({"voices": [{"name": "bella"}, {"name": "fatt_matt"}]}).encode()
        with mock.patch("urllib.request.urlopen",
                        return_value=self._fake_urlopen(payload)):
            self.assertEqual(client.get_voices(), ["bella", "fatt_matt"])

    def test_speak_http_error_becomes_dub_error(self):
        import urllib.error
        client = dub.VoiceboxClient("https://vb.example", "secret")
        err = urllib.error.HTTPError("https://vb.example/speak", 401, "nope", {}, None)
        with mock.patch("urllib.request.urlopen", side_effect=err):
            with self.assertRaises(dub.DubError):
                client.speak("hello", "bella")


class TestRunDub(unittest.TestCase):
    def setUp(self):
        self.ffmpeg = subprocess.run(["which", "ffmpeg"],
                                     capture_output=True).returncode == 0
        if not self.ffmpeg:
            self.skipTest("ffmpeg not available")

    def _run(self, video_path, voice="fatt_matt", client=None,
             transcribe=None, secret="s3cr3t"):
        tmp = tempfile.mkdtemp()
        # Default to the fake client: a real VoiceboxClient would hit
        # the network, which these tests must never do.
        client = client if client is not None else FakeClient()
        storage = FakeStorage({"finished/swap.mp4": video_path}, tmp)
        conn = FakeConn()
        config = types.SimpleNamespace(
            voicebox_url="https://vb.example", voicebox_secret=secret,
            dub_model_dir=None)
        return dub.run_dub(
            conn, storage, "user-1", "brand-1", "project-1",
            "finished-asset-1", "finished/swap.mp4", voice, config,
            duration_sec=2.0, client=client,
            _transcribe=transcribe), storage, conn

    def test_no_voice_skips_without_touching_anything(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = _make_finished_video(tmp)
            result, storage, conn = self._run(video, voice="")
            self.assertEqual(result["status"], "skipped")
            self.assertEqual(storage.puts, [])
            self.assertEqual(conn.commits, 0)

    def test_no_voicebox_secret_fails_but_swap_intact(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = _make_finished_video(tmp)
            result, storage, conn = self._run(video, secret="")
            self.assertEqual(result["status"], "failed")
            self.assertIn("VOICEBOX_SECRET", result["error"])
            self.assertEqual(storage.puts, [])  # no dub asset stored

    def test_unknown_voice_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = _make_finished_video(tmp)
            client = FakeClient(voices=("bella",))
            result, _, _ = self._run(video, voice="nope", client=client)
            self.assertEqual(result["status"], "failed")
            self.assertIn("unknown voice", result["error"])

    def test_no_audio_track_skips(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = _make_finished_video(tmp, with_audio=False)
            result, storage, _ = self._run(video)
            self.assertEqual(result["status"], "skipped")
            self.assertIn("no audio", result["reason"])
            self.assertEqual(storage.puts, [])

    def test_no_speech_skips(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = _make_finished_video(tmp)
            result, storage, _ = self._run(
                video, transcribe=lambda *a, **k: [])
            self.assertEqual(result["status"], "skipped")
            self.assertIn("no speech", result["reason"])
            self.assertEqual(storage.puts, [])

    def test_happy_path_dubs_with_right_voice_and_stores_second_asset(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = _make_finished_video(tmp)
            client = FakeClient()
            segments = [{"start": 0.0, "end": 1.0, "text": "hello there"},
                        {"start": 1.0, "end": 2.0, "text": "dinner time"}]
            result, storage, conn = self._run(
                video, client=client,
                transcribe=lambda *a, **k: segments)
            self.assertEqual(result["status"], "completed")
            self.assertEqual(result["voice"], "fatt_matt")
            self.assertEqual(result["segments"], 2)
            self.assertEqual(result["asset_id"], "dub-asset-id")
            # TTS called once per segment, in the picked voice.
            self.assertEqual(client.calls,
                             [("hello there", "fatt_matt"),
                              ("dinner time", "fatt_matt")])
            # Exactly one extra asset stored, as a finished_video.
            self.assertEqual(len(storage.puts), 1)
            self.assertEqual(storage.puts[0][2], "finished_video")
            self.assertEqual(conn.commits, 1)
            # The dub file is a real mp4 whose video is intact.
            dub_path = storage.files[result["file_path"]]
            self.assertTrue(os.path.exists(dub_path))
            self.assertGreater(os.path.getsize(dub_path), 0)
            self.assertAlmostEqual(dub.probe_duration(dub_path), 2.0, places=1)
            self.assertTrue(dub.probe_has_audio(dub_path))
            # The original finished video is untouched.
            self.assertAlmostEqual(dub.probe_duration(video), 2.0, places=1)

    def test_transcription_failure_marks_failed_and_leaves_swap_intact(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = _make_finished_video(tmp)
            with open(video, "rb") as f:
                before = f.read()

            def boom(*a, **k):
                raise RuntimeError("whisper exploded")

            result, storage, conn = self._run(video, transcribe=boom)
            self.assertEqual(result["status"], "failed")
            self.assertIn("transcription failed", result["error"])
            self.assertEqual(storage.puts, [])
            self.assertEqual(conn.commits, 0)
            self.assertEqual(open(video, "rb").read(), before)

    def test_tts_failure_marks_failed_and_leaves_swap_intact(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = _make_finished_video(tmp)
            client = FakeClient()
            client.fail_speak = True
            result, storage, conn = self._run(
                video, client=client,
                transcribe=lambda *a, **k: [{"start": 0.0, "end": 1.0,
                                              "text": "hello"}])
            self.assertEqual(result["status"], "failed")
            self.assertIn("TTS", result["error"])
            self.assertEqual(storage.puts, [])
            self.assertEqual(conn.commits, 0)


class TestAttemptDubSafetyNet(unittest.TestCase):
    def test_unexpected_exception_becomes_failed_dict(self):
        def boom(*a, **k):
            raise RuntimeError("totally unexpected")

        with mock.patch.object(dub, "run_dub", side_effect=boom):
            result = dub.attempt_dub("conn", "storage", "u", "b", "p",
                                     "fin", "rel", "fatt_matt", "cfg")
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["voice"], "fatt_matt")
        self.assertIn("unexpected", result["error"])


class TestMuxUsesVideoCopy(unittest.TestCase):
    def test_mux_command_copies_video_and_keeps_audio(self):
        seen = {}

        def fake_run(cmd, timeout=None):
            seen["cmd"] = cmd
            res = mock.MagicMock()
            res.returncode = 0
            res.stderr = ""
            return res

        with mock.patch.object(dub, "_run", side_effect=fake_run), \
             mock.patch.object(dub, "probe_duration", return_value=5.0), \
             mock.patch("os.path.exists", return_value=True):
            dub.mux_dub("in.mp4", "dub.wav", "out.mp4")
        cmd = seen["cmd"]
        self.assertIn("-c:v", cmd)
        self.assertEqual(cmd[cmd.index("-c:v") + 1], "copy")
        self.assertIn("-c:a", cmd)
        self.assertNotIn("-an", cmd)


class TestValidationAlreadyCoversVoice(unittest.TestCase):
    def test_overlong_voice_still_rejected_at_validation(self):
        with self.assertRaises(ValueError):
            validate_swap_request(
                kind="character", lane="ugc",
                source_url="https://example.com/clip.mp4",
                character="Mila Bennett", voice="x" * 201)


if __name__ == "__main__":
    unittest.main()
