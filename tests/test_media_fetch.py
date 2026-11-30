"""Tests for POST /media/fetch (Import from link, v1 own-content only).

Stdlib unittest only, no DB, no network, no real yt-dlp download:
subprocess calls are mocked, and the DB is a scripted fake cursor.
Run: python3 -m unittest discover -s tests -v
"""
import json
import os
import re
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import media_fetch as mf
from app.storage import LocalStorage


class TestValidateUrl(unittest.TestCase):
    def test_accepts_youtube_watch_shorts_and_youtu_be(self):
        for url in (
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "https://youtube.com/shorts/abc123XYZ",
            "https://youtu.be/dQw4w9WgXcQ",
            "https://m.youtube.com/watch?v=dQw4w9WgXcQ",
        ):
            platform, canonical = mf.validate_media_url(url)
            self.assertEqual(platform, "youtube")
            self.assertEqual(canonical, url)

    def test_accepts_tiktok_video_and_instagram_reel_post(self):
        platform, _ = mf.validate_media_url("https://www.tiktok.com/@someone/video/7234567890123456789")
        self.assertEqual(platform, "tiktok")
        platform, _ = mf.validate_media_url("https://www.instagram.com/reel/AbC123xyz/")
        self.assertEqual(platform, "instagram")
        platform, _ = mf.validate_media_url("https://instagram.com/p/AbC123xyz/")
        self.assertEqual(platform, "instagram")

    def test_rejects_other_hosts_and_schemes(self):
        for url in ("https://vimeo.com/123", "https://example.com/video.mp4", "ftp://youtube.com/watch?v=x", "", "not a url"):
            with self.assertRaises(ValueError, msg=url):
                mf.validate_media_url(url)

    def test_rejects_playlists_channels_live_and_profiles(self):
        bad = (
            "https://www.youtube.com/watch?v=x&list=PL123",
            "https://www.youtube.com/playlist?list=PL123",
            "https://www.youtube.com/channel/UC123",
            "https://www.youtube.com/@someone",
            "https://www.youtube.com/live/abc",
            "https://www.youtube.com/watch",
            "https://www.tiktok.com/@someone",
            "https://www.tiktok.com/live",
            "https://www.instagram.com/stories/someone/123",
            "https://www.instagram.com/explore/",
            "https://www.instagram.com/someone/",
        )
        for url in bad:
            with self.assertRaises(ValueError, msg=url):
                mf.validate_media_url(url)


class _FakeRun:
    """Fake subprocess.run for download_and_prepare: canned probe/ffprobe,
    and writes a dummy file for the download call."""

    def __init__(self, probe_duration=30):
        self.probe_duration = probe_duration
        self.calls = []

    def __call__(self, cmd, timeout=None):
        self.calls.append(cmd)
        res = mock.Mock()
        res.returncode = 0
        res.stderr = ""
        if "--dump-json" in cmd:
            res.stdout = json.dumps({"duration": self.probe_duration, "uploader": "fattmatt",
                                     "title": "Test reel", "is_live": False}) + "\n"
            return res
        if cmd[0] == "ffprobe":
            res.stdout = json.dumps({"format": {"duration": "30.0"}, "streams": []})
            return res
        # download call: create the -o output file
        if "-o" in cmd:
            out = cmd[cmd.index("-o") + 1]
            out_path = out.replace("%(ext)s", "mp3" if "--extract-audio" in cmd else "mp4")
            Path(out_path).write_bytes(b"fake-media-bytes" * 100)
            res.stdout = ""
            return res
        res.stdout = ""
        return res


class TestDownloadAndPrepare(unittest.TestCase):
    def test_audio_download_mocked(self):
        fake = _FakeRun(probe_duration=30)
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(mf, "_run", fake):
                out = mf.download_and_prepare("https://youtu.be/dQw4w9WgXcQ", "audio", tmp)
            self.assertEqual(out["mime"], "audio/mpeg")
            self.assertTrue(out["file_path"].endswith(".mp3"))
            self.assertEqual(out["duration"], 30.0)
            self.assertEqual(out["uploader"], "fattmatt")
            self.assertEqual(out["platform"], "youtube")
            self.assertTrue(os.path.exists(out["file_path"]))

    def test_video_download_mocked(self):
        fake = _FakeRun(probe_duration=45)
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(mf, "_run", fake):
                out = mf.download_and_prepare("https://www.tiktok.com/@x/video/123", "video", tmp)
        self.assertEqual(out["mime"], "video/mp4")
        self.assertTrue(out["file_path"].endswith(".mp4"))

    def test_duration_over_60s_rejected_at_probe(self):
        fake = _FakeRun(probe_duration=61)
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(mf, "_run", fake):
                with self.assertRaises(ValueError):
                    mf.download_and_prepare("https://youtu.be/dQw4w9WgXcQ", "audio", tmp)

    def test_bad_format_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                mf.download_and_prepare("https://youtu.be/dQw4w9WgXcQ", "image", tmp)


