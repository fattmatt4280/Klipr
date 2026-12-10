"""Tests for the server-side merge endpoint (app/merge.py + the
POST /merge handler + the worker "merge" job kind).

The editor uploads a voiceover once as an audio asset, then POST
/merge names the video (a finished render or a video asset) and the
audio asset. The worker fits the audio to the target duration and
muxes: mode="replace" swaps the video's audio out for the voiceover
(dub's mux_dub), mode="mix" mixes the voiceover over the original
audio (voiceover full volume, original ducked to 0.25). With
pad_video=true a voiceover longer than the video freezes the last
frame to extend the video (capped at 120s output) instead of
trimming the audio. The source is never touched.

Stdlib unittest only, no DB, no network, no spend. ffmpeg calls are
mocked except the real-ffmpeg tests, which are skipped when ffmpeg
is missing.
Run: python3 -m unittest discover -s tests -v
"""
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import unittest
import uuid
import wave
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import merge as mg
from app.step6 import BLUEPRINT_KEYS

USER = "11111111-1111-1111-1111-111111111111"
BRAND = "22222222-2222-2222-2222-222222222222"
PROJECT = "33333333-3333-3333-3333-333333333333"
RENDER = "44444444-4444-4444-4444-444444444444"
VIDEO_ASSET = "55555555-5555-5555-5555-555555555555"
AUDIO_ASSET = "66666666-6666-6666-6666-666666666666"
FINISHED_ASSET = "77777777-7777-7777-7777-777777777777"


def _fake_wav_bytes(seconds=1.0):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x00" * int(16000 * seconds))
    return buf.getvalue()


class FakeCursor:
    """Canned rows keyed by SQL substring; records every execute."""

    def __init__(self, render_row=None, asset_rows=None):
        self.render_row = render_row
        self.asset_rows = asset_rows or {}
        self.executes = []

    def execute(self, sql, params=None):
        self.executes.append((sql, params))
        return self

    def fetchone(self):
        sql, params = self.executes[-1]
        if "FROM renders" in sql:
            return self.render_row
        if "FROM assets WHERE id" in sql:
            return self.asset_rows.get(str(params[0]))
        if "INSERT INTO assets" in sql:
            return (FINISHED_ASSET,)
        return None

    def fetchall(self):
        return []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeConn:
    def __init__(self, cursor):
        self._cursor = cursor
        self.commits = 0
        self.rollbacks = 0

    def cursor(self):
        return self._cursor

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


class FakeStorage:
    def __init__(self, files, keep_dir):
        self.files = files  # rel_path -> local path
        self.keep_dir = keep_dir
        self.puts = []

    def get_path(self, rel_path):
        return self.files[rel_path]

    def put(self, user_id, brand_id, kind, filename, local_path):
        self.puts.append((user_id, brand_id, kind, filename))
        rel = f"merged/{filename}"
        dest = os.path.join(self.keep_dir, filename)
        shutil.copyfile(local_path, dest)
        self.files[rel] = dest
        return rel


def _video_row(status="active", kind="video_clip"):
    # _check_asset_owner row: id, brand_id, kind, category,
    # source_origin, production_method, hash, status, storage_path
    return (VIDEO_ASSET, BRAND, kind, "source_video", "authentic",
            "original", "hash", status, "video.mp4")


def _audio_row(status="active", kind="audio"):
    return (AUDIO_ASSET, BRAND, kind, "voice", "authentic",
            "original", "hash", status, "voice.wav")


def _render_row():
    # project_id, brand_id, asset_id, aspect_ratio, file_path
    return (PROJECT, BRAND, VIDEO_ASSET, "9:16", "render.mp4")


