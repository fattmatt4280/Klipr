"""Tests for POST /effects/render (Contabo FFmpeg effects v1).

Stdlib unittest only, no DB, no network: validation is pure, and the
ffmpeg smoke test renders from generated testsrc clips (skipped when
ffmpeg/ffprobe are missing).
Run: python3 -m unittest discover -s tests -v
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import effects as ef
from app.adapters import VideoAdapter

A, B, C = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())


class TestValidate(unittest.TestCase):
    def test_collage_defaults(self):
        p = ef.validate_effect_request("collage", None, [A, B, C])
        self.assertEqual(p, {"duration": 3.0})

    def test_glitch_defaults(self):
        p = ef.validate_effect_request("glitch", None, [A])
        self.assertEqual(p, {"duration": 5.0, "intensity": "medium",
                             "burst_every": 3.0, "burst_len": 0.5})

    def test_glitch_params_kept(self):
        p = ef.validate_effect_request("glitch", {"duration": 8, "intensity": "high",
                                                  "burst_every": 2, "burst_len": 0.4}, [A])
        self.assertEqual(p["duration"], 8.0)
        self.assertEqual(p["intensity"], "high")

    def test_unknown_effect_rejected(self):
        with self.assertRaises(ValueError):
            ef.validate_effect_request("silhouette", None, [A])

    def test_collage_needs_2_to_4(self):
        for bad in ([A], [A, B, C, str(uuid.uuid4()), str(uuid.uuid4())]):
            with self.assertRaises(ValueError):
                ef.validate_effect_request("collage", None, bad)

    def test_glitch_needs_exactly_1(self):
        with self.assertRaises(ValueError):
            ef.validate_effect_request("glitch", None, [A, B])

    def test_duplicate_assets_rejected(self):
        with self.assertRaises(ValueError):
            ef.validate_effect_request("collage", None, [A, A])

    def test_duration_bounds(self):
        for bad in (0, 0.5, 16, "long"):
            with self.assertRaises(ValueError):
                ef.validate_effect_request("collage", {"duration": bad}, [A, B])
        with self.assertRaises(ValueError):
            ef.validate_effect_request("glitch", {"intensity": "extreme"}, [A])

    def test_blueprint_has_all_keys(self):
        from app.step6 import BLUEPRINT_KEYS
        bp = ef.build_effect_blueprint("collage", {"duration": 3.0}, [A, B])
        self.assertEqual(sorted(bp), sorted(BLUEPRINT_KEYS))
        self.assertEqual(bp["recipe_name"], "effect:collage")
        self.assertEqual(len(bp["shot_list"]), 2)


def _probe(path):
    res = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "format=duration", "-show_entries", "stream=width,height",
                          "-of", "json", path],
                         capture_output=True, text=True, timeout=30)
    data = json.loads(res.stdout or "{}")
    dur = float(data["format"]["duration"])
    stream = [s for s in data["streams"] if s.get("width")][0]
    return dur, stream["width"], stream["height"]


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                     "ffmpeg/ffprobe not installed")
class TestAdapterSmoke(unittest.TestCase):
    def _make_clip(self, tmp, name, color):
        path = os.path.join(tmp, name)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                        "-i", f"testsrc=size=1080x1920:rate=30:duration=6",
                        "-vf", f"eq=saturation=0", "-an",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", path],
                       check=True, timeout=60)
        return path

    def test_collage_3_strips(self):
        adapter = VideoAdapter(None)
        with tempfile.TemporaryDirectory() as tmp:
            srcs = [self._make_clip(tmp, f"c{i}.mp4", i) for i in range(3)]
            out = os.path.join(tmp, "collage.mp4")
            adapter.collage(srcs, out, 2.5)
            dur, w, h = _probe(out)
            self.assertEqual((w, h), (1080, 1920))
            self.assertAlmostEqual(dur, 2.5, delta=0.2)

    def test_glitch_bursts(self):
        adapter = VideoAdapter(None)
        with tempfile.TemporaryDirectory() as tmp:
            src = self._make_clip(tmp, "g.mp4", 0)
            out = os.path.join(tmp, "glitch.mp4")
            adapter.glitch(src, out, 5.0, intensity="high", burst_every=2.0, burst_len=0.5)
            dur, w, h = _probe(out)
            self.assertEqual((w, h), (1080, 1920))
            self.assertAlmostEqual(dur, 5.0, delta=0.2)


if __name__ == "__main__":
    unittest.main()
