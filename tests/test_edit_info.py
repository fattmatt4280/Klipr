"""Tests for the read-only editor-info endpoints (app/edit_info.py +
GET /edit/options and GET /edit/video-info).

Scope is info only: the options payload must list what the server
can ACTUALLY do (real code paths), with text overlays, captions,
music, speed change, standalone crop and free zoom listed as
unavailable — never as available. Video info probes one owned video
via ffprobe (dub.probe_video_info, the single stream-level probe).

Stdlib unittest only, no DB, no network, no spend. ffmpeg calls are
mocked except the real-ffprobe tests, which are skipped when ffmpeg /
ffprobe is missing.
Run: python3 -m unittest discover -s tests -v
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import dub
from app import edit_info as ei

USER = "11111111-1111-1111-1111-111111111111"
BRAND = "22222222-2222-2222-2222-222222222222"
RENDER = "44444444-4444-4444-4444-444444444444"
VIDEO_ASSET = "55555555-5555-5555-5555-555555555555"


def _video_row(status="active", kind="video_clip"):
    # _check_asset_owner row: id, brand_id, kind, category,
    # source_origin, production_method, hash, status, storage_path
    return (VIDEO_ASSET, BRAND, kind, "source_video", "authentic",
            "original", "hash", status, "video.mp4")


class FakeCursor:
    """Canned rows keyed by SQL substring; records every execute."""

    def __init__(self, render_row=None, asset_rows=None):
        self.render_row = render_row
        self.asset_rows = asset_rows or {}
        self.executes = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        self.executes.append((sql, params))
        return self

    def fetchone(self):
        sql, params = self.executes[-1]
        if "FROM renders" in sql:
            return self.render_row
        if "FROM assets WHERE id" in sql:
            return self.asset_rows.get(str(params[0]))
        return None

    def fetchall(self):
        return []


class FakeConn:
    def __init__(self, cursor):
        self._cursor = cursor

    def cursor(self):
        return self._cursor

    def rollback(self):
        return None

    def commit(self):
        return None


class FakeStorage:
    def __init__(self, files):
        self.files = files  # rel_path -> local path

    def get_path(self, rel_path):
        return self.files[rel_path]


class OptionsTests(unittest.TestCase):
    def test_payload_shape(self):
        opts = ei.get_edit_options()
        self.assertEqual(opts["version"], "v1")
        self.assertIn("operations", opts)
        self.assertIn("unavailable", opts)
        self.assertIn("global_limits", opts)
        json.dumps(opts)  # must be JSON-serializable

    def test_available_ops_all_have_endpoint_and_code_path(self):
        opts = ei.get_edit_options()
        for op in opts["operations"]:
            self.assertTrue(op["available"], op["id"])
            self.assertTrue(op["endpoint"], op["id"])
            self.assertTrue(op["implemented_in"], op["id"])
            self.assertTrue(op["parameters"], op["id"])

    def test_expected_available_ids(self):
        ids = {op["id"] for op in ei.get_edit_options()["operations"]}
        for want in ("trim_moments", "voiceover_replace", "voiceover_mix",
                     "video_pad", "flip_horizontal", "effect_collage",
                     "effect_glitch", "photo_motion_zoom"):
            self.assertIn(want, ids)

    def test_unavailable_lists_what_is_truly_missing(self):
        # Text overlays, captions, music and free zoom are available
        # now through the composed edit job (POST /edit) — only speed
        # change and standalone crop remain genuinely unavailable.
        un = {u["id"]: u for u in ei.get_edit_options()["unavailable"]}
        for want in ("speed_change", "crop_standalone"):
            self.assertIn(want, un)
            self.assertFalse(un[want]["available"])
            self.assertTrue(un[want]["reason"], want)
        ops = {op["id"] for op in ei.get_edit_options()["operations"]}
        for now_available in ("text_overlay", "captions", "music",
                               "zoom_free", "edit_compose"):
            self.assertIn(now_available, ops)

    def test_merge_modes_match_merge_module(self):
        from app import merge as mg
        ops = {op["id"]: op for op in ei.get_edit_options()["operations"]}
        replace = ops["voiceover_replace"]
        mode_param = next(p for p in replace["parameters"] if p["name"] == "mode")
        self.assertEqual(sorted(mode_param["enum"]), sorted(mg.MERGE_MODES))

    def test_get_returns_a_copy(self):
        a = ei.get_edit_options()
        a["operations"].append({"id": "fake"})
        b = ei.get_edit_options()
        self.assertNotIn("fake", {op["id"] for op in b["operations"]})


class ValidateVideoInfoTests(unittest.TestCase):
    def test_render_sourced_ok(self):
        out = ei.validate_video_info_request({"video_render_id": [RENDER]})
        self.assertEqual(out, {"video_render_id": RENDER})

    def test_asset_sourced_ok(self):
        out = ei.validate_video_info_request({"video_asset_id": [VIDEO_ASSET]})
        self.assertEqual(out, {"video_asset_id": VIDEO_ASSET})

    def test_neither_rejected(self):
        with self.assertRaises(ValueError):
            ei.validate_video_info_request({})

    def test_both_rejected(self):
        with self.assertRaises(ValueError):
            ei.validate_video_info_request(
                {"video_render_id": [RENDER], "video_asset_id": [VIDEO_ASSET]})

    def test_bad_uuid_rejected(self):
        with self.assertRaises(ValueError):
            ei.validate_video_info_request({"video_render_id": ["nope"]})


class ResolveVideoSourceTests(unittest.TestCase):
    def _storage(self, tmp):
        video = os.path.join(tmp, "video.mp4")
        Path(video).write_bytes(b"fake")
        return FakeStorage({"video.mp4": video, "render.mp4": video})

    def test_render_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            cur = FakeCursor(render_row=("render.mp4",))
            kind, vid, path = ei.resolve_video_source(
                FakeConn(cur), self._storage(tmp), USER,
                {"video_render_id": RENDER})
            self.assertEqual((kind, vid), ("render", RENDER))
            self.assertTrue(path.endswith("video.mp4"))

    def test_render_not_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            cur = FakeCursor(render_row=None)
            with self.assertRaises(ei.EditInfoError) as ctx:
                ei.resolve_video_source(
                    FakeConn(cur), self._storage(tmp), USER,
                    {"video_render_id": RENDER})
            self.assertIn("not found for this user", str(ctx.exception))

    def test_render_without_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            cur = FakeCursor(render_row=(None,))
            with self.assertRaises(ei.EditInfoError):
                ei.resolve_video_source(
                    FakeConn(cur), self._storage(tmp), USER,
                    {"video_render_id": RENDER})

    def test_asset_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            cur = FakeCursor(asset_rows={VIDEO_ASSET: _video_row()})
            kind, vid, path = ei.resolve_video_source(
                FakeConn(cur), self._storage(tmp), USER,
                {"video_asset_id": VIDEO_ASSET})
            self.assertEqual((kind, vid), ("asset", VIDEO_ASSET))

    def test_asset_not_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            cur = FakeCursor(asset_rows={})
            with self.assertRaises(ei.EditInfoError) as ctx:
                ei.resolve_video_source(
                    FakeConn(cur), self._storage(tmp), USER,
                    {"video_asset_id": VIDEO_ASSET})
            self.assertIn("not found or not owned", str(ctx.exception))

    def test_asset_wrong_kind(self):
        with tempfile.TemporaryDirectory() as tmp:
            cur = FakeCursor(asset_rows={VIDEO_ASSET: _video_row(kind="audio")})
            with self.assertRaises(ei.EditInfoError) as ctx:
                ei.resolve_video_source(
                    FakeConn(cur), self._storage(tmp), USER,
                    {"video_asset_id": VIDEO_ASSET})
            self.assertIn("video_clip or finished_video", str(ctx.exception))

    def test_asset_not_active(self):
        with tempfile.TemporaryDirectory() as tmp:
            cur = FakeCursor(asset_rows={VIDEO_ASSET: _video_row(status="quarantined")})
            with self.assertRaises(ei.EditInfoError) as ctx:
                ei.resolve_video_source(
                    FakeConn(cur), self._storage(tmp), USER,
                    {"video_asset_id": VIDEO_ASSET})
            self.assertIn("not active", str(ctx.exception))

    def test_missing_file_on_storage(self):
        with tempfile.TemporaryDirectory() as tmp:
            cur = FakeCursor(render_row=("render.mp4",))
            storage = FakeStorage({"render.mp4": os.path.join(tmp, "gone.mp4")})
            with self.assertRaises(ei.EditInfoError) as ctx:
                ei.resolve_video_source(
                    FakeConn(cur), storage, USER, {"video_render_id": RENDER})
            self.assertIn("not found on backend storage", str(ctx.exception))


class ProbeVideoInfoTests(unittest.TestCase):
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

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                         "ffmpeg/ffprobe not available")
    def test_probe_real_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = os.path.join(tmp, "video.mp4")
            self._make_video(video, duration=2.0, with_audio=True)
            info = dub.probe_video_info(video)
            self.assertIsNotNone(info)
            self.assertAlmostEqual(info["duration_sec"], 2.0, places=1)
            self.assertEqual((info["width"], info["height"]), (320, 576))
            self.assertAlmostEqual(info["fps"], 30.0, places=1)
            self.assertEqual(info["video_codec"], "h264")
            self.assertTrue(info["has_audio"])
            self.assertEqual(info["audio_codec"], "aac")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                         "ffmpeg/ffprobe not available")
    def test_probe_video_without_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = os.path.join(tmp, "silent.mp4")
            self._make_video(video, duration=2.0, with_audio=False)
            info = dub.probe_video_info(video)
            self.assertIsNotNone(info)
            self.assertFalse(info["has_audio"])
            self.assertIsNone(info["audio_codec"])

    @unittest.skipUnless(shutil.which("ffprobe"), "ffprobe not available")
    def test_probe_missing_file_returns_none(self):
        self.assertIsNone(dub.probe_video_info("/nonexistent/nope.mp4"))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                         "ffmpeg/ffprobe not available")
    def test_video_info_for_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = os.path.join(tmp, "video.mp4")
            self._make_video(video, duration=2.0, with_audio=True)
            out = ei.video_info_for_path("render", RENDER, video)
            self.assertEqual(out["id"], RENDER)
            self.assertEqual(out["kind"], "render")
            self.assertAlmostEqual(out["duration_sec"], 2.0, places=1)
            self.assertEqual(out["file_size_bytes"], os.path.getsize(video))
            self.assertTrue(out["has_audio"])

    @unittest.skipUnless(shutil.which("ffprobe"), "ffprobe not available")
    def test_video_info_for_path_unprobbable_raises(self):
        with self.assertRaises(ei.EditInfoError):
            ei.video_info_for_path("render", RENDER, "/nonexistent/nope.mp4")


if __name__ == "__main__":
    unittest.main()