class TestYoutubeCookies(unittest.TestCase):
    """YouTube-only cookies file: --cookies <file> replaces --no-cookies
    in the probe and the download, only for YouTube, only when a readable
    file exists. Everything else stays on --no-cookies."""

    YT_URL = "https://youtu.be/dQw4w9WgXcQ"
    IG_URL = "https://www.instagram.com/reel/Dd61iQoh4SN/"
    TT_URL = "https://www.tiktok.com/@x/video/123"

    def _download(self, url, fmt="audio", cookies_env=None):
        """Run download_and_prepare with mocked _run. cookies_env is the
        YTDLP_COOKIES_FILE value (None = env var unset). Returns the fake."""
        fake = _FakeRun(probe_duration=30)
        env = {} if cookies_env is None else {"YTDLP_COOKIES_FILE": cookies_env}
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, env, clear=True):
                with mock.patch.object(mf, "_run", fake):
                    mf.download_and_prepare(url, fmt, tmp)
        return fake

    @staticmethod
    def _probe_and_download(fake):
        probe = next(c for c in fake.calls if "--dump-json" in c)
        download = next(c for c in fake.calls if "-o" in c)
        return probe, download

    def test_no_cookies_file_keeps_no_cookies(self):
        fake = self._download(self.YT_URL, cookies_env="/tmp/definitely-not-here-12345.txt")
        probe, download = self._probe_and_download(fake)
        self.assertIn("--no-cookies", probe)
        self.assertNotIn("--cookies", probe)
        self.assertIn("--no-cookies", download)
        self.assertNotIn("--cookies", download)

    def test_env_unset_keeps_no_cookies(self):
        fake = self._download(self.YT_URL)
        probe, download = self._probe_and_download(fake)
        self.assertIn("--no-cookies", probe)
        self.assertNotIn("--cookies", probe)
        self.assertIn("--no-cookies", download)
        self.assertNotIn("--cookies", download)

    def test_cookies_file_used_for_youtube_probe_and_download(self):
        with tempfile.TemporaryDirectory() as cdir:
            cookies = os.path.join(cdir, "cookies.txt")
            Path(cookies).write_text("# Netscape HTTP Cookie File\n")
            for fmt in ("audio", "video"):
                fake = self._download(self.YT_URL, fmt=fmt, cookies_env=cookies)
                probe, download = self._probe_and_download(fake)
                self.assertIn("--cookies", probe)
                self.assertIn(cookies, probe)
                self.assertNotIn("--no-cookies", probe)
                self.assertIn("--cookies", download)
                self.assertIn(cookies, download)
                self.assertNotIn("--no-cookies", download)

    def test_cookies_file_ignored_for_instagram_and_tiktok(self):
        with tempfile.TemporaryDirectory() as cdir:
            cookies = os.path.join(cdir, "cookies.txt")
            Path(cookies).write_text("# Netscape HTTP Cookie File\n")
            for url in (self.IG_URL, self.TT_URL):
                fake = self._download(url, fmt="video", cookies_env=cookies)
                probe, download = self._probe_and_download(fake)
                self.assertIn("--no-cookies", probe)
                self.assertNotIn("--cookies", probe)
                self.assertIn("--no-cookies", download)
                self.assertNotIn("--cookies", download)

    def test_unreadable_cookies_file_falls_back_to_no_cookies(self):
        with tempfile.TemporaryDirectory() as cdir:
            cookies = os.path.join(cdir, "cookies.txt")
            Path(cookies).write_text("# Netscape HTTP Cookie File\n")
            with mock.patch("os.access", return_value=False):
                fake = self._download(self.YT_URL, cookies_env=cookies)
        probe, download = self._probe_and_download(fake)
        self.assertIn("--no-cookies", probe)
        self.assertNotIn("--cookies", probe)
        self.assertIn("--no-cookies", download)
        self.assertNotIn("--cookies", download)


class _FakeCursor:
    def __init__(self, fetch_returns):
        self.fetch_returns = list(fetch_returns)
        self.sql = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        self.sql.append(sql)

    def fetchone(self):
        return self.fetch_returns.pop(0) if self.fetch_returns else None


class _FakeConn:
    def __init__(self, fetch_returns):
        self.cursor_obj = _FakeCursor(fetch_returns)
        self.commits = 0
        self.rollbacks = 0

    def cursor(self):
        return self.cursor_obj

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