class ValidateMergeRequestTests(unittest.TestCase):
    def test_render_sourced_ok(self):
        out = mg.validate_merge_request(
            {"video_render_id": RENDER, "audio_asset_id": AUDIO_ASSET})
        self.assertEqual(out, {"video_render_id": RENDER,
                               "audio_asset_id": AUDIO_ASSET,
                               "mode": "replace", "pad_video": False})

    def test_mix_mode_accepted(self):
        out = mg.validate_merge_request(
            {"video_render_id": RENDER, "audio_asset_id": AUDIO_ASSET,
             "mode": "mix"})
        self.assertEqual(out["mode"], "mix")

    def test_pad_video_accepted(self):
        out = mg.validate_merge_request(
            {"video_render_id": RENDER, "audio_asset_id": AUDIO_ASSET,
             "pad_video": True})
        self.assertTrue(out["pad_video"])

    def test_pad_video_non_bool_rejected(self):
        with self.assertRaises(ValueError):
            mg.validate_merge_request(
                {"video_render_id": RENDER, "audio_asset_id": AUDIO_ASSET,
                 "pad_video": "true"})

    def test_asset_sourced_ok(self):
        out = mg.validate_merge_request(
            {"video_asset_id": VIDEO_ASSET, "audio_asset_id": AUDIO_ASSET})
        self.assertEqual(out["video_asset_id"], VIDEO_ASSET)
        self.assertEqual(out["mode"], "replace")

    def test_both_video_refs_rejected(self):
        with self.assertRaises(ValueError):
            mg.validate_merge_request(
                {"video_render_id": RENDER, "video_asset_id": VIDEO_ASSET,
                 "audio_asset_id": AUDIO_ASSET})

    def test_neither_video_ref_rejected(self):
        with self.assertRaises(ValueError):
            mg.validate_merge_request({"audio_asset_id": AUDIO_ASSET})

    def test_missing_audio_rejected(self):
        with self.assertRaises(ValueError):
            mg.validate_merge_request({"video_render_id": RENDER})

    def test_bad_uuid_rejected(self):
        with self.assertRaises(ValueError):
            mg.validate_merge_request(
                {"video_render_id": "not-a-uuid",
                 "audio_asset_id": AUDIO_ASSET})

    def test_unknown_mode_rejected(self):
        with self.assertRaises(ValueError):
            mg.validate_merge_request(
                {"video_render_id": RENDER, "audio_asset_id": AUDIO_ASSET,
                 "mode": "duck"})

    def test_non_dict_body_rejected(self):
        with self.assertRaises(ValueError):
            mg.validate_merge_request(["nope"])


class BlueprintTests(unittest.TestCase):
    def test_blueprint_has_all_keys(self):
        bp = mg.build_merge_blueprint()
        for key in BLUEPRINT_KEYS:
            self.assertIn(key, bp)
        self.assertEqual(bp["recipe_name"], "merge")
        self.assertTrue(bp["shot_list"])


class FitAudioTests(unittest.TestCase):
    def test_fit_builds_apad_atrim_command(self):
        calls = []

        def fake_run(cmd, timeout=300):
            calls.append(cmd)
            Path(cmd[-1]).write_bytes(b"x")
            return mock.Mock(returncode=0, stderr="")

        with mock.patch.object(mg.dub, "_run", side_effect=fake_run):
            with tempfile.TemporaryDirectory() as tmp:
                out = os.path.join(tmp, "fitted.wav")
                mg.fit_audio_to_duration("in.wav", 12.5, out)
        cmd = calls[0]
        self.assertIn("-vn", cmd)
        self.assertIn("apad,atrim=0:12.500", " ".join(cmd))
        self.assertIn("pcm_s16le", cmd)

    def test_fit_failure_raises(self):
        with mock.patch.object(
                mg.dub, "_run",
                return_value=mock.Mock(returncode=1, stderr="boom")):
            with self.assertRaises(mg.MergeError):
                mg.fit_audio_to_duration("in.wav", 5, "/tmp/nope.wav")

    def test_fit_bad_duration_raises(self):
        with self.assertRaises(mg.MergeError):
            mg.fit_audio_to_duration("in.wav", 0, "/tmp/nope.wav")


