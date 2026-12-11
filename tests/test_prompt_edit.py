"""Tests for Prompt-to-Edit (app/prompt_edit.py).

Schema validation, drawtext escaping, ffmpeg filtergraph generation,
the analyze endpoint, and render-job enqueue + worker execution.
The real-ffmpeg tests are skipped when ffmpeg/ffprobe is missing.

Stdlib unittest only, no DB, no network, no spend.
Run: python3 -m unittest tests.test_prompt_edit -v
"""
import base64
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import prompt_edit as pe
from app.config import CONFIG
from app.storage import Storage
from app.user_auth import UserAuth

USER = "11111111-1111-1111-1111-111111111111"
BRAND = "22222222-2222-2222-2222-222222222222"
PROJECT = "33333333-3333-3333-3333-333333333333"
ASSET = "55555555-5555-5555-5555-555555555555"
FINISHED = "77777777-7777-7777-7777-777777777777"
FONT = "/fonts/Anton.ttf"
HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def _scene(**overrides):
    scene = {
        "id": "s1",
        "asset_id": "clip-1",
        "asset_url": "https://cdn.example.com/a.mp4",
        "media_type": "video",
        "duration": 2,
    }
    scene.update(overrides)
    return scene


def _plan(scenes=None, **overrides):
    body = {
        "title": "Night market",
        "scenes": scenes or [_scene()],
    }
    body.update(overrides)
    return pe.validate_render_request({"plan": body})


def _grade():
    return pe.resolve_grade({"preset": "moody_dark"})


