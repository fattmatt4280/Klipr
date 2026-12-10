"""Tests for the server-side merge endpoint (app/merge.py + the
POST /merge handler + the worker "merge" job kind).

The editor uploads a voiceover once as an audio asset, then POST
/merge names the video (a finished render or a video asset) and the
audio asset. The worker fits the audio to the video duration and
muxes through the dub's mux_dub — the new audio REPLACES the video's
original audio, the video stream is copied, and the source is never
touched.

Stdlib unittest only, no DB, no network, no spend. ffmpeg calls are
mocked except the one real-ffmpeg test, which is skipped when ffmpeg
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
                               "mode": "replace"})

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
                 "mode": "mix"})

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


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                     "ffmpeg/ffprobe not installed")
class RealFfmpegMergeTests(unittest.TestCase):
    """One real end-to-end check of the actual ffmpeg filter strings:
    a 3s voiceover fitted to a 2s video, then muxed. Skipped without
    ffmpeg, like the dub's real-ffmpeg test."""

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


if __name__ == "__main__":
    unittest.main()