class TestStoreImportedAsset(unittest.TestCase):
    def test_stores_quarantined_asset_with_existing_enums(self):
        from app import step6 as s6

        asset_id = uuid.uuid4()
        with tempfile.TemporaryDirectory() as tmp:
            store = LocalStorage(os.path.join(tmp, "storage"))
            src = os.path.join(tmp, "clip.mp3")
            Path(src).write_bytes(b"audio-bytes")
            conn = _FakeConn([
                ("brand-id",),   # _check_brand
                None,            # live (active/quarantined) duplicate check
                None,            # archived duplicate check
                (asset_id, "quarantined", "u/b/audio/clip.mp3", "deadbeef"),
            ])
            out = s6.store_imported_asset(conn, store, "user-1", "brand-1", "audio",
                                          "media-fetch-job.mp3", src, "audio/mpeg",
                                          width=None, height=None, duration=30.0,
                                          description="Imported from youtube: https://youtu.be/x")
            self.assertEqual(out["id"], str(asset_id))
            self.assertEqual(out["status"], "quarantined")
            self.assertFalse(out["reactivated"])
            self.assertEqual(conn.commits, 1)
            # The stored file actually landed in LocalStorage.
            self.assertTrue(os.path.exists(store.get_path("user-1/brand-1/audio/media-fetch-job.mp3")))
        insert_sql = " ".join(conn.cursor_obj.sql)
        self.assertIn("'source_video'", insert_sql)
        self.assertIn("'authentic'", insert_sql)
        self.assertIn("'original'", insert_sql)

    def test_execute_media_fetch_rejects_missing_attestation(self):
        with self.assertRaises(ValueError):
            mf.execute_media_fetch(mock.Mock(), mock.Mock(), "u1",
                                   {"brand_id": "b1", "url": "https://youtu.be/x",
                                    "format": "audio", "attest_own_content": False})

    def test_execute_media_fetch_success_mocked_download(self):
        from app import step6 as s6

        asset_id = uuid.uuid4()
        with tempfile.TemporaryDirectory() as tmp:
            store = LocalStorage(os.path.join(tmp, "storage"))
            src = os.path.join(tmp, "dl.mp3")
            Path(src).write_bytes(b"audio-bytes")
            prepared = {"file_path": src, "mime": "audio/mpeg", "width": None,
                        "height": None, "duration": 30.0, "uploader": "fattmatt",
                        "title": "My reel", "platform": "youtube",
                        "source_url": "https://youtu.be/dQw4w9WgXcQ"}
            conn = _FakeConn([
                ("brand-1",),  # _check_brand (inside store_imported_asset)
                None,          # live (active/quarantined) duplicate check
                None,          # archived duplicate check
                (asset_id, "quarantined", "u/b/audio/f.mp3", "deadbeef"),
            ])
            with mock.patch.object(mf, "download_and_prepare", return_value=prepared):
                out = mf.execute_media_fetch(
                    conn, store, "user-1",
                    {"brand_id": "brand-1", "url": "https://youtu.be/dQw4w9WgXcQ",
                     "format": "audio", "attest_own_content": True}, job_id="job-1")
        self.assertEqual(out["asset_id"], str(asset_id))
        self.assertEqual(out["status"], "quarantined")
        self.assertEqual(out["source_url"], "https://youtu.be/dQw4w9WgXcQ")
        self.assertEqual(out["uploader"], "fattmatt")