class SchemaTests(unittest.TestCase):
    def test_defaults_and_round_trip(self):
        plan = _plan(scenes=[_scene(
            overlay_text="hello",
            ken_burns="zoom_in",
            transition_in="fade",
        )], grade={"preset": "warm_cinematic"}, bpm=100,
            music={"url": "https://cdn.example.com/song.mp3", "beat_drop_sec": 1},
            outro={"enabled": True, "title": "See you", "duration": 1.5})
        again = pe.validate_render_request({"plan": plan, "project_id": PROJECT})
        self.assertEqual(plan, again)
        self.assertEqual(plan["aspect_ratio"], "9:16")
        self.assertEqual((plan["width"], plan["height"], plan["fps"]), (1080, 1920, 30))
        self.assertEqual(plan["bpm"], 100.0)
        self.assertEqual(plan["scenes"][0]["layout"], "full_bleed")
        self.assertEqual(plan["scenes"][0]["trim_start"], 0.0)
        self.assertEqual(plan["scenes"][0]["overlay_position"], "bottom")
        self.assertFalse(plan["scenes"][0]["mute_original_audio"])
        self.assertEqual(plan["music"]["volume"], 0.85)
        self.assertEqual(plan["grade"]["preset"], "warm_cinematic")
        self.assertTrue(plan["grade"]["vignette"])
        self.assertEqual(plan["outro"]["subtitle"], None)

    def test_grade_override_wins_over_preset(self):
        grade = pe.resolve_grade({"preset": "moody_dark", "contrast": 1.4, "vignette": False})
        self.assertEqual(grade["contrast"], 1.4)
        self.assertFalse(grade["vignette"])
        self.assertEqual(grade["saturation"], pe._GRADE_BASE["moody_dark"]["saturation"])

    def test_rejects_bad_shapes(self):
        with self.assertRaises(ValueError):
            pe.validate_render_request(["nope"])
        with self.assertRaises(ValueError):
            pe.validate_render_request({})
        with self.assertRaises(ValueError):
            pe.validate_render_request({"plan": {"title": "x", "scenes": []}})
        with self.assertRaises(ValueError):
            pe.validate_render_request({"plan": {"scenes": [_scene()]}})
        with self.assertRaises(ValueError):
            _plan(aspect_ratio="1:1")
        with self.assertRaises(ValueError):
            _plan(width=720)
        with self.assertRaises(ValueError):
            _plan(fps=24)
        with self.assertRaises(ValueError):
            _plan(grade={"preset": "teal_orange"})
        with self.assertRaises(ValueError):
            _plan(scenes=[_scene(layout="pip")])
        with self.assertRaises(ValueError):
            _plan(scenes=[_scene(ken_burns="spin")])
        with self.assertRaises(ValueError):
            _plan(scenes=[_scene(transition_in="wipe")])
        with self.assertRaises(ValueError):
            _plan(scenes=[_scene(duration=0.1)])
        with self.assertRaises(ValueError):
            _plan(scenes=[_scene(id="a"), _scene(id="a", asset_url="https://cdn.example.com/b.mp4")])
        with self.assertRaises(ValueError):
            _plan(scenes=[_scene(asset_id="not-a-uuid", asset_url=None)])
        with self.assertRaises(ValueError):
            _plan(scenes=[_scene(asset_url="http://127.0.0.1/a.mp4")])
        with self.assertRaises(ValueError):
            _plan(scenes=[_scene(asset_url="http://10.1.2.3/a.mp4")])
        with self.assertRaises(ValueError):
            _plan(scenes=[_scene(asset_url="file:///etc/passwd")])
        with self.assertRaises(ValueError):
            _plan(scenes=[_scene(overlay_text="two\nlines")])
        with self.assertRaises(ValueError):
            _plan(music={"url": "https://cdn.example.com/a.mp3", "volume": 2})
        with self.assertRaises(ValueError):
            _plan(music={"url": "https://cdn.example.com/a.mp3", "beat_drop_sec": 50})
        with self.assertRaises(ValueError):
            _plan(outro={"enabled": True})
        with self.assertRaises(ValueError):
            _plan(scenes=[_scene() for _ in range(pe.MAX_SCENES + 1)])

    def test_analyze_schema(self):
        out = pe.validate_analyze_request({
            "assets": [{
                "asset_id": ASSET,
                "filename": "clip.mp4",
                "media_type": "video",
            }, {
                "asset_id": "local-1",
                "url": "https://cdn.example.com/p.jpg",
                "media_type": "image",
            }]
        })
        self.assertEqual(len(out["assets"]), 2)
        self.assertIsNone(out["assets"][0]["url"])
        self.assertEqual(out["assets"][1]["url"], "https://cdn.example.com/p.jpg")
        # Dajavue sends asset_url. url wins when both are present.
        via_asset_url = pe.validate_analyze_request({
            "assets": [{"asset_id": "local-2", "asset_url": "https://cdn.example.com/from-asset.mp4"}]
        })
        self.assertEqual(via_asset_url["assets"][0]["url"], "https://cdn.example.com/from-asset.mp4")
        both = pe.validate_analyze_request({
            "assets": [{
                "asset_id": "local-3",
                "url": "https://cdn.example.com/preferred.mp4",
                "asset_url": "https://cdn.example.com/fallback.mp4",
            }]
        })
        self.assertEqual(both["assets"][0]["url"], "https://cdn.example.com/preferred.mp4")
        with self.assertRaises(ValueError):
            pe.validate_analyze_request({"assets": []})
        with self.assertRaises(ValueError):
            pe.validate_analyze_request({"assets": [{"asset_id": "x"}]})
        with self.assertRaises(ValueError):
            pe.validate_analyze_request({"assets": [{"asset_id": ASSET, "media_type": "audio"}]})
        with self.assertRaises(ValueError):
            pe.validate_analyze_request({
                "assets": [{"asset_id": f"a{i}", "url": "https://cdn.example.com/a.mp4"}
                           for i in range(pe.MAX_ANALYZE_ASSETS + 1)]
            })

    def test_blueprint_matches_plan(self):
        plan = _plan()
        bp = pe.build_prompt_edit_blueprint(plan)
        self.assertEqual(bp["recipe_name"], "prompt_edit")
        self.assertEqual(bp["length"], 2.0)
        self.assertEqual(len(bp["shot_list"]), 1)
        for key in ("hook_type", "first_frame", "shot_list", "length", "cta", "music", "recipe_name"):
            self.assertIn(key, bp)


class EscapeTests(unittest.TestCase):
    def test_escape_drawtext_specials(self):
        # Apostrophe would close text='...'. Colon and comma split the
        # filtergraph. Backslash is the escape character itself.
        escaped = pe.escape_drawtext("it's 2:1, a\\b")
        self.assertNotIn("'", escaped)
        self.assertIn("\u2019", escaped)
        self.assertIn("\\:", escaped)
        self.assertIn("\\,", escaped)
        self.assertIn("\\\\", escaped)

    def test_percent_stays_literal_and_expansion_is_off(self):
        self.assertEqual(pe.escape_drawtext("50% off"), "50% off")
        clause = pe.drawtext_filter("50% off: it's live", FONT, 68, "(w-text_w)/2", "h*0.68")
        self.assertIn("expansion=none", clause)
        self.assertIn("50% off\\:", clause)
        self.assertIn("it\u2019s", clause)
        self.assertIn("box=1", clause)
        self.assertIn("shadowcolor=black@0.80", clause)
        self.assertIn("fontcolor=white", clause)

    def test_overlay_keeps_clear_of_reels_chrome(self):
        scene = _scene(overlay_text="SALE", overlay_subtext="today", overlay_position="bottom")
        plan = _plan(scenes=[scene])
        filters = pe.overlay_filters(plan["scenes"][0], FONT)
        self.assertEqual(len(filters), 2)
        self.assertIn("y=h*0.68", filters[0])
        self.assertIn("y=h*0.68+78", filters[1])
        top = pe.overlay_filters(
            _plan(scenes=[_scene(overlay_text="HI", overlay_position="top")])["scenes"][0], FONT)
        self.assertIn("y=h*0.15", top[0])
        center = pe.overlay_filters(
            _plan(scenes=[_scene(overlay_text="HI", overlay_position="center")])["scenes"][0], FONT)
        self.assertIn("y=(h/2)-70", center[0])