class MixTests(unittest.TestCase):
    def test_mix_builds_amix_command_with_ducked_original(self):
        calls = []

        def fake_run(cmd, timeout=600):
            calls.append(cmd)
            Path(cmd[-1]).write_bytes(b"x")
            return mock.Mock(returncode=0, stderr="")

        with mock.patch.object(mg.dub, "_run", side_effect=fake_run), \
             mock.patch.object(mg.dub, "probe_duration",
                               return_value=10.0), \
             mock.patch.object(mg.dub, "probe_has_audio",
                               return_value=True):
            with tempfile.TemporaryDirectory() as tmp:
                out = os.path.join(tmp, "mixed.mp4")
                mg.mux_mix("video.mp4", "voice.wav", out)
        cmd = calls[0]
        joined = " ".join(cmd)
        self.assertIn("volume=0.25", joined)
        self.assertIn("amix=inputs=2:normalize=0:duration=first", joined)
        self.assertIn("-c:v", cmd)
        self.assertIn("copy", cmd)
        self.assertIn("aac", cmd)

    def test_mix_degrades_to_replace_without_original_audio(self):
        with mock.patch.object(mg.dub, "probe_duration",
                               return_value=10.0), \
             mock.patch.object(mg.dub, "probe_has_audio",
                               return_value=False), \
             mock.patch.object(mg.dub, "mux_dub") as mux:
            mux.side_effect = lambda v, a, o, ffmpeg="ffmpeg": Path(o).write_bytes(b"m")
            with tempfile.TemporaryDirectory() as tmp:
                out = os.path.join(tmp, "mixed.mp4")
                mg.mux_mix("video.mp4", "voice.wav", out)
        mux.assert_called_once()
        self.assertEqual(mux.call_args[0][0], "video.mp4")
        self.assertEqual(mux.call_args[0][1], "voice.wav")

    def test_mix_failure_raises(self):
        with mock.patch.object(mg.dub, "probe_duration",
                               return_value=10.0), \
             mock.patch.object(mg.dub, "probe_has_audio",
                               return_value=True), \
             mock.patch.object(
                 mg.dub, "_run",
                 return_value=mock.Mock(returncode=1, stderr="boom")):
            with self.assertRaises(mg.MergeError):
                mg.mux_mix("video.mp4", "voice.wav", "/tmp/nope.mp4")


class PadVideoTests(unittest.TestCase):
    def test_pad_builds_tpad_command(self):
        calls = []

        def fake_run(cmd, timeout=600):
            calls.append(cmd)
            Path(cmd[-1]).write_bytes(b"x")
            return mock.Mock(returncode=0, stderr="")

        with mock.patch.object(mg.dub, "_run", side_effect=fake_run), \
             mock.patch.object(mg.dub, "probe_duration",
                               return_value=2.0):
            with tempfile.TemporaryDirectory() as tmp:
                out = os.path.join(tmp, "padded.mp4")
                mg.pad_video_to_duration("video.mp4", 3.0, out)
        cmd = calls[0]
        joined = " ".join(cmd)
        self.assertIn("tpad=stop_mode=clone:stop_duration=1.000", joined)
        self.assertIn("libx264", cmd)
        self.assertIn("-t", cmd)
        self.assertIn("3.000", cmd)

    def test_pad_bad_duration_raises(self):
        with self.assertRaises(mg.MergeError):
            mg.pad_video_to_duration("video.mp4", 0, "/tmp/nope.mp4")

    def test_pad_already_long_enough_raises(self):
        with mock.patch.object(mg.dub, "probe_duration",
                               return_value=5.0):
            with self.assertRaises(mg.MergeError):
                mg.pad_video_to_duration("video.mp4", 3.0, "/tmp/nope.mp4")

    def test_pad_failure_raises(self):
        with mock.patch.object(mg.dub, "probe_duration",
                               return_value=2.0), \
             mock.patch.object(
                 mg.dub, "_run",
                 return_value=mock.Mock(returncode=1, stderr="boom")):
            with self.assertRaises(mg.MergeError):
                mg.pad_video_to_duration("video.mp4", 3.0, "/tmp/nope.mp4")


class ExecuteMergeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.keep = tempfile.mkdtemp()
        self.video_file = os.path.join(self.tmp.name, "video.mp4")
        self.audio_file = os.path.join(self.tmp.name, "voice.wav")
        Path(self.video_file).write_bytes(b"fake-video")
        Path(self.audio_file).write_bytes(_fake_wav_bytes(3.0))

    def tearDown(self):
        self.tmp.cleanup()
        shutil.rmtree(self.keep, ignore_errors=True)

    def _run(self, payload, render_row=None, asset_rows=None):
        cur = FakeCursor(render_row=render_row, asset_rows=asset_rows)
        conn = FakeConn(cur)
        storage = FakeStorage({"render.mp4": self.video_file,
                               "video.mp4": self.video_file,
                               "voice.wav": self.audio_file}, self.keep)
        with mock.patch.object(mg.dub, "probe_duration",
                               return_value=10.0), \
             mock.patch.object(mg.dub, "probe_has_audio",
                               return_value=True), \
             mock.patch.object(mg, "fit_audio_to_duration",
                               return_value=os.path.join(
                                   self.tmp.name, "fitted.wav")) as fit, \
             mock.patch.object(mg.dub, "mux_dub") as mux:
            Path(os.path.join(self.tmp.name, "fitted.wav")).write_bytes(b"w")
            mux.side_effect = lambda v, a, o: Path(o).write_bytes(b"merged")
            out = mg.execute_merge(conn, storage, USER, payload)
        return out, cur, storage, fit, mux

    def test_render_sourced_happy_path(self):
        payload = {"video_render_id": RENDER, "audio_asset_id": AUDIO_ASSET,
                   "project_id": PROJECT, "brand_id": BRAND, "mode": "replace"}
        out, cur, storage, fit, mux = self._run(
            payload, render_row=_render_row(),
            asset_rows={AUDIO_ASSET: _audio_row()})
        self.assertEqual(out["project_id"], PROJECT)
        self.assertEqual(out["duration_sec"], 10.0)
        self.assertEqual(out["audio_asset_id"], AUDIO_ASSET)
        self.assertEqual(out["video_render_id"], RENDER)
        self.assertTrue(storage.puts)
        self.assertEqual(storage.puts[0][2], "finished_video")
        mux.assert_called_once()
        self.assertEqual(mux.call_args[0][0], self.video_file)
        sqls = " ".join(s for s, _ in cur.executes)
        self.assertIn("INSERT INTO assets", sqls)
        self.assertIn("INSERT INTO renders", sqls)
        self.assertIn("INSERT INTO asset_relationships", sqls)
        self.assertIn("version_of", sqls)

    def test_asset_sourced_happy_path(self):
        payload = {"video_asset_id": VIDEO_ASSET,
                   "audio_asset_id": AUDIO_ASSET,
                   "project_id": PROJECT, "brand_id": BRAND, "mode": "replace"}
        out, cur, storage, fit, mux = self._run(
            payload,
            asset_rows={VIDEO_ASSET: _video_row(), AUDIO_ASSET: _audio_row()})
        self.assertEqual(out["video_asset_id"], VIDEO_ASSET)
        self.assertIsNone(out["video_render_id"])

    def test_mix_mode_dispatches_to_mux_mix(self):
        payload = {"video_render_id": RENDER, "audio_asset_id": AUDIO_ASSET,
                   "project_id": PROJECT, "brand_id": BRAND, "mode": "mix"}
        cur = FakeCursor(render_row=_render_row(),
                         asset_rows={AUDIO_ASSET: _audio_row()})
        conn = FakeConn(cur)
        storage = FakeStorage({"render.mp4": self.video_file,
                               "voice.wav": self.audio_file}, self.keep)
        with mock.patch.object(mg.dub, "probe_duration",
                               return_value=10.0), \
             mock.patch.object(mg.dub, "probe_has_audio",
                               return_value=True), \
             mock.patch.object(mg, "fit_audio_to_duration",
                               return_value=os.path.join(
                                   self.tmp.name, "fitted.wav")) as fit, \
             mock.patch.object(mg, "mux_mix") as mix, \
             mock.patch.object(mg.dub, "mux_dub") as mux:
            Path(os.path.join(self.tmp.name, "fitted.wav")).write_bytes(b"w")
            mix.side_effect = lambda v, a, o, **kw: Path(o).write_bytes(b"mixed")
            out = mg.execute_merge(conn, storage, USER, payload)
        self.assertEqual(out["mode"], "mix")
        self.assertFalse(out["pad_video"])
        mix.assert_called_once()
        mux.assert_not_called()
        fit.assert_called_once()
        # Fit target is the video duration when no padding is asked for.
        self.assertAlmostEqual(fit.call_args[0][1], 10.0)

    def test_render_not_found(self):
        payload = {"video_render_id": RENDER, "audio_asset_id": AUDIO_ASSET,
                   "project_id": PROJECT, "brand_id": BRAND}
        with self.assertRaises(mg.MergeError):
            self._run(payload, render_row=None,
                      asset_rows={AUDIO_ASSET: _audio_row()})

    def test_audio_wrong_kind(self):
        payload = {"video_render_id": RENDER, "audio_asset_id": AUDIO_ASSET,
                   "project_id": PROJECT, "brand_id": BRAND}
        with self.assertRaises(mg.MergeError):
            self._run(payload, render_row=_render_row(),
                      asset_rows={AUDIO_ASSET: _audio_row(kind="video_clip")})

    def test_audio_quarantined(self):
        payload = {"video_render_id": RENDER, "audio_asset_id": AUDIO_ASSET,
                   "project_id": PROJECT, "brand_id": BRAND}
        with self.assertRaises(mg.MergeError):
            self._run(payload, render_row=_render_row(),
                      asset_rows={AUDIO_ASSET: _audio_row(status="quarantined")})

    def test_video_too_long(self):
        payload = {"video_render_id": RENDER, "audio_asset_id": AUDIO_ASSET,
                   "project_id": PROJECT, "brand_id": BRAND}
        cur = FakeCursor(render_row=_render_row(),
                         asset_rows={AUDIO_ASSET: _audio_row()})
        conn = FakeConn(cur)
        storage = FakeStorage({"render.mp4": self.video_file,
                               "voice.wav": self.audio_file}, self.keep)
        with mock.patch.object(mg.dub, "probe_duration",
                               return_value=121.0), \
             mock.patch.object(mg.dub, "probe_has_audio",
                               return_value=True):
            with self.assertRaises(mg.MergeError):
                mg.execute_merge(conn, storage, USER, payload)

    def test_audio_without_audio_stream(self):
        payload = {"video_render_id": RENDER, "audio_asset_id": AUDIO_ASSET,
                   "project_id": PROJECT, "brand_id": BRAND}
        cur = FakeCursor(render_row=_render_row(),
                         asset_rows={AUDIO_ASSET: _audio_row()})
        conn = FakeConn(cur)
        storage = FakeStorage({"render.mp4": self.video_file,
                               "voice.wav": self.audio_file}, self.keep)
        with mock.patch.object(mg.dub, "probe_duration",
                               return_value=10.0), \
             mock.patch.object(mg.dub, "probe_has_audio",
                               return_value=False):
            with self.assertRaises(mg.MergeError):
                mg.execute_merge(conn, storage, USER, payload)

    def test_missing_project_id(self):
        payload = {"video_render_id": RENDER, "audio_asset_id": AUDIO_ASSET,
                   "brand_id": BRAND}
        with self.assertRaises(mg.MergeError):
            self._run(payload, render_row=_render_row(),
                      asset_rows={AUDIO_ASSET: _audio_row()})