class TestDuplicateHashDedup(unittest.TestCase):
    """2026-11-26: re-importing the same link must reuse the existing
    live asset instead of creating a second row that then fails to
    activate with 'duplicate active hash' (assets_active_hash_unique)."""

    def test_store_returns_existing_active_instead_of_inserting(self):
        from app import step6 as s6

        existing_id = uuid.uuid4()
        with tempfile.TemporaryDirectory() as tmp:
            store = LocalStorage(os.path.join(tmp, "storage"))
            src = os.path.join(tmp, "clip.mp3")
            Path(src).write_bytes(b"audio-bytes")
            conn = _FakeConn([
                ("brand-id",),  # _check_brand
                (existing_id, "u/b/audio/clip.mp3", "active"),  # live dup: id, path, status
            ])
            out = s6.store_imported_asset(conn, store, "user-1", "brand-1", "audio",
                                          "media-fetch-job.mp3", src, "audio/mpeg",
                                          duration=30.0, description="dup")
            self.assertEqual(out["id"], str(existing_id))
            self.assertEqual(out["status"], "active")
            self.assertTrue(out["duplicate"])
            # No second file stored.
            self.assertFalse(os.path.exists(store.get_path("user-1/brand-1/audio/media-fetch-job.mp3")))
            self.assertNotIn("INSERT INTO assets", " ".join(conn.cursor_obj.sql))

    def test_store_returns_existing_quarantined_and_updates_it(self):
        from app import step6 as s6

        existing_id = uuid.uuid4()
        with tempfile.TemporaryDirectory() as tmp:
            store = LocalStorage(os.path.join(tmp, "storage"))
            src = os.path.join(tmp, "clip.mp3")
            Path(src).write_bytes(b"audio-bytes")
            conn = _FakeConn([
                ("brand-id",),
                (existing_id, "u/b/audio/clip.mp3", "quarantined"),  # live dup: id, path, status
                (existing_id, "quarantined", "u/b/audio/clip.mp3", "deadbeef"),  # UPDATE
            ])
            out = s6.store_imported_asset(conn, store, "user-1", "brand-1", "audio",
                                          "media-fetch-job.mp3", src, "audio/mpeg",
                                          duration=30.0, description="dup")
            self.assertEqual(out["id"], str(existing_id))
            self.assertEqual(out["status"], "quarantined")
            self.assertTrue(out["duplicate"])

    def test_activate_is_idempotent_when_already_active(self):
        from app import step6 as s6

        asset_id = uuid.uuid4()
        conn = _FakeConn([
            (asset_id, "brand-1", "audio", "source_video", "authentic",
             "original", "deadbeef", "active", "u/b/audio/clip.mp3"),
        ])
        out = s6.activate_asset(conn, "user-1", str(asset_id))
        self.assertEqual(out, {"id": str(asset_id), "status": "active", "duplicate": False})

    def test_activate_returns_existing_active_on_duplicate_hash(self):
        from app import step6 as s6

        dup_id, live_id = uuid.uuid4(), uuid.uuid4()
        conn = _FakeConn([
            (dup_id, "brand-1", "audio", "source_video", "authentic",
             "original", "deadbeef", "quarantined", "u/b/audio/clip2.mp3"),
            (live_id,),  # another active asset with the same hash
        ])
        out = s6.activate_asset(conn, "user-1", str(dup_id))
        self.assertEqual(out, {"id": str(live_id), "status": "active", "duplicate": True})
        self.assertNotIn("UPDATE assets SET status='active'", " ".join(conn.cursor_obj.sql))

    def test_activate_normal_quarantined_to_active(self):
        from app import step6 as s6

        asset_id = uuid.uuid4()
        conn = _FakeConn([
            (asset_id, "brand-1", "audio", "source_video", "authentic",
             "original", "deadbeef", "quarantined", "u/b/audio/clip.mp3"),
            None,  # no other active asset with this hash
            (asset_id, "active"),  # UPDATE ... RETURNING
        ])
        out = s6.activate_asset(conn, "user-1", str(asset_id))
        self.assertEqual(out, {"id": str(asset_id), "status": "active", "duplicate": False})


class TestEnumConsistencyWithSchema(unittest.TestCase):
    """The spec's source_origin=<host> / production_method='imported_link'
    would violate db/schema.sql CHECKs. Prove the values the code actually
    uses are the existing enum values, and the spec values are not."""

    def test_code_values_are_in_schema_enums(self):
        schema = (ROOT / "db" / "schema.sql").read_text()
        kinds = re.search(r"kind text CHECK \(kind IN \(([^)]+)\)\)", schema).group(1)
        cats = re.search(r"category text CHECK \(category IN \(([^)]+)\)\)", schema).group(1)
        origins = re.search(r"source_origin text CHECK \(source_origin IN \(([^)]+)\)\)", schema).group(1)
        methods = re.search(r"production_method text CHECK \(production_method IN \(([^)]+)\)\)", schema).group(1)
        for value, enum in (("'audio'", kinds), ("'video_clip'", kinds),
                            ("'source_video'", cats), ("'authentic'", origins),
                            ("'original'", methods)):
            self.assertIn(value, enum, f"{value} not in schema enum {enum}")
        for value, enum in (("'youtube'", origins), ("'imported_link'", methods)):
            self.assertNotIn(value, enum, f"spec value {value} must NOT be in schema enum")


class TestWiring(unittest.TestCase):
    def test_route_and_worker_and_queue_wired(self):
        server = (ROOT / "app" / "server.py").read_text()
        worker = (ROOT / "app" / "worker.py").read_text()
        queue_src = (ROOT / "app" / "queue.py").read_text()
        self.assertIn('"/media/fetch"', server)
        self.assertIn('"media_fetch"', server)
        self.assertIn('kind == "media_fetch"', worker)
        self.assertIn("def set_result", queue_src)
        # Route is inside the Step 6 user-token-only block (admin -> 403).
        self.assertIn("admin token cannot write another user's private assets", server)


if __name__ == "__main__":
    unittest.main()