class FilterGraphTests(unittest.TestCase):
    def _graph(self, scene_overrides=None, grade=None, has_audio=True, bpm=90, media="video"):
        overrides = {"media_type": media}
        if media == "image":
            overrides["asset_url"] = "https://cdn.example.com/a.jpg"
        if scene_overrides:
            overrides.update(scene_overrides)
        plan = _plan(scenes=[_scene(**overrides)], bpm=bpm,
                     grade=grade or {"preset": "none"})
        scene = plan["scenes"][0]
        return pe.build_scene_graph(
            scene, plan["grade"], plan["width"], plan["height"], plan["fps"],
            has_audio, FONT, bpm=plan["bpm"])

    def test_full_bleed_scale_and_crop(self):
        graph, silence = self._graph()
        self.assertIn("scale=1080:1920:force_original_aspect_ratio=increase", graph)
        self.assertIn("crop=1080:1920", graph)
        self.assertIn("setsar=1", graph)
        self.assertIn("format=yuv420p", graph)
        self.assertIn("fps=30", graph)
        self.assertIn("trim=start=0.000:duration=2.000", graph)
        self.assertIn("[0:a]", graph)
        self.assertFalse(silence)

    def test_glass_card_is_blurred_background_plus_centered_card(self):
        graph, _ = self._graph({"layout": "glass_card_blur_bg"})
        self.assertIn("boxblur=18:2", graph)
        self.assertIn("eq=brightness=-0.220", graph)
        self.assertIn("split=2[bg][fg]", graph)
        self.assertIn("overlay=(W-w)/2:(H-h)/2", graph)
        cw, ch = pe.card_size(1080, 1920)
        self.assertIn(f"scale={cw}:{ch}:force_original_aspect_ratio=decrease", graph)
        # The trim must be joined onto split with a comma, not glued to it.
        self.assertIn("setpts=PTS-STARTPTS,split=2", graph)

    def test_image_ken_burns_uses_zoompan_video_does_not(self):
        image, _ = self._graph({"ken_burns": "zoom_in", "duration": 1}, media="image")
        self.assertIn("zoompan=", image)
        self.assertIn("1+0.15*on/", image)
        self.assertIn("s=1080x1920", image)
        video, _ = self._graph({"ken_burns": "zoom_in"})
        self.assertNotIn("zoompan=", video)
        pan, _ = self._graph({"ken_burns": "pan_left", "duration": 1}, media="image")
        self.assertIn("(iw-iw/zoom)*(1-on/", pan)
        out, _ = self._graph({"ken_burns": "zoom_out", "layout": "glass_card_blur_bg", "duration": 1},
                             media="image")
        self.assertIn("1.15-0.15*on/", out)
        self.assertIn("boxblur=", out)
        self.assertIn(f"s={pe.card_size(1080, 1920)[0]}x{pe.card_size(1080, 1920)[1]}", out)

    def test_grade_preset_filters(self):
        moody = pe.grade_filter(pe.resolve_grade({"preset": "moody_dark"}))
        self.assertIn("contrast=1.180", moody)
        self.assertIn("saturation=0.720", moody)
        self.assertIn("brightness=-0.080", moody)
        self.assertIn("vignette=PI/5", moody)
        self.assertIn("noise=alls=4:allf=t+u", moody)
        warm = pe.grade_filter(pe.resolve_grade({"preset": "warm_cinematic"}))
        self.assertIn("colorbalance=rs=0.06", warm)
        clean = pe.grade_filter(pe.resolve_grade({"preset": "none"}))
        self.assertNotIn("vignette", clean)
        self.assertNotIn("noise=", clean)
        graph, _ = self._graph(grade={"preset": "high_contrast"})
        self.assertIn("contrast=1.350", graph)

    def test_transitions_and_text_order(self):
        fade, _ = self._graph({"transition_in": "fade", "overlay_text": "SALE"}, bpm=90)
        self.assertIn("fade=t=in:st=0:d=0.333:color=black", fade)
        self.assertLess(fade.index("drawtext="), fade.index("fade=t=in"))
        flash, _ = self._graph({"transition_in": "flash"}, bpm=120)
        self.assertIn("fade=t=in:st=0:d=0.160:color=white", flash)
        whoosh, _ = self._graph({"transition_in": "whoosh_zoom", "overlay_text": "GO"})
        self.assertIn("scale=eval=frame:", whoosh)
        self.assertIn("min(t/0.400,1)", whoosh)
        self.assertLess(whoosh.index("scale=eval=frame:"), whoosh.index("drawtext="))
        cut, _ = self._graph({"transition_in": "cut"})
        self.assertNotIn("fade=t=in", cut)
        self.assertNotIn("scale=eval=frame", cut)

    def test_mute_and_image_use_silence(self):
        _, silence = self._graph({"mute_original_audio": True})
        self.assertTrue(silence)
        graph, silence = self._graph(media="image", has_audio=False)
        self.assertTrue(silence)
        self.assertIn("[1:a]", graph)
        self.assertNotIn("zoompan=", graph)
        plan = _plan(scenes=[_scene(mute_original_audio=True)])
        argv = pe.build_scene_argv(
            plan["scenes"][0], plan["grade"], "/tmp/in.mp4", "/tmp/out.mp4",
            1080, 1920, 30, True, FONT, bpm=90)
        self.assertIn("anullsrc=channel_layout=stereo:sample_rate=48000", argv)
        self.assertIn("libx264", argv)
        self.assertIn("yuv420p", argv)
        self.assertIn("aac", argv)

    def test_concat_mixes_music_and_faststart(self):
        music = {"url": "https://cdn.example.com/m.mp3", "volume": 0.85, "beat_drop_sec": 1.25}
        graph, vmap, amap = pe.build_concat_graph(2, music, 4.0)
        self.assertIn("concat=n=2:v=1:a=1", graph)
        self.assertIn("setsar=1", graph)
        self.assertIn("amix=inputs=2:duration=first:normalize=0", graph)
        self.assertIn("if(lt(t,1.250)", graph)
        self.assertEqual((vmap, amap), ("[v]", "[aout]"))
        argv = pe.build_concat_argv(
            ["/tmp/a.mp4", "/tmp/b.mp4"], "/tmp/out.mp4", "/tmp/m.mp3", music, 4.0)
        self.assertIn("-stream_loop", argv)
        self.assertIn("+faststart", " ".join(argv))
        self.assertIn("48000", argv)
        self.assertIn("yuv420p", argv)
        bare, _, amap_bare = pe.build_concat_graph(1, None, 2.0)
        self.assertNotIn("amix", bare)
        self.assertEqual(amap_bare, "[a]")