class PadExecuteTests(unittest.TestCase):
    """pad_video=true end-to-end through execute_merge with the ffmpeg
    stages mocked: padding only fires when the audio outlasts the
    video, and the 120s output cap is enforced before any ffmpeg runs."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.keep = tempfile.mkdtemp()
        self.video_file = os.path.join(self.tmp.name, "video.mp4")
        self.audio_file = os.path.join(self.tmp.name, "voice.wav")
        Path(self.video_file).write_bytes(b"fake-video")
        Path(self.audio_file).write_bytes(_fake_wav_bytes(3.0))

    def tearDown(self):
        self.tmp.cleanup()
        shutil.rmtree(self.keep, ignore_errors=True)

    def _run_pad(self, payload, video_dur=10.0, audio_dur=15.0):
        cur = FakeCursor(render_row=_render_row(),
                         asset_rows={AUDIO_ASSET: _audio_row()})
        conn = FakeConn(cur)
        storage = FakeStorage({"render.mp4": self.video_file,
                               "voice.wav": self.audio_file}, self.keep)

        def probe(path, ffprobe="ffprobe"):
            if path == self.audio_file:
                return audio_dur
            if path == self.video_file:
                return video_dur
            # The merged output file: the real probe would return the
            # target duration (padded, or the video length).
            if payload.get("pad_video") and audio_dur > video_dur:
                return audio_dur
            return video_dur

        fitted = os.path.join(self.tmp.name, "fitted.wav")
        padded = os.path.join(self.tmp.name, "padded.mp4")
        Path(fitted).write_bytes(b"w")
        Path(padded).write_bytes(b"p")
        with mock.patch.object(mg.dub, "probe_duration",
                               side_effect=probe), \
             mock.patch.object(mg.dub, "probe_has_audio",
                               return_value=True), \
             mock.patch.object(mg, "fit_audio_to_duration",
                               return_value=fitted) as fit, \
             mock.patch.object(mg, "pad_video_to_duration",
                               return_value=padded) as pad, \
             mock.patch.object(mg.dub, "mux_dub") as mux:
            mux.side_effect = lambda v, a, o: Path(o).write_bytes(b"merged")
            out = mg.execute_merge(conn, storage, USER, payload)
        return out, fit, pad, mux

    def test_pad_fires_when_audio_outlasts_video(self):
        payload = {"video_render_id": RENDER, "audio_asset_id": AUDIO_ASSET,
                   "project_id": PROJECT, "brand_id": BRAND,
                   "mode": "replace", "pad_video": True}
        out, fit, pad, mux = self._run_pad(payload)
        self.assertTrue(out["pad_video"])
        self.assertAlmostEqual(out["duration_sec"], 15.0)
        pad.assert_called_once()
        self.assertAlmostEqual(pad.call_args[0][1], 15.0)
        # The audio is fitted to the padded duration, and the mux
        # receives the padded video, not the source.
        self.assertAlmostEqual(fit.call_args[0][1], 15.0)
        self.assertTrue(mux.call_args[0][0].endswith("padded.mp4"))

    def test_pad_skipped_when_audio_fits(self):
        payload = {"video_render_id": RENDER, "audio_asset_id": AUDIO_ASSET,
                   "project_id": PROJECT, "brand_id": BRAND,
                   "mode": "replace", "pad_video": True}
        out, fit, pad, mux = self._run_pad(payload, video_dur=10.0,
                                           audio_dur=6.0)
        self.assertTrue(out["pad_video"])
        self.assertAlmostEqual(out["duration_sec"], 10.0)
        pad.assert_not_called()
        self.assertAlmostEqual(fit.call_args[0][1], 10.0)

    def test_pad_off_keeps_trim_behaviour(self):
        payload = {"video_render_id": RENDER, "audio_asset_id": AUDIO_ASSET,
                   "project_id": PROJECT, "brand_id": BRAND,
                   "mode": "replace", "pad_video": False}
        out, fit, pad, mux = self._run_pad(payload)
        self.assertFalse(out["pad_video"])
        pad.assert_not_called()
        self.assertAlmostEqual(fit.call_args[0][1], 10.0)

    def test_pad_over_cap_rejected(self):
        payload = {"video_render_id": RENDER, "audio_asset_id": AUDIO_ASSET,
                   "project_id": PROJECT, "brand_id": BRAND,
                   "mode": "replace", "pad_video": True}
        with self.assertRaises(mg.MergeError):
            self._run_pad(payload, video_dur=10.0, audio_dur=121.0)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                     "ffmpeg/ffprobe not installed")
class RealFfmpegMergeTests(unittest.TestCase):
    """Real end-to-end checks of the actual ffmpeg filter strings:
    a 3s voiceover fitted to a 2s video, then muxed; a mix of the
    voiceover over the original audio; and a padded merge where a 3s
    voiceover extends a 2s video to 3s. Skipped without ffmpeg, like
    the dub's real-ffmpeg test."""

    def _make_video(self, path, duration=2.0, with_audio=True):
        import subprocess
        cmd = ["ffmpeg", "-y", "-v", "error",
               "-f", "lavfi", "-i",
               f"testsrc=duration={duration}:size=320x576:rate=30"]
        if with_audio:
            cmd += ["-f", "lavfi", "-i",
                    f"sine=frequency=440:duration={duration}"]
        cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
        if with_audio:
            cmd += ["-c:a", "aac", "-shortest"]
        cmd += [path]
        subprocess.run(cmd, check=True, timeout=60)

    def _make_voiceover(self, path, duration=3.0, frequency=880):
        import subprocess
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
             "-i", f"sine=frequency={frequency}:duration={duration}",
             "-c:a", "pcm_s16le", path], check=True, timeout=60)

    def test_fit_and_mux_real(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = os.path.join(tmp, "video.mp4")
            wav = os.path.join(tmp, "voice.wav")
            fitted = os.path.join(tmp, "fitted.wav")
            merged = os.path.join(tmp, "merged.mp4")
            import subprocess
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                 "-i", "testsrc=duration=2:size=320x576:rate=30",
                 "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                 "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                 "-shortest", video], check=True, timeout=60)
            Path(wav).write_bytes(_fake_wav_bytes(3.0))
            mg.fit_audio_to_duration(wav, 2.0, fitted)
            self.assertAlmostEqual(mg.dub.probe_duration(fitted), 2.0,
                                   delta=0.1)
            mg.dub.mux_dub(video, fitted, merged)
            self.assertTrue(os.path.exists(merged))
            self.assertAlmostEqual(mg.dub.probe_duration(merged), 2.0,
                                   delta=0.15)
            self.assertTrue(mg.dub.probe_has_audio(merged))

    def test_mix_real(self):
        """Voiceover mixed over the original audio: 2s video with a
        440Hz tone + 2s 880Hz voiceover -> 2s output with audio."""
        with tempfile.TemporaryDirectory() as tmp:
            video = os.path.join(tmp, "video.mp4")
            wav = os.path.join(tmp, "voice.wav")
            fitted = os.path.join(tmp, "fitted.wav")
            merged = os.path.join(tmp, "mixed.mp4")
            self._make_video(video, duration=2.0, with_audio=True)
            self._make_voiceover(wav, duration=2.0)
            mg.fit_audio_to_duration(wav, 2.0, fitted)
            mg.mux_mix(video, fitted, merged)
            self.assertTrue(os.path.exists(merged))
            self.assertAlmostEqual(mg.dub.probe_duration(merged), 2.0,
                                   delta=0.15)
            self.assertTrue(mg.dub.probe_has_audio(merged))

    def test_mix_degrades_real_without_original_audio(self):
        """Video with no audio stream: mix falls back to replace."""
        with tempfile.TemporaryDirectory() as tmp:
            video = os.path.join(tmp, "video.mp4")
            wav = os.path.join(tmp, "voice.wav")
            fitted = os.path.join(tmp, "fitted.wav")
            merged = os.path.join(tmp, "mixed.mp4")
            self._make_video(video, duration=2.0, with_audio=False)
            self.assertFalse(mg.dub.probe_has_audio(video))
            self._make_voiceover(wav, duration=2.0)
            mg.fit_audio_to_duration(wav, 2.0, fitted)
            mg.mux_mix(video, fitted, merged)
            self.assertTrue(os.path.exists(merged))
            self.assertAlmostEqual(mg.dub.probe_duration(merged), 2.0,
                                   delta=0.15)
            self.assertTrue(mg.dub.probe_has_audio(merged))

    def test_pad_real(self):
        """Full execute_merge with real ffmpeg: 2s video + 3s
        voiceover with pad_video=true -> 3s merged video."""
        with tempfile.TemporaryDirectory() as tmp:
            keep = tempfile.mkdtemp()
            try:
                video = os.path.join(tmp, "video.mp4")
                wav = os.path.join(tmp, "voice.wav")
                self._make_video(video, duration=2.0, with_audio=True)
                self._make_voiceover(wav, duration=3.0)
                cur = FakeCursor(render_row=_render_row(),
                                 asset_rows={AUDIO_ASSET: _audio_row()})
                conn = FakeConn(cur)
                storage = FakeStorage({"render.mp4": video,
                                       "voice.wav": wav}, keep)
                payload = {"video_render_id": RENDER,
                           "audio_asset_id": AUDIO_ASSET,
                           "project_id": PROJECT, "brand_id": BRAND,
                           "mode": "replace", "pad_video": True}
                out = mg.execute_merge(conn, storage, USER, payload)
                self.assertTrue(out["pad_video"])
                self.assertAlmostEqual(out["duration_sec"], 3.0, delta=0.2)
                merged_path = storage.get_path(out["file_path"])
                self.assertTrue(os.path.exists(merged_path))
                self.assertAlmostEqual(
                    mg.dub.probe_duration(merged_path), 3.0, delta=0.2)
                self.assertTrue(mg.dub.probe_has_audio(merged_path))
            finally:
                shutil.rmtree(keep, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
