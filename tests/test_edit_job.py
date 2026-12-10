"""Tests for the composed edit job (app/edit_job.py + POST /edit).

One edit spec (trim + zoom + text + captions + music) renders in a
single ffmpeg pass in the worker. The source is never touched; the
output is a new finished_video asset + render row, same as /merge.

Stdlib unittest only, no DB, no network, no spend. ffmpeg calls are
mocked except the real-ffmpeg tests, which are skipped when ffmpeg /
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

from app import edit_job as ej

USER = "11111111-1111-1111-1111-111111111111"
BRAND = "22222222-2222-2222-2222-222222222222"
PROJECT = "33333333-3333-3333-3333-333333333333"
RENDER = "44444444-4444-4444-4444-444444444444"
VIDEO_ASSET = "55555555-5555-5555-5555-555555555555"
MUSIC_ASSET = "66666666-6666-6666-6666-666666666666"
FINISHED_ASSET = "77777777-7777-7777-7777-777777777777"


def _video_row(status="active", kind="video_clip"):
    return (VIDEO_ASSET, BRAND, kind, "source_video", "authentic",
            "original", "hash", status, "video.mp4")


def _audio_row(status="active", kind="audio"):
    return (MUSIC_ASSET, BRAND, kind, "voice", "authentic",
            "original", "hash", status, "music.m4a")


class FakeCursor:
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
        if "INSERT INTO assets" in sql:
            return (FINISHED_ASSET,)
        if "INSERT INTO renders" in sql:
            return (RENDER,)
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
    def __init__(self, files, keep_dir):
        self.files = files
        self.keep_dir = keep_dir
        self.puts = []

    def get_path(self, rel_path):
        return self.files[rel_path]

    def put(self, user_id, brand_id, kind, filename, local_path):
        self.puts.append((user_id, brand_id, kind, filename))
        rel = f"edited/{filename}"
        dest = os.path.join(self.keep_dir, filename)
        shutil.copyfile(local_path, dest)
        self.files[rel] = dest
        return rel


class ValidateEditRequestTests(unittest.TestCase):
    def test_trim_only_render_sourced(self):
        out = ej.validate_edit_request(
            {"video_render_id": RENDER,
             "ops": [{"op": "trim", "start": 1, "end": 3}]})
        self.assertEqual(out["video_render_id"], RENDER)
        self.assertEqual(out["ops"], [{"op": "trim", "start": 1.0, "end": 3.0}])

    def test_full_spec(self):
        out = ej.validate_edit_request({
            "video_asset_id": VIDEO_ASSET,
            "ops": [
                {"op": "trim", "start": 0.5, "end": 8.5},
                {"op": "zoom", "from_factor": 1.0, "to_factor": 1.5},
                {"op": "text", "text": "SALE", "x": "center", "y": "top"},
                {"op": "captions", "segments": [
                    {"start": 0, "end": 2, "text": "hello"}]},
                {"op": "music", "music_asset_id": MUSIC_ASSET},
            ]})
        self.assertEqual(len(out["ops"]), 5)
        self.assertEqual(out["ops"][1]["from_factor"], 1.0)
        self.assertEqual(out["ops"][4]["volume"], 0.3)  # default

    def test_non_dict_rejected(self):
        with self.assertRaises(ValueError):
            ej.validate_edit_request(["nope"])

    def test_both_video_refs_rejected(self):
        with self.assertRaises(ValueError):
            ej.validate_edit_request(
                {"video_render_id": RENDER, "video_asset_id": VIDEO_ASSET,
                 "ops": [{"op": "trim", "start": 0, "end": 1}]})

    def test_neither_video_ref_rejected(self):
        with self.assertRaises(ValueError):
            ej.validate_edit_request(
                {"ops": [{"op": "trim", "start": 0, "end": 1}]})

    def test_empty_ops_rejected(self):
        with self.assertRaises(ValueError):
            ej.validate_edit_request({"video_render_id": RENDER, "ops": []})

    def test_unknown_op_rejected(self):
        with self.assertRaises(ValueError):
            ej.validate_edit_request(
                {"video_render_id": RENDER,
                 "ops": [{"op": "rotate", "angle": 90}]})

    def test_two_trims_rejected(self):
        with self.assertRaises(ValueError):
            ej.validate_edit_request(
                {"video_render_id": RENDER, "ops": [
                    {"op": "trim", "start": 0, "end": 1},
                    {"op": "trim", "start": 2, "end": 3}]})

    def test_trim_end_before_start_rejected(self):
        with self.assertRaises(ValueError):
            ej.validate_edit_request(
                {"video_render_id": RENDER,
                 "ops": [{"op": "trim", "start": 3, "end": 1}]})

    def test_zoom_factor_out_of_range(self):
        with self.assertRaises(ValueError):
            ej.validate_edit_request(
                {"video_render_id": RENDER,
                 "ops": [{"op": "zoom", "factor": 3.0}]})

    def test_zoom_needs_factor_or_pair(self):
        with self.assertRaises(ValueError):
            ej.validate_edit_request(
                {"video_render_id": RENDER,
                 "ops": [{"op": "zoom", "from_factor": 1.0}]})

    def test_text_too_long(self):
        with self.assertRaises(ValueError):
            ej.validate_edit_request(
                {"video_render_id": RENDER,
                 "ops": [{"op": "text", "text": "x" * 201}]})

    def test_text_newline_rejected(self):
        with self.assertRaises(ValueError):
            ej.validate_edit_request(
                {"video_render_id": RENDER,
                 "ops": [{"op": "text", "text": "line1\nline2"}]})

    def test_bad_color_rejected(self):
        with self.assertRaises(ValueError):
            ej.validate_edit_request(
                {"video_render_id": RENDER,
                 "ops": [{"op": "text", "text": "hi", "color": "red"}]})

    def test_text_color_round_trip(self):
        """Dec 9 live bug: the validator stored color as 0xFFFFFF and
        the worker then re-validated the stored spec and rejected its
        own value. The stored spec must keep the canonical # form and
        re-validate cleanly."""
        body = {"video_render_id": RENDER,
                "ops": [{"op": "text", "text": "hi", "color": "#ffffff"}]}
        cleaned = ej.validate_edit_request(body)
        self.assertEqual(cleaned["ops"][0]["color"], "#FFFFFF")
        revalidated = ej.validate_edit_request(cleaned)
        self.assertEqual(revalidated["ops"][0]["color"], "#FFFFFF")

    def test_captions_color_round_trip(self):
        """Same round-trip as text, for the captions op."""
        body = {"video_render_id": RENDER,
                "ops": [{"op": "captions", "segments": [
                    {"start": 0, "end": 1, "text": "hi"}],
                    "color": "#FFFFFF"}]}
        cleaned = ej.validate_edit_request(body)
        self.assertEqual(cleaned["ops"][0]["color"], "#FFFFFF")
        revalidated = ej.validate_edit_request(cleaned)
        self.assertEqual(revalidated["ops"][0]["color"], "#FFFFFF")

    def test_captions_too_many_segments(self):
        segs = [{"start": i, "end": i + 0.5, "text": "x"}
                for i in range(51)]
        with self.assertRaises(ValueError):
            ej.validate_edit_request(
                {"video_render_id": RENDER,
                 "ops": [{"op": "captions", "segments": segs}]})

    def test_music_missing_asset_rejected(self):
        with self.assertRaises(ValueError):
            ej.validate_edit_request(
                {"video_render_id": RENDER,
                 "ops": [{"op": "music", "volume": 0.3}]})

    def test_music_volume_out_of_range(self):
        with self.assertRaises(ValueError):
            ej.validate_edit_request(
                {"video_render_id": RENDER,
                 "ops": [{"op": "music", "music_asset_id": MUSIC_ASSET,
                          "volume": 2.0}]})


class DrawtextTests(unittest.TestCase):
    def test_escape(self):
        self.assertEqual(ej._escape_drawtext("a:b%c,d'e\\f"),
                         "a\\:b\\%c\\,d\\'e\\\\f")

    def test_pos_expr_presets(self):
        self.assertEqual(ej._pos_expr("center", "x", "w"), "(w-text_w)/2")
        self.assertEqual(ej._pos_expr("right", "x", "w"), "w-text_w-20")
        self.assertEqual(ej._pos_expr("bottom", "y", "h"), "h-text_h-20")
        self.assertEqual(ej._pos_expr(0.25, "x", "w"), "0.250*(w-text_w)")

    def test_drawtext_filter_timed(self):
        f = ej._drawtext_filter("SALE", 64, "#FFFFFF", "center", "top",
                                False, "/fonts/Anton.ttf", 1.0, 3.0)
        self.assertIn("fontfile=/fonts/Anton.ttf", f)
        self.assertIn("text='SALE'", f)
        self.assertIn("fontsize=64", f)
        self.assertIn("fontcolor=0xFFFFFF", f)
        self.assertIn("enable='between(t,1.000,3.000)'", f)
        self.assertNotIn("box=1", f)

    def test_drawtext_filter_box(self):
        f = ej._drawtext_filter("hi", 48, "#FFFFFF", "center", "bottom",
                                True, "/fonts/Anton.ttf")
        self.assertIn("box=1", f)
        self.assertIn("fontcolor=0xFFFFFF", f)
        self.assertIn("boxcolor=black@0.5", f)


class BuildFilterTests(unittest.TestCase):
    FONT = "/fonts/Anton.ttf"

    def test_trim_only(self):
        filt, vmap, amap, reenc = ej.build_edit_filter(
            [{"op": "trim", "start": 1.0, "end": 3.0}],
            320, 576, 2.0, True, self.FONT)
        self.assertIn("trim=start=1.000:end=3.000", filt)
        self.assertIn("setpts=PTS-STARTPTS", filt)
        self.assertTrue(reenc)
        self.assertEqual((vmap, amap), ("[vout]", "[aout]"))

    def test_zoom_static(self):
        filt, _, _, _ = ej.build_edit_filter(
            [{"op": "zoom", "factor": 1.5, "focus_x": 0.5, "focus_y": 0.4}],
            320, 576, 2.0, True, self.FONT)
        self.assertIn("scale=480:864", filt)
        self.assertIn("crop=320:576", filt)

    def test_zoom_animated(self):
        filt, _, _, _ = ej.build_edit_filter(
            [{"op": "zoom", "from_factor": 1.0, "to_factor": 1.5,
              "focus_x": 0.5, "focus_y": 0.5}],
            320, 576, 4.0, True, self.FONT)
        self.assertIn("scale=eval=frame:w='320*(1.000+(1.500-1.000)*t/4.000)'", filt)

    def test_music_only_copies_video(self):
        filt, vmap, amap, reenc = ej.build_edit_filter(
            [{"op": "music", "music_asset_id": MUSIC_ASSET, "volume": 0.3}],
            320, 576, 2.0, True, self.FONT)
        self.assertIn("amix=inputs=2:normalize=0", filt)
        self.assertFalse(reenc)
        self.assertEqual(vmap, "0:v")

    def test_music_no_original_audio(self):
        filt, _, amap, _ = ej.build_edit_filter(
            [{"op": "music", "music_asset_id": MUSIC_ASSET, "volume": 0.3}],
            320, 576, 2.0, False, self.FONT)
        self.assertNotIn("amix", filt)
        self.assertEqual(amap, "[aout]")

    def test_canonical_order_regardless_of_list_order(self):
        filt, _, _, _ = ej.build_edit_filter(
            [{"op": "music", "music_asset_id": MUSIC_ASSET, "volume": 0.3},
             {"op": "text", "text": "hi", "font_size": 48, "color": "#FFFFFF",
              "x": "center", "y": "bottom", "box": False},
             {"op": "trim", "start": 0.0, "end": 2.0}],
            320, 576, 2.0, True, self.FONT)
        self.assertLess(filt.index("trim="), filt.index("drawtext="))
        self.assertLess(filt.index("drawtext="), filt.index("amix="))


class ExecuteEditTests(unittest.TestCase):
    def _setup(self, tmp, render_row=None, asset_rows=None):
        video = os.path.join(tmp, "video.mp4")
        Path(video).write_bytes(b"fake")
        music = os.path.join(tmp, "music.mp3")
        Path(music).write_bytes(b"fake")
        storage = FakeStorage({"video.mp4": video, "music.m4a": music}, tmp)
        cur = FakeCursor(render_row=render_row, asset_rows=asset_rows)
        return FakeConn(cur), storage

    def test_missing_project_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            conn, storage = self._setup(tmp)
            with self.assertRaises(ej.EditError):
                ej.execute_edit(conn, storage, USER,
                                {"video_render_id": RENDER,
                                 "ops": [{"op": "trim", "start": 0, "end": 1}]})

    def test_render_not_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            conn, storage = self._setup(tmp, render_row=None)
            with self.assertRaises(ej.EditError):
                ej.execute_edit(conn, storage, USER,
                                {"video_render_id": RENDER, "project_id": PROJECT,
                                 "brand_id": BRAND,
                                 "ops": [{"op": "trim", "start": 0, "end": 1}]})

    def test_music_wrong_kind(self):
        with tempfile.TemporaryDirectory() as tmp:
            conn, storage = self._setup(
                tmp, asset_rows={VIDEO_ASSET: _video_row(),
                                 MUSIC_ASSET: _audio_row(kind="video_clip")})
            with self.assertRaises(ej.EditError) as ctx:
                ej.execute_edit(conn, storage, USER,
                                {"video_asset_id": VIDEO_ASSET, "project_id": PROJECT,
                                 "brand_id": BRAND,
                                 "ops": [{"op": "music", "music_asset_id": MUSIC_ASSET}]})
            self.assertIn("audio asset", str(ctx.exception))

    def test_music_quarantined(self):
        with tempfile.TemporaryDirectory() as tmp:
            conn, storage = self._setup(
                tmp, asset_rows={VIDEO_ASSET: _video_row(),
                                 MUSIC_ASSET: _audio_row(status="quarantined")})
            with self.assertRaises(ej.EditError) as ctx:
                ej.execute_edit(conn, storage, USER,
                                {"video_asset_id": VIDEO_ASSET, "project_id": PROJECT,
                                 "brand_id": BRAND,
                                 "ops": [{"op": "music", "music_asset_id": MUSIC_ASSET}]})
            self.assertIn("not active", str(ctx.exception))


class RealFfmpegEditTests(unittest.TestCase):
    def _make_video(self, path, duration=4.0, with_audio=True):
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

    def _make_music(self, path, duration=4.0, frequency=880):
        import subprocess
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
             "-i", f"sine=frequency={frequency}:duration={duration}",
             "-c:a", "aac", path], check=True, timeout=60)

    def _run_edit(self, tmp, ops, with_audio=True, duration=4.0,
                  round_trip=False):
        video = os.path.join(tmp, "video.mp4")
        self._make_video(video, duration=duration, with_audio=with_audio)
        music = os.path.join(tmp, "music.m4a")
        self._make_music(music, duration=duration)
        storage = FakeStorage({"video.mp4": video, "music.m4a": music}, tmp)
        render_row = (PROJECT, BRAND, VIDEO_ASSET, "9:16", "video.mp4")
        cur = FakeCursor(render_row=render_row,
                         asset_rows={VIDEO_ASSET: _video_row(),
                                     MUSIC_ASSET: _audio_row()})
        body = {"video_render_id": RENDER, "ops": ops}
        if round_trip:
            # Live path exactly: the handler validates and stores the
            # cleaned spec; the worker re-validates that stored spec.
            # This is what failed live on Dec 9 for text/captions.
            body = ej.validate_edit_request(body)
        body.update({"project_id": PROJECT, "brand_id": BRAND})
        out = ej.execute_edit(FakeConn(cur), storage, USER, body)
        return out, storage

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                         "ffmpeg/ffprobe not available")
    def test_trim_plus_text_real(self):
        """Trim + text overlay, one pass: output ~2s, has audio."""
        from app import dub
        with tempfile.TemporaryDirectory() as tmp:
            out, storage = self._run_edit(tmp, [
                {"op": "trim", "start": 0.5, "end": 2.5},
                {"op": "text", "text": "SALE", "font_size": 48,
                 "color": "#FFFFFF", "x": "center", "y": "top"},
            ])
            self.assertAlmostEqual(out["duration_sec"], 2.0, places=1)
            info = dub.probe_video_info(storage.get_path(out["file_path"]))
            self.assertIsNotNone(info)
            self.assertEqual((info["width"], info["height"]), (320, 576))
            self.assertTrue(info["has_audio"])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                         "ffmpeg/ffprobe not available")
    def test_trim_zoom_captions_music_real(self):
        """Trim + animated zoom + captions + music mix, one pass."""
        from app import dub
        with tempfile.TemporaryDirectory() as tmp:
            out, storage = self._run_edit(tmp, [
                {"op": "trim", "start": 0.0, "end": 3.0},
                {"op": "zoom", "from_factor": 1.0, "to_factor": 1.5,
                 "focus_x": 0.5, "focus_y": 0.5},
                {"op": "captions", "segments": [
                    {"start": 0, "end": 1.5, "text": "hello"},
                    {"start": 1.5, "end": 3.0, "text": "world"}]},
                {"op": "music", "music_asset_id": MUSIC_ASSET, "volume": 0.3},
            ])
            self.assertAlmostEqual(out["duration_sec"], 3.0, places=1)
            info = dub.probe_video_info(storage.get_path(out["file_path"]))
            self.assertIsNotNone(info)
            self.assertTrue(info["has_audio"])
            self.assertEqual(info["audio_codec"], "aac")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                         "ffmpeg/ffprobe not available")
    def test_trim_past_duration_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ej.EditError) as ctx:
                self._run_edit(tmp, [
                    {"op": "trim", "start": 0, "end": 99},
                ], duration=4.0)
            self.assertIn("past the video duration", str(ctx.exception))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                         "ffmpeg/ffprobe not available")
    def test_text_edit_round_trip_real(self):
        """Dec 9 live bug, end to end: trim + text through the exact
        handler -> stored spec -> worker path. Failed live with
        'color must be a #RRGGBB hex string' before the fix."""
        from app import dub
        with tempfile.TemporaryDirectory() as tmp:
            out, storage = self._run_edit(tmp, [
                {"op": "trim", "start": 0.5, "end": 2.5},
                {"op": "text", "text": "SALE", "font_size": 48,
                 "color": "#FFFFFF", "x": "center", "y": "top"},
            ], round_trip=True)
            self.assertAlmostEqual(out["duration_sec"], 2.0, places=1)
            info = dub.probe_video_info(storage.get_path(out["file_path"]))
            self.assertIsNotNone(info)
            self.assertTrue(info["has_audio"])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                         "ffmpeg/ffprobe not available")
    def test_captions_edit_round_trip_real(self):
        """Same live round-trip as text, for captions."""
        from app import dub
        with tempfile.TemporaryDirectory() as tmp:
            out, storage = self._run_edit(tmp, [
                {"op": "trim", "start": 0.0, "end": 3.0},
                {"op": "captions", "segments": [
                    {"start": 0, "end": 1.5, "text": "hello"},
                    {"start": 1.5, "end": 3.0, "text": "world"}]},
            ], round_trip=True)
            self.assertAlmostEqual(out["duration_sec"], 3.0, places=1)
            info = dub.probe_video_info(storage.get_path(out["file_path"]))
            self.assertIsNotNone(info)
            self.assertTrue(info["has_audio"])


class McpManifestTests(unittest.TestCase):
    def test_manifest_is_valid_json_with_six_tools(self):
        manifest_path = ROOT / "app" / "mcp_tools.json"
        with open(manifest_path) as f:
            manifest = json.load(f)
        self.assertEqual(manifest["version"], "v2")
        names = [t["name"] for t in manifest["tools"]]
        self.assertEqual(names, ["edit_list_options", "edit_video_info",
                                 "edit_submit", "wan_generate",
                                 "edit_job_status",
                                 "edit_download_result"])
        for tool in manifest["tools"]:
            self.assertTrue(tool["description"], tool["name"])
            self.assertIn("inputSchema", tool)
            self.assertIn("endpoint", tool)

    def test_wan_generate_schema_matches_validator(self):
        """The wan_generate manifest entry must match the real
        POST /wan/generate contract (app/wan.py): same fields,
        same limits, same defaults — 720P, not the API's 1080P."""
        from app import wan as wn
        manifest_path = ROOT / "app" / "mcp_tools.json"
        with open(manifest_path) as f:
            manifest = json.load(f)
        tool = next(t for t in manifest["tools"] if t["name"] == "wan_generate")
        self.assertEqual(tool["endpoint"], {"method": "POST",
                                            "path": "/wan/generate"})
        schema = tool["inputSchema"]
        self.assertEqual(schema["required"], ["prompt"])
        self.assertEqual(schema["type"], "object")
        props = schema["properties"]
        # Every field the validator accepts is in the schema, with
        # the validator's own limits and defaults.
        duration = props["duration"]
        self.assertEqual((duration["minimum"], duration["maximum"],
                          duration["default"]),
                         (wn.MIN_DURATION_SEC, wn.MAX_DURATION_SEC,
                          wn.DEFAULT_DURATION_SEC))
        resolution = props["resolution"]
        self.assertEqual(sorted(resolution["enum"]), sorted(wn.RESOLUTIONS))
        self.assertEqual(resolution["default"], wn.DEFAULT_RESOLUTION)
        self.assertEqual(resolution["default"], "720P")
        ratio = props["ratio"]
        self.assertEqual(sorted(ratio["enum"]), sorted(wn.RATIOS))
        self.assertEqual(ratio["default"], wn.DEFAULT_RATIO)
        self.assertEqual(props["audio"]["default"], True)
        self.assertEqual(props["watermark"]["default"], False)
        self.assertEqual(props["prompt_extend"]["default"], True)
        self.assertEqual(props["seed"]["default"], -1)
        refs = props["reference_image_asset_ids"]
        self.assertEqual(refs["maxItems"], wn.MAX_REFERENCE_IMAGES)
        self.assertEqual(refs["items"]["format"], "uuid")
        self.assertEqual(props["first_frame_asset_id"]["format"], "uuid")
        self.assertEqual(props["last_frame_asset_id"]["format"], "uuid")
        # The description names Wan as the MCP video path (not Veo),
        # and polling/download reuse the shared job tools.
        self.assertIn("Wan 3.0", tool["description"])
        self.assertIn("Veo", tool["description"])
        self.assertIn("edit_job_status", tool["returns"])
        self.assertIn("edit_download_result", tool["returns"])
        # Bodies built from the schema's own defaults validate, in
        # all three modes.
        defaults = {k: v["default"] for k, v in props.items()
                    if "default" in v}
        cleaned = wn.validate_wan_request({"prompt": "a cat", **defaults})
        self.assertEqual((cleaned["mode"], cleaned["resolution"],
                          cleaned["duration"]), ("text", "720P", 5))
        ref_id = "11111111-1111-1111-1111-111111111111"
        cleaned = wn.validate_wan_request(
            {"prompt": "a cat", "reference_image_asset_ids": [ref_id],
             **defaults})
        self.assertEqual(cleaned["mode"], "reference")
        cleaned = wn.validate_wan_request(
            {"prompt": "a cat", "first_frame_asset_id": ref_id, **defaults})
        self.assertEqual(cleaned["mode"], "first_frame")
        # Static wiring: the endpoint path really exists in server.py.
        server_src = (ROOT / "app" / "server.py").read_text()
        self.assertIn('"/wan/generate"', server_src)

    def test_edit_submit_schema_matches_validator(self):
        manifest_path = ROOT / "app" / "mcp_tools.json"
        with open(manifest_path) as f:
            manifest = json.load(f)
        submit = next(t for t in manifest["tools"] if t["name"] == "edit_submit")
        ops = submit["inputSchema"]["properties"]["ops"]
        self.assertEqual(sorted(ops["items"]["properties"]["op"]["enum"]),
                         sorted(ej.EDIT_OPS))


if __name__ == "__main__":
    unittest.main()