class _Cursor:
    def __init__(self, conn):
        self.conn = conn
        self._row = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        s = " ".join(sql.split())
        self.conn.sql.append((s, params))
        self._row = None
        if s.startswith("SELECT set_config"):
            return
        if "FROM brands" in s:
            self._row = (self.conn.brand_id,)
            return
        if "FROM assets WHERE id" in s:
            self._row = self.conn.assets.get(str(params[0]))
            return
        if s.startswith("INSERT INTO projects"):
            self.conn.projects.append(params)
            self._row = (self.conn.project_id,)
            return
        if s.startswith("INSERT INTO project_assets"):
            self.conn.project_assets.append(params)
            return
        if s.startswith("INSERT INTO brands"):
            self._row = (self.conn.brand_id,)
            return
        if s.startswith("INSERT INTO assets"):
            self.conn.asset_inserts.append(params)
            self._row = (self.conn.finished_id,)
            return
        if s.startswith("INSERT INTO renders"):
            self.conn.renders.append(params)
            self._row = (params[0],)
            return
        if s.startswith("INSERT INTO asset_relationships"):
            self.conn.rels.append(params)
            return
        raise AssertionError(s)

    def fetchone(self):
        return self._row


class _Conn:
    def __init__(self, assets=None):
        self.assets = assets or {}
        self.brand_id = BRAND
        self.project_id = PROJECT
        self.finished_id = FINISHED
        self.sql = []
        self.projects = []
        self.project_assets = []
        self.asset_inserts = []
        self.renders = []
        self.rels = []
        self.commits = 0
        self.rollbacks = 0

    def cursor(self):
        return _Cursor(self)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


class _Storage:
    def __init__(self, files, keep_dir):
        self.files = dict(files)
        self.keep_dir = keep_dir
        self.puts = []

    def get_path(self, rel_path):
        return self.files[rel_path]

    def put(self, user_id, brand_id, kind, filename, local_path):
        self.puts.append((user_id, brand_id, kind, filename))
        rel = f"prompt/{filename}"
        dest = os.path.join(self.keep_dir, filename)
        shutil.copyfile(local_path, dest)
        self.files[rel] = dest
        return rel


def _asset_row(kind="video_clip", status="active", path="video.mp4"):
    return (ASSET, BRAND, kind, "source_video", "authentic", "original",
            "hash", status, path)


