"""Tests for POST /swap + POST /clip (swap / clipping lanes).

Stdlib unittest only, no DB, no network, no spend: validation, prompt
building, chunk planning, signed-URL sign/verify, and ffmpeg smoke
tests that cut/split/stitch generated testsrc clips (skipped when
ffmpeg/ffprobe are missing). The OpenRouter submit/poll/download path
is NOT exercised here — a live call costs money and needs Matt's
say-so; it is covered by the Phase 0 live-call test in the runbook.
Run: python3 -m unittest discover -s tests -v
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import swap as sw
from app import clipcut as cc

A = str(uuid.uuid4())
FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")


def _gen_clip(path, duration=20, w=720, h=1280, with_audio=True, title=None):
    """Generate a testsrc clip with a sine audio track. title= stamps
    a source metadata tag, so tests can prove the export strips it."""
    cmd = [FFMPEG, "-y", "-v", "error",
           "-f", "lavfi", "-i", f"testsrc2=size={w}x{h}:rate=30:duration={duration}",
           "-f", "lavfi", "-i", f"sine=frequency=440:duration={duration}",
           "-t", str(duration), "-c:v", "libx264", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-shortest"]
    if title is not None:
        cmd += ["-metadata", f"title={title}"]
    cmd += [path]
    subprocess.run(cmd, check=True, capture_output=True, text=True)
    return path


def _format_tags(path):
    """Container-level metadata tags of a file (lowercased keys)."""
    res = subprocess.run([FFPROBE, "-v", "error", "-show_entries",
                          "format_tags", "-of", "json", path],
                         capture_output=True, text=True, timeout=30)
    return json.loads(res.stdout or "{}").get("format", {}).get("tags", {}) or {}


def _probe(path):
    res = subprocess.run([FFPROBE, "-v", "error", "-show_entries",
                          "format=duration", "-show_entries", "stream=width,height,codec_type",
                          "-of", "json", path], capture_output=True, text=True, timeout=30)
    data = json.loads(res.stdout or "{}")
    out = {"duration": None, "width": None, "height": None, "audio": False}
    try:
        out["duration"] = float(data.get("format", {}).get("duration"))
    except (TypeError, ValueError):
        pass
    for s in data.get("streams", []):
        if s.get("codec_type") == "video":
            out["width"], out["height"] = s.get("width"), s.get("height")
        if s.get("codec_type") == "audio":
            out["audio"] = True
    return out


class TestValidateSwap(unittest.TestCase):
    def test_character_asset(self):
        p = sw.validate_swap_request("character", "ugc", asset_id=A, character="Fatt Matt, tattoo artist")
        self.assertEqual(p["kind"], "character")
        self.assertEqual(p["lane"], "ugc")
        self.assertEqual(p["asset_id"], A)
        self.assertIn("Fatt Matt", p["edit_prompt"])
        self.assertIn("whole body", p["edit_prompt"])

    def test_product_source_url(self):
        p = sw.validate_swap_request("product", "product", source_url="https://example.com/clip.mp4",
                                     product="Blue Dream Budder jar, pink label")
        self.assertEqual(p["source_url"], "https://example.com/clip.mp4")
        self.assertIn("ONLY the product", p["edit_prompt"])

    def test_viral_is_character_kind(self):
        p = sw.validate_swap_request("character", "viral", asset_id=A, character="Alina Noire")
        self.assertEqual(p["kind"], "character")
        self.assertEqual(p["lane"], "viral")

    def test_platform_link_accepted_as_source_url(self):
        p = sw.validate_swap_request("character", "ugc",
                                     source_url="https://www.tiktok.com/@someone/video/1234567890123456789",
                                     character="Fatt Matt")
        self.assertTrue(p["source_url"].startswith("https://www.tiktok.com/"))

    def test_edit_prompt_override(self):
        p = sw.validate_swap_request("character", "ugc", asset_id=A, character="X",
                                     edit_prompt="custom prompt here")
        self.assertEqual(p["edit_prompt"], "custom prompt here")

    def test_bad_kind(self):
        with self.assertRaises(ValueError):
            sw.validate_swap_request("face", "ugc", asset_id=A, character="X")

    def test_bad_lane(self):
        with self.assertRaises(ValueError):
            sw.validate_swap_request("character", "clipping", asset_id=A, character="X")

    def test_both_sources(self):
        with self.assertRaises(ValueError):
            sw.validate_swap_request("character", "ugc", asset_id=A,
                                     source_url="https://example.com/x.mp4", character="X")

    def test_no_source(self):
        with self.assertRaises(ValueError):
            sw.validate_swap_request("character", "ugc", character="X")

    def test_missing_character(self):
        with self.assertRaises(ValueError):
            sw.validate_swap_request("character", "ugc", asset_id=A)

    def test_missing_product(self):
        with self.assertRaises(ValueError):
            sw.validate_swap_request("product", "product", asset_id=A)

    def test_character_with_product(self):
        with self.assertRaises(ValueError):
            sw.validate_swap_request("character", "ugc", asset_id=A,
                                     character="X", product="Y")

    def test_bad_source_url(self):
        with self.assertRaises(ValueError):
            sw.validate_swap_request("character", "ugc", source_url="not a url", character="X")


class TestPlanChunks(unittest.TestCase):
    def test_short(self):
        self.assertEqual(sw.plan_chunks(5), [(0.0, 5.0)])

    def test_exact_15(self):
        self.assertEqual(sw.plan_chunks(15), [(0.0, 15.0)])

    def test_20s(self):
        self.assertEqual(sw.plan_chunks(20), [(0.0, 15.0), (15.0, 5.0)])

    def test_45s(self):
        self.assertEqual(sw.plan_chunks(45),
                         [(0.0, 15.0), (15.0, 15.0), (30.0, 15.0)])

    def test_zero(self):
        with self.assertRaises(ValueError):
            sw.plan_chunks(0)


class TestSignedUrls(unittest.TestCase):
    def test_sign_verify_roundtrip(self):
        url = sw.sign_source_url("https://klipr.dreamwebworkz.com", "s3cret", "job-1", "chunk-0.mp4")
        self.assertTrue(url.startswith("https://klipr.dreamwebworkz.com/swap-source/job-1/chunk-0.mp4?exp="))
        qs = dict(p.split("=", 1) for p in url.split("?", 1)[1].split("&"))
        self.assertTrue(sw.verify_source_token("s3cret", "job-1", "chunk-0.mp4", qs["exp"], qs["sig"]))

    def test_tampered_sig(self):
        url = sw.sign_source_url("https://example.com", "s3cret", "job-1", "chunk-0.mp4")
        qs = dict(p.split("=", 1) for p in url.split("?", 1)[1].split("&"))
        self.assertFalse(sw.verify_source_token("s3cret", "job-1", "chunk-0.mp4", qs["exp"], "0" * 64))

    def test_expired(self):
        url = sw.sign_source_url("https://example.com", "s3cret", "job-1", "chunk-0.mp4",
                                 ttl_sec=-10)
        qs = dict(p.split("=", 1) for p in url.split("?", 1)[1].split("&"))
        self.assertFalse(sw.verify_source_token("s3cret", "job-1", "chunk-0.mp4", qs["exp"], qs["sig"]))

    def test_wrong_secret(self):
        url = sw.sign_source_url("https://example.com", "s3cret", "job-1", "chunk-0.mp4")
        qs = dict(p.split("=", 1) for p in url.split("?", 1)[1].split("&"))
        self.assertFalse(sw.verify_source_token("other", "job-1", "chunk-0.mp4", qs["exp"], qs["sig"]))

    def test_missing_config(self):
        with self.assertRaises(ValueError):
            sw.sign_source_url("", "s3cret", "job-1", "chunk-0.mp4")
        with self.assertRaises(ValueError):
            sw.sign_source_url("https://example.com", "", "job-1", "chunk-0.mp4")

    def test_staging_path_traversal(self):
        with self.assertRaises(ValueError):
            sw.staging_path("/tmp/stage", "../escape", "chunk-0.mp4")
        with self.assertRaises(ValueError):
            sw.staging_path("/tmp/stage", "job-1", "../../etc/passwd")
        self.assertEqual(sw.staging_path("/tmp/stage", "job-1", "chunk-2.mp4"),
                         "/tmp/stage/job-1/chunk-2.mp4")


class TestPlatformLink(unittest.TestCase):
    def test_platform_hosts(self):
        self.assertTrue(sw.is_platform_link("https://www.tiktok.com/@u/video/123"))
        self.assertTrue(sw.is_platform_link("https://www.youtube.com/watch?v=abc123"))
        self.assertTrue(sw.is_platform_link("https://youtu.be/abc123"))
        self.assertTrue(sw.is_platform_link("https://www.instagram.com/reel/abc123/"))

    def test_direct_file_is_not_platform(self):
        self.assertFalse(sw.is_platform_link("https://example.com/clip.mp4"))
        self.assertFalse(sw.is_platform_link("https://cdn.example.com/v.mp4?x=1"))
        self.assertFalse(sw.is_platform_link("not a url"))


class TestValidateClip(unittest.TestCase):
    def test_valid(self):
        m = cc.validate_clip_request([{"start": 10, "end": 40}, {"start": 100, "end": 130}])
        self.assertEqual(m, [{"start": 10.0, "end": 40.0, "duration": 30.0},
                             {"start": 100.0, "end": 130.0, "duration": 30.0}])

    def test_sorts(self):
        m = cc.validate_clip_request([{"start": 100, "end": 130}, {"start": 10, "end": 40}])
        self.assertEqual(m[0]["start"], 10.0)

    def test_empty(self):
        with self.assertRaises(ValueError):
            cc.validate_clip_request([])

    def test_too_many(self):
        with self.assertRaises(ValueError):
            cc.validate_clip_request([{"start": i * 100, "end": i * 100 + 10} for i in range(11)])

    def test_too_short(self):
        with self.assertRaises(ValueError):
            cc.validate_clip_request([{"start": 0, "end": 3}])

    def test_too_long(self):
        with self.assertRaises(ValueError):
            cc.validate_clip_request([{"start": 0, "end": 120}])

    def test_end_before_start(self):
        with self.assertRaises(ValueError):
            cc.validate_clip_request([{"start": 40, "end": 10}])

    def test_overlap(self):
        with self.assertRaises(ValueError):
            cc.validate_clip_request([{"start": 0, "end": 30}, {"start": 20, "end": 50}])

    def test_negative_start(self):
        with self.assertRaises(ValueError):
            cc.validate_clip_request([{"start": -5, "end": 10}])


@unittest.skipUnless(FFMPEG and FFPROBE, "ffmpeg/ffprobe not available")
class TestFFmpegSmoke(unittest.TestCase):
    def test_cut_short_vertical_with_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = _gen_clip(os.path.join(tmp, "long.mp4"), duration=60, w=1280, h=720,
                            title="SOURCE TITLE MUST NOT SURVIVE")
            out = os.path.join(tmp, "short.mp4")
            cc.cut_short(src, 10, 30, out)
            probed = _probe(out)
            self.assertEqual((probed["width"], probed["height"]), (720, 1280))
            self.assertTrue(probed["audio"])
            self.assertAlmostEqual(probed["duration"], 30, delta=1.0)
            # Clean-metadata export: source metadata stripped, and a
            # plain cut carries no AI label (it is not AI-generated).
            tags = _format_tags(out)
            self.assertNotIn("title", tags)
            self.assertNotIn("comment", tags)

    def test_split_and_stitch_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = _gen_clip(os.path.join(tmp, "src.mp4"), duration=20,
                            title="SOURCE TITLE MUST NOT SURVIVE")
            chunks = sw.plan_chunks(20)
            self.assertEqual(len(chunks), 2)
            parts = sw.split_source(src, chunks, tmp)
            self.assertEqual(len(parts), 2)
            out = os.path.join(tmp, "stitched.mp4")
            sw.stitch_chunks(parts, out)
            probed = _probe(out)
            self.assertAlmostEqual(probed["duration"], 20, delta=1.0)
            self.assertTrue(probed["audio"])
            # Clean-metadata export: source metadata stripped, AI label
            # applied on the stored swap output.
            tags = _format_tags(out)
            self.assertNotIn("title", tags)
            self.assertEqual(tags.get("comment"), sw.AI_LABEL_COMMENT)

    def test_single_chunk_stitch_reencodes_and_labels(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = _gen_clip(os.path.join(tmp, "src.mp4"), duration=8,
                            title="SOURCE TITLE MUST NOT SURVIVE")
            out = os.path.join(tmp, "one.mp4")
            sw.stitch_chunks([src], out)
            probed = _probe(out)
            self.assertAlmostEqual(probed["duration"], 8, delta=1.0)
            # No remux: fresh re-encode, source metadata stripped,
            # AI label applied — same as the multi-chunk path.
            tags = _format_tags(out)
            self.assertNotIn("title", tags)
            self.assertEqual(tags.get("comment"), sw.AI_LABEL_COMMENT)


if __name__ == "__main__":
    unittest.main()