class AnalyzeTests(unittest.TestCase):
    def test_missing_and_corrupt_are_per_asset_errors(self):
        conn = _Conn(assets={ASSET: _asset_row(path="missing.mp4")})
        storage = _Storage({}, "/tmp")
        with tempfile.TemporaryDirectory() as tmp:
            bad = os.path.join(tmp, "bad.bin")
            with open(bad, "wb") as f:
                f.write(b"this is not media")
            def download(url, dest, **kwargs):
                copied = os.path.join(dest, "bad.bin")
                shutil.copyfile(bad, copied)
                return copied
            storage.files["missing.mp4"] = os.path.join(tmp, "nope.mp4")
            report = pe.analyze_assets(conn, storage, USER, {
                "assets": [
                    {"asset_id": ASSET, "media_type": "video"},
                    {"asset_id": "remote-1", "url": "https://cdn.example.com/nope.mp4"},
                ]
            }, download=download)
        self.assertEqual(len(report["assets"]), 2)
        self.assertIn("error", report["assets"][0])
        self.assertNotIn("keyframes", report["assets"][0])
        self.assertIn("error", report["assets"][1])
        self.assertIn(report["assets"][1]["asset_id"], ("remote-1",))

    def test_unowned_uuid_without_url_errors_that_item(self):
        report = pe.analyze_assets(_Conn(), _Storage({}, "/tmp"), USER, {
            "assets": [{"asset_id": ASSET}]
        }, download=lambda *a, **k: (_ for _ in ()).throw(AssertionError("should not download")))
        self.assertIn("error", report["assets"][0])
        self.assertIn("no url", report["assets"][0]["error"])

    @unittest.skipUnless(HAS_FFMPEG, "ffmpeg/ffprobe not available")
    def test_real_probe_video_and_image(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = os.path.join(tmp, "clip.mp4")
            image = os.path.join(tmp, "still.png")
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error",
                 "-f", "lavfi", "-i", "testsrc=size=320x180:rate=30:duration=1",
                 "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                 "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", video],
                check=True, timeout=60)
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                 "-i", "color=c=0x336699:s=640x360:d=0.1", "-frames:v", "1", image],
                check=True, timeout=30)
            probed = pe.analyze_file(video, "vid")
            self.assertEqual(probed["media_type"], "video")
            self.assertEqual(probed["width"], 320)
            self.assertEqual(probed["height"], 180)
            self.assertTrue(probed["has_audio"])
            self.assertAlmostEqual(probed["duration_sec"], 1.0, delta=0.15)
            self.assertEqual(len(probed["keyframes"]), 3)
            self.assertTrue(probed["fps"] and probed["fps"] > 20)
            for frame in probed["keyframes"]:
                self.assertTrue(frame.startswith("data:image/jpeg;base64,"))
                raw = base64.b64decode(frame.split(",", 1)[1])
                self.assertTrue(raw.startswith(b"\xff\xd8"))
            still = pe.analyze_file(image, "img")
            self.assertEqual(still["media_type"], "image")
            self.assertIsNone(still["duration_sec"])
            self.assertIsNone(still["fps"])
            self.assertFalse(still["has_audio"])
            self.assertEqual(len(still["keyframes"]), 1)
            self.assertEqual(still["width"], 640)

            storage = _Storage({"clip.mp4": video}, tmp)
            report = pe.analyze_assets(
                _Conn(assets={ASSET: _asset_row(path="clip.mp4")}),
                storage, USER, {"assets": [
                    {"asset_id": ASSET},
                    {"asset_id": "missing-file", "url": "https://cdn.example.com/nope.mp4"},
                ]},
                download=lambda *a, **k: os.path.join(tmp, "nope.mp4"))
            self.assertEqual(report["assets"][0]["media_type"], "video")
            self.assertEqual(len(report["assets"][0]["keyframes"]), 3)
            self.assertIn("error", report["assets"][1])


class ExecuteAndEnqueueTests(unittest.TestCase):
    def test_check_scene_assets(self):
        conn = _Conn(assets={ASSET: _asset_row()})
        plan = _plan(scenes=[_scene(asset_id=ASSET, asset_url=None)])
        self.assertEqual(pe.check_scene_assets(conn, USER, plan), [ASSET])
        missing = _plan(scenes=[_scene(asset_id=str(uuid.uuid4()), asset_url=None)])
        with self.assertRaises(pe.PromptEditError):
            pe.check_scene_assets(_Conn(), USER, missing)
        url_only = _plan()
        self.assertEqual(pe.check_scene_assets(_Conn(), USER, url_only), [])
        # image scene against a video_clip row
        wrong = pe.validate_render_request({"plan": {
            "title": "x",
            "scenes": [{
                "id": "s1", "asset_id": ASSET, "media_type": "image", "duration": 1,
            }],
        }})
        with self.assertRaises(pe.PromptEditError):
            pe.check_scene_assets(conn, USER, wrong)

    def test_execute_stores_render_and_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "video.mp4")
            with open(src, "wb") as f:
                f.write(b"source-bytes")
            conn = _Conn(assets={ASSET: _asset_row()})
            storage = _Storage({"video.mp4": src}, tmp)

            def fake_render(plan, sources, out_path, music_path=None, ffmpeg="ffmpeg", ffprobe="ffprobe"):
                self.assertEqual(sources[ASSET], src)
                self.assertIsNone(music_path)
                with open(out_path, "wb") as f:
                    f.write(b"rendered-mp4")
                return 2.25

            plan = pe.validate_render_request({"plan": {
                "title": "Night market",
                "scenes": [{
                    "id": "s1", "asset_id": ASSET, "media_type": "video", "duration": 2,
                    "overlay_text": "SALE",
                }],
            }})
            out = pe.execute_prompt_edit(
                conn, storage, USER,
                {"plan": plan, "project_id": PROJECT, "brand_id": BRAND},
                public_base_url="https://klipr.example",
                render=fake_render)
            self.assertEqual(out["project_id"], PROJECT)
            self.assertEqual(out["asset_id"], FINISHED)
            self.assertEqual(out["duration_sec"], 2.25)
            self.assertEqual(out["download_path"], f"/renders/{out['render_id']}/file")
            self.assertEqual(out["url"], f"https://klipr.example/renders/{out['render_id']}/file")
            self.assertEqual(storage.puts[0][2], "finished_video")
            self.assertEqual(conn.renders[0][2], PROJECT)
            self.assertEqual(conn.rels[0][3], ASSET)
            self.assertIn("prompt_edit", conn.asset_inserts[0])
            self.assertGreaterEqual(conn.commits, 1)

    def test_execute_rejects_incomplete_job(self):
        plan = _plan()
        with self.assertRaises(pe.PromptEditError):
            pe.execute_prompt_edit(_Conn(), _Storage({}, "/tmp"), USER, {"plan": plan})
        with self.assertRaises(pe.PromptEditError):
            pe.execute_prompt_edit(
                _Conn(assets={ASSET: _asset_row(kind="photo")}),
                _Storage({}, "/tmp"), USER,
                {"plan": pe.validate_render_request({"plan": {
                    "title": "x",
                    "scenes": [{"id": "s1", "asset_id": ASSET, "media_type": "video", "duration": 1}],
                }}), "project_id": PROJECT, "brand_id": BRAND})

    def test_result_url_without_public_base_is_the_download_path(self):
        path, url = pe.result_urls("abc", "")
        self.assertEqual(path, "/renders/abc/file")
        self.assertEqual(url, path)


def _invoke(path, body, token):
    from app.server import H
    raw = json.dumps(body).encode()
    handler = H.__new__(H)
    handler.path = path
    handler.headers = {
        "Authorization": f"Bearer {token}" if token else "",
        "Content-Length": str(len(raw)),
    }
    handler.rfile = io.BytesIO(raw)
    handler.wfile = io.BytesIO()
    sent = {}

    def send_response(code, message=None):
        sent["code"] = code

    handler.send_response = send_response
    handler.send_header = lambda *a, **k: None
    handler.end_headers = lambda: None
    handler.do_POST()
    payload = handler.wfile.getvalue()
    data = json.loads(payload.decode() or "{}")
    return sent.get("code"), data


class EndpointTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.token_file = os.path.join(self.tmp.name, "tokens.json")
        self._old_token_file = CONFIG.user_token_file
        CONFIG.user_token_file = self.token_file
        self.token = UserAuth(self.token_file).create_token(USER, is_admin=False)
        self.admin = UserAuth(self.token_file).create_token(USER, is_admin=True)

    def tearDown(self):
        CONFIG.user_token_file = self._old_token_file
        self.tmp.cleanup()

    def test_analyze_and_render_require_a_user_token(self):
        code, body = _invoke("/prompt-edit/analyze", {"assets": []}, None)
        self.assertEqual(code, 401)
        code, body = _invoke("/prompt-edit/render", {"plan": {}}, self.admin)
        self.assertEqual(code, 403)

    def test_analyze_endpoint_probes_a_downloaded_file(self):
        if not HAS_FFMPEG:
            self.skipTest("ffmpeg/ffprobe not available")
        video = os.path.join(self.tmp.name, "clip.mp4")
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error",
             "-f", "lavfi", "-i", "testsrc=size=160x90:rate=30:duration=1",
             "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", video],
            check=True, timeout=60)

        def download(url, dest, **kwargs):
            copied = os.path.join(dest, "clip.mp4")
            shutil.copyfile(video, copied)
            return copied

        conn = _Conn()
        with mock.patch("app.server._conn", return_value=conn), \
             mock.patch("app.prompt_edit.download_to", side_effect=download):
            code, body = _invoke("/prompt-edit/analyze", {
                "assets": [{
                    "asset_id": "drop-1",
                    "url": "https://cdn.example.com/clip.mp4",
                    "filename": "clip.mp4",
                    "media_type": "video",
                }]
            }, self.token)
        self.assertEqual(code, 200, body)
        asset = body["assets"][0]
        self.assertEqual(asset["asset_id"], "drop-1")
        self.assertEqual(asset["media_type"], "video")
        self.assertEqual(asset["width"], 160)
        self.assertTrue(asset["has_audio"])
        self.assertEqual(len(asset["keyframes"]), 3)

    def test_analyze_endpoint_accepts_asset_url(self):
        """The app sends asset_url. url wins when both fields are set."""
        downloaded = []

        def download(url, dest, **kwargs):
            downloaded.append(url)
            path = os.path.join(dest, "clip.bin")
            with open(path, "wb") as f:
                f.write(b"x")
            return path

        record = {
            "asset_id": "drop-1", "media_type": "video", "duration_sec": 1.0,
            "width": 160, "height": 90, "fps": 30.0, "has_audio": True,
            "keyframes": ["data:image/jpeg;base64,aa=="],
        }
        with mock.patch("app.server._conn", return_value=_Conn()), \
             mock.patch("app.prompt_edit.download_to", side_effect=download), \
             mock.patch("app.prompt_edit.analyze_file", return_value=record):
            code, body = _invoke("/prompt-edit/analyze", {
                "assets": [{
                    "asset_id": "drop-1",
                    "asset_url": "https://cdn.example.com/from-asset-url.mp4",
                    "media_type": "video",
                }]
            }, self.token)
            code_both, body_both = _invoke("/prompt-edit/analyze", {
                "assets": [{
                    "asset_id": "drop-2",
                    "url": "https://cdn.example.com/preferred.mp4",
                    "asset_url": "https://cdn.example.com/fallback.mp4",
                }]
            }, self.token)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["assets"][0]["asset_id"], "drop-1")
        self.assertEqual(body["assets"][0]["media_type"], "video")
        self.assertEqual(downloaded[0], "https://cdn.example.com/from-asset-url.mp4")
        self.assertEqual(code_both, 200, body_both)
        self.assertEqual(downloaded[1], "https://cdn.example.com/preferred.mp4")

    def test_analyze_endpoint_rejects_a_bad_body(self):
        with mock.patch("app.server._conn", return_value=_Conn()):
            code, body = _invoke("/prompt-edit/analyze", {"assets": []}, self.token)
        self.assertEqual(code, 400)
        self.assertIn("error", body)

    def test_render_enqueues_a_job(self):
        conn = _Conn()
        job_id = str(uuid.uuid4())
        with mock.patch("app.server._conn", return_value=conn), \
             mock.patch("app.server.queue.enqueue", return_value=job_id) as enqueue:
            code, body = _invoke("/prompt-edit/render", {
                "plan": {
                    "title": "Night market",
                    "grade": {"preset": "clean_ugc"},
                    "scenes": [_scene(duration=1.5, transition_in="whoosh_zoom")],
                }
            }, self.token)
        self.assertEqual(code, 201, body)
        self.assertEqual(body["job_id"], job_id)
        self.assertEqual(body["status"], "queued")
        self.assertEqual(body["project_id"], PROJECT)
        args, kwargs = enqueue.call_args
        self.assertEqual(args[2], "prompt_edit")
        self.assertEqual(args[3]["plan"]["title"], "Night market")
        self.assertEqual(args[3]["plan"]["scenes"][0]["transition_in"], "whoosh_zoom")
        self.assertEqual(args[3]["project_id"], PROJECT)
        self.assertEqual(kwargs["brand_id"], BRAND)
        self.assertFalse(kwargs["is_admin"])
        self.assertTrue(conn.projects)

    def test_render_rejects_unknown_library_asset(self):
        with mock.patch("app.server._conn", return_value=_Conn()), \
             mock.patch("app.server.queue.enqueue") as enqueue:
            code, body = _invoke("/prompt-edit/render", {
                "plan": {
                    "title": "x",
                    "scenes": [{
                        "id": "s1", "asset_id": ASSET, "media_type": "video", "duration": 1,
                    }],
                }
            }, self.token)
        self.assertEqual(code, 400, body)
        self.assertIn("not found", body["error"])
        enqueue.assert_not_called()


class WorkerTests(unittest.TestCase):
    def test_worker_runs_prompt_edit_and_records_the_url(self):
        import app.queue as queue
        import app.worker as worker
        result = {
            "render_id": str(uuid.uuid4()),
            "project_id": PROJECT,
            "asset_id": FINISHED,
            "file_path": "prompt/out.mp4",
            "duration_sec": 3.5,
            "download_path": "/renders/x/file",
            "url": "https://klipr.example/renders/x/file",
            "title": "Night market",
        }
        row = ("job-1", "prompt_edit", {"plan": {}}, 0, 3, 0, USER, BRAND, PROJECT)
        handler = mock.Mock(return_value=result)
        with mock.patch.object(worker, "get_conn", return_value=object()), \
             mock.patch.object(queue, "claim_next", return_value=row), \
             mock.patch.object(queue, "set_result") as set_result, \
             mock.patch.object(queue, "finish") as finish, \
             mock.patch.object(worker, "log_event"), \
             mock.patch("app.prompt_edit.execute_prompt_edit", handler):
            self.assertTrue(worker.run_once())
        storage = handler.call_args.args[1]
        self.assertIsInstance(storage, Storage)
        self.assertEqual(handler.call_args.args[2], USER)
        set_result.assert_called_once()
        recorded = set_result.call_args.args[2]
        self.assertEqual(recorded["url"], result["url"])
        self.assertEqual(recorded["download_path"], result["download_path"])
        self.assertEqual(recorded["render_id"], result["render_id"])
        finish.assert_called_once()
        self.assertTrue(finish.call_args.args[2])


@unittest.skipUnless(HAS_FFMPEG, "ffmpeg/ffprobe not available")
class RealRenderTests(unittest.TestCase):
    def test_end_to_end_reel(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = os.path.join(tmp, "clip.mp4")
            image = os.path.join(tmp, "still.png")
            music = os.path.join(tmp, "music.m4a")
            out = os.path.join(tmp, "reel.mp4")
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error",
                 "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30:duration=1.2",
                 "-f", "lavfi", "-i", "sine=frequency=440:duration=1.2",
                 "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", video],
                check=True, timeout=60)
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                 "-i", "color=c=0x225577:s=1280x720:d=0.1", "-frames:v", "1", image],
                check=True, timeout=30)
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                 "-i", "sine=frequency=220:duration=4", "-c:a", "aac", music],
                check=True, timeout=30)
            before = (os.path.getsize(video), os.path.getsize(image))
            plan = pe.validate_render_request({"plan": {
                "title": "Night market",
                "bpm": 90,
                "grade": {"preset": "moody_dark"},
                "music": {
                    "url": "https://cdn.example.com/song.mp3",
                    "volume": 0.8,
                    "beat_drop_sec": 0.4,
                },
                "scenes": [
                    {
                        "id": "talk",
                        "asset_id": "vid-1",
                        "asset_url": "https://cdn.example.com/a.mp4",
                        "media_type": "video",
                        "trim_start": 0.1,
                        "duration": 1.0,
                        "layout": "full_bleed",
                        "transition_in": "fade",
                        "overlay_text": "50% off: it's live",
                        "overlay_position": "bottom",
                        "mute_original_audio": False,
                    },
                    {
                        "id": "card",
                        "asset_id": "img-1",
                        "asset_url": "https://cdn.example.com/a.jpg",
                        "media_type": "image",
                        "duration": 1.0,
                        "layout": "glass_card_blur_bg",
                        "ken_burns": "zoom_in",
                        "transition_in": "flash",
                        "overlay_subtext": "today only",
                        "overlay_position": "top",
                    },
                ],
                "outro": {"enabled": True, "title": "Dajavue", "subtitle": "book now", "duration": 0.6},
            }})
            duration = pe.render_reel(
                plan, {"vid-1": video, "img-1": image}, out, music_path=music)
            self.assertEqual((os.path.getsize(video), os.path.getsize(image)), before)
            self.assertTrue(os.path.getsize(out) > 1000)
            self.assertAlmostEqual(duration, 2.6, delta=0.6)
            probed = subprocess.run(
                ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", out],
                check=True, capture_output=True, text=True, timeout=30)
            info = json.loads(probed.stdout)
            streams = {s["codec_type"]: s for s in info["streams"]}
            self.assertEqual(streams["video"]["codec_name"], "h264")
            self.assertEqual(streams["video"]["width"], 1080)
            self.assertEqual(streams["video"]["height"], 1920)
            self.assertEqual(streams["video"]["pix_fmt"], "yuv420p")
            self.assertEqual(streams["audio"]["codec_name"], "aac")
            self.assertEqual(streams["audio"]["sample_rate"], "48000")
            self.assertAlmostEqual(float(info["format"]["duration"]), 2.6, delta=0.6)


if __name__ == "__main__":
    unittest.main()
