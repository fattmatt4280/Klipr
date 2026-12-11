"""Tests for the TikTok Upload/draft VPS side (Shop Flow v1, 2026-11-30).

Stdlib unittest only, no DB, no network, no spend, no real TikTok
account. Same fake-cursor style as test_external_post_acqr.py: the
fake models renders / brands / external_posts / tiktok_connections /
jobs exactly as the server code queries them. TikTok HTTP goes through
an injected fake transport (no urllib calls at all); ffmpeg goes
through an injected fake `run` (no binary invoked).

Run: python3 -m unittest tests.test_tiktok_draft -v
"""
import datetime
import json
import os
import sys
import tempfile
import unittest
import urllib.error
import uuid
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app.tiktok_draft as td
import app.step6 as s6

TAG = "acqr=ugc-double-stuffed-mock-clip-savage"
NOW = datetime.datetime.now(datetime.timezone.utc)


class FakeResult:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class FakeCursor:
    """Models brands / renders / external_posts / tiktok_connections.

    Rows: brands [id, user_id, name]; renders [id, user_id, brand_id,
    file_path]; posts [id, user_id, brand_id, render_id, platform,
    platform_post_id, cta_keyword, posted_by, acqr_tag, ads_only, flip,
    posted_at]; connections {user_id: [open_id, display_name,
    access_token, refresh_token, access_expires_at, refresh_expires_at]}.
    """

    def __init__(self, conn):
        self.conn = conn
        self._row = None

    def execute(self, sql, params=None):
        s = " ".join(sql.split())
        if s.startswith("SELECT set_config"):
            self._row = None
            return
        if s.startswith("SELECT id FROM brands WHERE id=%s AND user_id=%s"):
            bid, uid = params
            hit = [r for r in self.conn.brands if r[0] == bid and r[1] == uid]
            self._row = (hit[0][0],) if hit else None
            return
        if s.startswith("SELECT id FROM brands WHERE user_id=%s AND name=%s"):
            uid, name = params
            hit = [r for r in self.conn.brands if r[1] == uid and r[2] == name]
            self._row = (hit[0][0],) if hit else None
            return
        if s.startswith("INSERT INTO brands (user_id, name)"):
            uid, name = params
            bid = str(uuid.uuid4())
            self.conn.brands.append([bid, uid, name])
            self._row = (bid,)
            return
        if s.startswith("SELECT file_path FROM renders"):
            rid, uid = params
            hit = [r for r in self.conn.renders if r[0] == rid and r[1] == uid]
            self._row = (hit[0][3],) if hit else None
            return
        if s.startswith("SELECT id FROM renders WHERE id=%s AND user_id=%s AND brand_id=%s"):
            rid, uid, bid = params
            hit = [r for r in self.conn.renders
                   if r[0] == rid and r[1] == uid and r[2] == bid]
            self._row = (hit[0][0],) if hit else None
            return
        if s.startswith("SELECT id FROM renders WHERE id=%s AND user_id=%s"):
            rid, uid = params
            hit = [r for r in self.conn.renders if r[0] == rid and r[1] == uid]
            self._row = (hit[0][0],) if hit else None
            return
        if s.startswith("SELECT open_id, display_name, access_token"):
            (uid,) = params
            if self.conn.fail_connections:
                raise RuntimeError("boom: connections read failed")
            row = self.conn.connections.get(uid)
            self._row = tuple(row) if row else None
            return
        if s.startswith("INSERT INTO tiktok_connections"):
            (uid, open_id, display_name, at, rt, aexp, rexp, scope) = params
            self.conn.connections[uid] = [open_id, display_name, at, rt, aexp, rexp]
            self.conn.saved.append((uid, at, rt))
            self._row = None
            return
        if s.startswith("UPDATE tiktok_connections SET access_token=NULL"):
            (uid,) = params
            if uid in self.conn.connections:
                self.conn.connections[uid][2] = None
                self.conn.connections[uid][3] = None
            self._row = None
            return
        if s.startswith("SELECT count(*) FROM external_posts"):
            (uid,) = params
            if self.conn.fail_count:
                raise RuntimeError("boom: drafts count failed")
            cutoff = NOW - datetime.timedelta(hours=24)
            n = sum(1 for p in self.conn.posts
                    if p[1] == uid and p[4] == "tiktok" and p[7] == "api"
                    and p[11] >= cutoff and "tiktok.com" not in p[5])
            self._row = (n,)
            return
        if s.startswith("SELECT id, brand_id, kind, category, source_origin"):
            aid, uid = params
            hit = [a for a in self.conn.assets if a[0] == aid and a[1] == uid]
            if not hit:
                self._row = None
            else:
                a = hit[0]
                # (id, user_id, brand_id, kind, category, origin, method, hash, status, path)
                self._row = (a[0], a[2], a[3], a[4], a[5], a[6], a[7], a[8], a[9])
            return
        if s.startswith("INSERT INTO external_posts") and "asset_id" in s:
            # Non-swap draft log. A NULL cta does not collide (Postgres
            # unique treats NULLs as distinct).
            (uid, bid, rid, platform, ppid, kw, by, tag, ads_only, flip, asset_id) = params
            if kw is not None and any(p[2] == bid and p[6] == kw for p in self.conn.posts):
                raise Exception('duplicate key value violates unique constraint '
                                '"external_posts_brand_id_cta_keyword_key"')
            pid = str(uuid.uuid4())
            self.conn.posts.append([pid, uid, bid, rid, platform, ppid, kw, by,
                                    tag, ads_only, flip, NOW, asset_id])
            self._row = (pid,)
            return
        if s.startswith("INSERT INTO external_posts"):
            (uid, bid, rid, platform, ppid, kw, by, tag, ads_only, flip) = params
            if any(p[2] == bid and p[6] == kw for p in self.conn.posts):
                raise Exception('duplicate key value violates unique constraint '
                                '"external_posts_brand_id_cta_keyword_key"')
            pid = str(uuid.uuid4())
            self.conn.posts.append([pid, uid, bid, rid, platform, ppid, kw, by,
                                    tag, ads_only, flip, NOW])
            self._row = (pid,)
            return
        if s.startswith("SELECT id FROM external_posts WHERE user_id=%s AND asset_id=%s"):
            uid, aid, kw = params
            hit = [p for p in self.conn.posts
                   if p[1] == uid and len(p) > 12 and p[12] == aid and p[6] == kw and p[7] == "api"]
            self._row = (hit[0][0],) if hit else None
            return
        if s.startswith("SELECT id FROM external_posts WHERE user_id=%s AND render_id IS NULL"):
            uid, kw = params
            hit = [p for p in self.conn.posts
                   if p[1] == uid and p[3] is None and p[6] == kw and p[7] == "api"
                   and (len(p) < 13 or p[12] is None)]
            self._row = (hit[0][0],) if hit else None
            return
        if s.startswith("SELECT id FROM external_posts WHERE user_id=%s AND render_id=%s"):
            uid, rid, kw = params
            hit = [p for p in self.conn.posts
                   if p[1] == uid and p[3] == rid and p[6] == kw and p[7] == "api"]
            self._row = (hit[0][0],) if hit else None
            return
        raise AssertionError(f"unexpected SQL: {sql}")

    def fetchone(self):
        return self._row

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeConn:
    def __init__(self, brands=None, renders=None, connections=None, posts=None, assets=None):
        self.brands = brands if brands is not None else []
        self.renders = renders if renders is not None else []
        self.connections = connections if connections is not None else {}
        self.posts = posts if posts is not None else []
        self.assets = assets if assets is not None else []
        self.saved = []
        self.commits = 0
        # Fault injection for the status-degrade tests: fail the
        # connection read or the drafts-count read outright.
        self.fail_connections = False
        self.fail_count = False

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        self.commits += 1

    def rollback(self):
        pass


class FakeStorage:
    def __init__(self, files):
        self.files = files  # {render_id file_path: bytes}

    def get_path(self, storage_path):
        return storage_path


class FakeTikTokHttp:
    """Records every TikTok call; answers init/upload/token/user-info
    from canned payloads. `uploaded` holds the exact bytes PUT to the
    upload_url, so tests can prove which file went out."""

    def __init__(self, init=None, token=None, user_info=None, put_status=200):
        self.init = init or {"publish_id": "v_inbox_file~v2.123", "upload_url": "https://upload.example/t1"}
        self.token = token or {"access_token": "at-new", "refresh_token": "rt-new",
                               "expires_in": 86400, "refresh_expires_in": 31536000,
                               "open_id": "oid-1", "scope": "user.info.basic,video.upload"}
        self.user_info = user_info
        self.put_status = put_status
        self.calls = []
        self.uploaded = b""

    def __call__(self, method, url, headers=None, body=None):
        self.calls.append((method, url, headers or {}, body))
        if "oauth/token" in url:
            if isinstance(self.token, tuple):
                return self.token
            if isinstance(self.token, Exception):
                raise self.token
            return 200, dict(self.token), b"{}"
        if "user/info" in url:
            if self.user_info is None:
                return 200, {"data": {"user": {"open_id": "oid-1", "display_name": "clip.savage421"}}}, b"{}"
            return self.user_info
        if "inbox/video/init" in url:
            if isinstance(self.init, Exception):
                raise self.init
            if isinstance(self.init, tuple):
                return self.init
            return 200, {"data": dict(self.init)}, b"{}"
        if url.startswith("https://upload.example"):
            self.uploaded += body or b""
            return self.put_status, {}, b"{}"
        raise AssertionError(f"unexpected TikTok URL: {url}")


def _client(http=None):
    return td.TikTokClient("ck-1", "cs-1", "https://klipr.example/tiktok/oauth/callback", http=http)


def _setup(tmpdir, flip_payload=None, http=None, expired_access=False, no_connection=False):
    """A user with one render file on disk + (usually) a live connection."""
    u1 = str(uuid.uuid4())
    b1 = str(uuid.uuid4())
    r1 = str(uuid.uuid4())
    path = os.path.join(tmpdir, "render.mp4")
    with open(path, "wb") as f:
        f.write(b"ORIGINAL-VIDEO-BYTES-0123456789")
    access_exp = NOW - datetime.timedelta(minutes=5) if expired_access else NOW + datetime.timedelta(hours=2)
    conns = {}
    if not no_connection:
        conns[u1] = ["oid-1", "clip.savage421", "at-old", "rt-old", access_exp,
                     NOW + datetime.timedelta(days=300)]
    conn = FakeConn(brands=[[b1, u1, "Shyftd Ink"]],
                    renders=[[r1, u1, b1, path]],
                    connections=conns)
    storage = FakeStorage({path: b"ORIGINAL-VIDEO-BYTES-0123456789"})
    payload = {"render_id": r1, "cta_keyword": "ACQR-TEST-1", "source": "swap_ugc",
               "acqr_tag": TAG, "flip": bool(flip_payload)}
    return u1, b1, r1, path, conn, storage, payload


class TestValidateDraftRequest(unittest.TestCase):
    def test_defaults_flip_false_and_strips(self):
        out = td.validate_draft_request({"render_id": " r1 ", "cta_keyword": " KW ",
                                         "source": "swap_ugc"})
        self.assertEqual(out, {"render_id": "r1", "cta_keyword": "KW", "acqr_tag": None,
                               "source": "swap_ugc", "flip": False})

    def test_flip_true_kept_and_acqr_tag_kept(self):
        out = td.validate_draft_request({"render_id": "r1", "cta_keyword": "KW",
                                         "source": "swap_ugc", "acqr_tag": TAG, "flip": True})
        self.assertTrue(out["flip"])
        self.assertEqual(out["acqr_tag"], TAG)

    def test_rejects_bad_source_flip_type_cta_and_tag(self):
        base = {"render_id": "r1", "cta_keyword": "KW", "source": "swap_ugc"}
        with self.assertRaisesRegex(ValueError, "source must be"):
            td.validate_draft_request({**base, "source": "clip"})
        with self.assertRaisesRegex(ValueError, "flip must be a boolean"):
            td.validate_draft_request({**base, "flip": "true"})
        with self.assertRaisesRegex(ValueError, "cta_keyword"):
            td.validate_draft_request({**base, "cta_keyword": "x" * 65})
        with self.assertRaisesRegex(ValueError, "render_id"):
            td.validate_draft_request({**base, "render_id": ""})
        with self.assertRaisesRegex(ValueError, "acqr_tag"):
            td.validate_draft_request({**base, "acqr_tag": "x" * 201})

    def test_asset_source_cta_optional_and_strips(self):
        asset_id = str(uuid.uuid4())
        out = td.validate_draft_request({"source": "asset", "asset_id": "  " + asset_id + "  "})
        self.assertEqual(out, {"asset_id": asset_id, "cta_keyword": None, "acqr_tag": None,
                               "source": "asset", "flip": False})
        kept = td.validate_draft_request({"source": "asset", "asset_id": asset_id,
                                          "cta_keyword": " KW ", "flip": True, "acqr_tag": TAG})
        self.assertEqual(kept["cta_keyword"], "KW")
        self.assertTrue(kept["flip"])
        self.assertEqual(kept["acqr_tag"], TAG)

    def test_video_url_source_accepts_https_and_omitted_cta(self):
        out = td.validate_draft_request({
            "source": "video_url", "video_url": " https://cdn.example/clip.mp4?token=abc "})
        self.assertEqual(out["source"], "video_url")
        self.assertEqual(out["video_url"], "https://cdn.example/clip.mp4?token=abc")
        self.assertIsNone(out["cta_keyword"])
        self.assertFalse(out["flip"])
        self.assertNotIn("render_id", out)
        self.assertNotIn("asset_id", out)

    def test_non_swap_rejects_bad_inputs(self):
        asset_id = str(uuid.uuid4())
        with self.assertRaisesRegex(ValueError, "asset_id must be a uuid"):
            td.validate_draft_request({"source": "asset", "asset_id": "not-a-uuid"})
        with self.assertRaisesRegex(ValueError, "asset_id is required"):
            td.validate_draft_request({"source": "asset"})
        with self.assertRaisesRegex(ValueError, "cta_keyword must be at most 64"):
            td.validate_draft_request({"source": "asset", "asset_id": asset_id,
                                       "cta_keyword": "x" * 65})
        with self.assertRaisesRegex(ValueError, "flip must be a boolean"):
            td.validate_draft_request({"source": "video_url",
                                       "video_url": "https://cdn.example/a.mp4", "flip": "true"})
        with self.assertRaisesRegex(ValueError, "does not accept video_url"):
            td.validate_draft_request({"source": "swap_ugc", "render_id": "r1",
                                       "cta_keyword": "KW", "video_url": "https://cdn.example/a.mp4"})
        with self.assertRaisesRegex(ValueError, "does not accept render_id"):
            td.validate_draft_request({"source": "asset", "asset_id": asset_id, "render_id": "r1"})

    def test_video_url_rejects_unsafe_urls_without_dns(self):
        bad = [
            "file:///tmp/a.mp4",
            "http://localhost/a.mp4",
            "http://127.0.0.1/a.mp4",
            "http://169.254.169.254/latest/meta-data",
            "http://10.0.0.5/a.mp4",
            "https://user:secret@cdn.example/a.mp4",
            "http://metadata.google.internal/a.mp4",
            "http://[::1]/a.mp4",
            "http://0.0.0.0/a.mp4",
            "",
        ]
        for url in bad:
            with self.assertRaises(ValueError):
                td.validate_draft_video_url(url, resolve=False)

    def test_video_url_resolve_refuses_a_private_answer(self):
        with mock.patch("app.tiktok_draft.socket.getaddrinfo",
                        return_value=[(2, 1, 6, "", ("10.1.2.3", 0))]):
            with self.assertRaisesRegex(ValueError, "not allowed"):
                td.validate_draft_video_url("https://cdn.example/a.mp4", resolve=True)
        with mock.patch("app.tiktok_draft.socket.getaddrinfo",
                        return_value=[(2, 1, 6, "", ("8.8.8.8", 0))]):
            self.assertEqual(
                td.validate_draft_video_url("https://cdn.example/a.mp4", resolve=True),
                "https://cdn.example/a.mp4")


class TestFlip(unittest.TestCase):
    def _run(self, calls, stdout='{"streams": [{"codec_type": "video"}, {"codec_type": "audio"}]}'):
        def run(cmd, timeout=600):
            calls.append(cmd)
            if cmd[0] == "ffprobe":
                return FakeResult(0, stdout=stdout)
            return FakeResult(0)
        return run

    def test_flip_false_returns_source_and_never_calls_ffmpeg(self):
        calls = []
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "a.mp4")
            with open(src, "wb") as f: f.write(b"X")
            path, flipped = td.prepare_upload_file(src, False, tmp, run=self._run(calls))
        self.assertEqual(path, src)
        self.assertFalse(flipped)
        self.assertEqual(calls, [])

    def test_flip_true_hflips_a_temp_copy_and_leaves_source_untouched(self):
        calls = []
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "a.mp4")
            with open(src, "wb") as f: f.write(b"ORIGINAL")
            out_path = os.path.join(tmp, "flipped.mp4")
            with open(out_path, "wb") as f: f.write(b"FLIPPED")  # fake ffmpeg "writes" it
            path, flipped = td.prepare_upload_file(src, True, tmp, run=self._run(calls))
            self.assertTrue(flipped)
            self.assertEqual(path, out_path)
            with open(src, "rb") as f: self.assertEqual(f.read(), b"ORIGINAL")
            ff = [c for c in calls if c[0] == "ffmpeg"][0]
            self.assertIn("-vf", ff)
            self.assertIn("hflip", ff)
            self.assertIn(src, ff)
            self.assertNotIn(out_path, ff[:ff.index("-i") + 2])  # input is src, not the output
            self.assertEqual(ff[-1], out_path)

    def test_flip_failure_raises_and_upload_never_happens(self):
        def run(cmd, timeout=600):
            if cmd[0] == "ffprobe":
                return FakeResult(0, stdout='{"streams": [{"codec_type": "video"}]}')
            return FakeResult(1, stderr="ffmpeg boom")
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "a.mp4")
            with open(src, "wb") as f: f.write(b"X")
            with self.assertRaisesRegex(RuntimeError, "ffmpeg hflip failed"):
                td.prepare_upload_file(src, True, tmp, run=run)


class TestAuthorizeUrl(unittest.TestCase):
    def test_url_has_key_scope_and_verifiable_state(self):
        url = _client().authorize_url("user-1", "signing-secret")
        self.assertTrue(url.startswith("https://www.tiktok.com/v2/auth/authorize/?"))
        self.assertIn("client_key=ck-1", url)
        self.assertIn("scope=user.info.basic%2Cvideo.upload", url)
        self.assertIn("response_type=code", url)
        self.assertNotIn("cs-1", url)  # the secret never appears
        qs = dict(p.split("=", 1) for p in url.split("?", 1)[1].split("&"))
        import urllib.parse
        state = urllib.parse.unquote(qs["state"])
        self.assertTrue(td.TikTokClient.verify_state(state, "signing-secret", "user-1"))
        self.assertFalse(td.TikTokClient.verify_state(state, "signing-secret", "user-2"))
        self.assertFalse(td.TikTokClient.verify_state(state, "wrong-secret", "user-1"))

    def test_unconfigured_client_refuses(self):
        with self.assertRaisesRegex(td.TikTokDraftError, "not configured"):
            td.TikTokClient("", "", "").authorize_url("user-1", "s")


class TestExecuteDraft(unittest.TestCase):
    def _run_ffmpeg(self, calls):
        def run(cmd, timeout=600):
            calls.append(cmd)
            if cmd[0] == "ffprobe":
                return FakeResult(0, stdout='{"streams": [{"codec_type": "video"}, {"codec_type": "audio"}]}')
            if cmd[0] == "ffmpeg":
                open(cmd[-1], "wb").write(b"FLIPPED-VIDEO-BYTES-0123456789")
                return FakeResult(0)
            return FakeResult(0)
        return run

    def test_unflipped_upload_sends_original_bytes_and_logs_row(self):
        http = FakeTikTokHttp()
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, r1, path, conn, storage, payload = _setup(tmp, http=http)
            out = td.execute_tiktok_draft(conn, storage, u1, payload, client=_client(http))
        self.assertEqual(out["publish_id"], "v_inbox_file~v2.123")
        self.assertEqual(out["flip"], False)
        self.assertEqual(out["status"], "sent")
        self.assertEqual(http.uploaded, b"ORIGINAL-VIDEO-BYTES-0123456789")
        self.assertEqual(len(conn.posts), 1)
        post = conn.posts[0]
        self.assertEqual(post[5], "v_inbox_file~v2.123")  # platform_post_id = publish_id
        self.assertEqual(post[7], "api")
        self.assertEqual(post[8], TAG)
        self.assertFalse(post[9])   # ads_only false
        self.assertFalse(post[10])  # flip false
        self.assertEqual(out["external_post_id"], post[0])
        self.assertEqual(out["source"], "swap_ugc")
        self.assertIsNone(out["asset_id"])
        self.assertEqual(out["render_id"], r1)

    def test_flipped_upload_sends_flipped_bytes_and_stores_flip(self):
        http = FakeTikTokHttp()
        calls = []
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, r1, path, conn, storage, payload = _setup(tmp, flip_payload=True, http=http)
            out = td.execute_tiktok_draft(conn, storage, u1, payload, client=_client(http),
                                          run=self._run_ffmpeg(calls))
            with open(path, "rb") as f: self.assertEqual(f.read(), b"ORIGINAL-VIDEO-BYTES-0123456789")
        self.assertTrue(out["flip"])
        self.assertEqual(http.uploaded, b"FLIPPED-VIDEO-BYTES-0123456789")
        self.assertNotEqual(http.uploaded, b"ORIGINAL-VIDEO-BYTES-0123456789")
        self.assertTrue(conn.posts[0][10])  # flip stored on the row
        self.assertEqual(len([c for c in calls if c[0] == "ffmpeg"]), 1)

    def test_foreign_render_is_rejected_before_any_tiktok_call(self):
        http = FakeTikTokHttp()
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, r1, path, conn, storage, payload = _setup(tmp, http=http)
            payload = {**payload, "render_id": str(uuid.uuid4())}
            with self.assertRaisesRegex(td.TikTokDraftError, "render not found"):
                td.execute_tiktok_draft(conn, storage, u1, payload, client=_client(http))
        self.assertEqual(http.calls, [])

    def test_not_connected_is_rejected_before_any_tiktok_call(self):
        http = FakeTikTokHttp()
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, r1, path, conn, storage, payload = _setup(tmp, no_connection=True, http=http)
            with self.assertRaises(td.TikTokDraftError) as ctx:
                td.execute_tiktok_draft(conn, storage, u1, payload, client=_client(http))
            self.assertEqual(ctx.exception.kind, td.KIND_NOT_CONNECTED)
        self.assertEqual(http.calls, [])

    def test_expired_access_token_is_refreshed_and_rotated_token_stored(self):
        http = FakeTikTokHttp()
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, r1, path, conn, storage, payload = _setup(tmp, expired_access=True, http=http)
            out = td.execute_tiktok_draft(conn, storage, u1, payload, client=_client(http))
        self.assertEqual(out["status"], "sent")
        refresh_calls = [c for c in http.calls if "oauth/token" in c[1]]
        self.assertEqual(len(refresh_calls), 1)
        self.assertIn(b"grant_type=refresh_token", refresh_calls[0][3])
        self.assertIn(b"refresh_token=rt-old", refresh_calls[0][3])
        self.assertEqual(conn.connections[u1][2], "at-new")   # new access token stored
        self.assertEqual(conn.connections[u1][3], "rt-new")   # rotated refresh token stored
        init_calls = [c for c in http.calls if "inbox/video/init" in c[1]]
        self.assertIn("Bearer at-new", init_calls[0][2].get("Authorization", ""))

    def test_dead_refresh_token_is_token_expired_and_clears_tokens(self):
        http = FakeTikTokHttp(token=(401, {"error": {"code": "invalid_grant", "message": "bad grant"}}, b"{}"))
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, r1, path, conn, storage, payload = _setup(tmp, expired_access=True, http=http)
            with self.assertRaises(td.TikTokDraftError) as ctx:
                td.execute_tiktok_draft(conn, storage, u1, payload, client=_client(http))
            self.assertEqual(ctx.exception.kind, td.KIND_TOKEN_EXPIRED)
            self.assertIsNone(conn.connections[u1][2])  # access token cleared
            self.assertIsNone(conn.connections[u1][3])  # refresh token cleared

    def test_five_pending_drafts_blocks_a_sixth_without_uploading(self):
        http = FakeTikTokHttp()
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, r1, path, conn, storage, payload = _setup(tmp, http=http)
            for i in range(5):
                conn.posts.append([str(uuid.uuid4()), u1, b1, r1, "tiktok",
                                   f"v_inbox_file~v2.{i}", "KW-%d" % i, "api",
                                   TAG, False, False, NOW])
            with self.assertRaises(td.TikTokDraftError) as ctx:
                td.execute_tiktok_draft(conn, storage, u1, payload, client=_client(http))
            self.assertEqual(ctx.exception.kind, td.KIND_LIMIT_REACHED)
        self.assertEqual(http.calls, [])

    def test_published_draft_does_not_count_against_the_limit(self):
        # A draft finished in-app (live tiktok.com link attached) frees a slot.
        http = FakeTikTokHttp()
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, r1, path, conn, storage, payload = _setup(tmp, http=http)
            for i in range(5):
                conn.posts.append([str(uuid.uuid4()), u1, b1, r1, "tiktok",
                                   "https://www.tiktok.com/@x/video/1", "KW-%d" % i,
                                   "api", TAG, False, False, NOW])
            out = td.execute_tiktok_draft(conn, storage, u1, payload, client=_client(http))
        self.assertEqual(out["status"], "sent")

    def test_tiktok_spam_error_maps_to_limit_reached(self):
        http = FakeTikTokHttp(init=(403, {"error": {"code": "spam_risk_too_many_pending_share",
                                                    "message": "too many"}}, b"{}"))
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, r1, path, conn, storage, payload = _setup(tmp, http=http)
            with self.assertRaises(td.TikTokDraftError) as ctx:
                td.execute_tiktok_draft(conn, storage, u1, payload, client=_client(http))
            self.assertEqual(ctx.exception.kind, td.KIND_LIMIT_REACHED)
        self.assertEqual(len(conn.posts), 0)  # nothing logged on failure


class TestConnectionStatus(unittest.TestCase):
    def test_unconfigured_not_connected_no_handle(self):
        class Cfg:
            tiktok_client_key = ""
            tiktok_client_secret = ""
            tiktok_redirect_uri = ""
            public_base_url = ""
        conn = FakeConn()
        st = td.connection_status(conn, str(uuid.uuid4()), Cfg())
        self.assertEqual(st, {"deployed": True, "configured": False, "connected": False,
                              "handle": None, "drafts_used_today": 0, "drafts_remaining": 5})

    def test_connected_reports_handle_and_remaining(self):
        class Cfg:
            tiktok_client_key = "ck"
            tiktok_client_secret = "cs"
            tiktok_redirect_uri = "https://x.example/cb"
            public_base_url = ""
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, r1, path, conn, storage, payload = _setup(tmp)
            conn.posts.append([str(uuid.uuid4()), u1, b1, r1, "tiktok",
                               "v_inbox_file~v2.9", "KW-1", "api", TAG, False, False, NOW])
            st = td.connection_status(conn, u1, Cfg())
        self.assertTrue(st["connected"])
        self.assertEqual(st["handle"], "clip.savage421")
        self.assertEqual(st["drafts_used_today"], 1)
        self.assertEqual(st["drafts_remaining"], 4)

    def test_dead_refresh_token_is_not_connected(self):
        class Cfg:
            tiktok_client_key = "ck"
            tiktok_client_secret = "cs"
            tiktok_redirect_uri = "https://x.example/cb"
            public_base_url = ""
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, r1, path, conn, storage, payload = _setup(tmp)
            conn.connections[u1][5] = NOW - datetime.timedelta(days=1)  # refresh expired
            st = td.connection_status(conn, u1, Cfg())
        self.assertFalse(st["connected"])
        self.assertIsNone(st["handle"])

    def test_status_degrades_when_drafts_count_raises(self):
        # 2026-12-09: the live Post screen showed a bare "tuple index
        # out of range" instead of a clean not-configured state. A
        # failing drafts count must degrade to 0 used, never 500 the
        # status check — even unconfigured, where the count is the only
        # DB touch.
        class Cfg:
            tiktok_client_key = ""
            tiktok_client_secret = ""
            tiktok_redirect_uri = ""
            public_base_url = ""
        conn = FakeConn()
        conn.fail_count = True
        st = td.connection_status(conn, str(uuid.uuid4()), Cfg())
        self.assertEqual(st, {"deployed": True, "configured": False, "connected": False,
                              "handle": None, "drafts_used_today": 0, "drafts_remaining": 5})

    def test_status_degrades_when_connection_load_raises(self):
        class Cfg:
            tiktok_client_key = "ck"
            tiktok_client_secret = "cs"
            tiktok_redirect_uri = "https://x.example/cb"
            public_base_url = ""
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, r1, path, conn, storage, payload = _setup(tmp)
            conn.fail_connections = True
            st = td.connection_status(conn, u1, Cfg())
        self.assertTrue(st["configured"])
        self.assertFalse(st["connected"])
        self.assertIsNone(st["handle"])
        self.assertEqual(st["drafts_used_today"], 0)

    def test_status_reads_naive_refresh_expiry_as_utc(self):
        # A timestamp-without-tz expiry must not crash the compare
        # (naive vs aware TypeError would 500 the check the same way).
        class Cfg:
            tiktok_client_key = "ck"
            tiktok_client_secret = "cs"
            tiktok_redirect_uri = "https://x.example/cb"
            public_base_url = ""
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, r1, path, conn, storage, payload = _setup(tmp)
            conn.connections[u1][5] = datetime.datetime.now() + datetime.timedelta(days=300)
            st = td.connection_status(conn, u1, Cfg())
            self.assertTrue(st["connected"])
            conn.connections[u1][5] = datetime.datetime.now() - datetime.timedelta(days=1)
            st = td.connection_status(conn, u1, Cfg())
        self.assertFalse(st["connected"])


class TestRecordExternalPostFlip(unittest.TestCase):
    def test_flip_and_ads_only_round_trip_on_the_row(self):
        u1 = str(uuid.uuid4())
        b1 = str(uuid.uuid4())
        r1 = str(uuid.uuid4())
        conn = FakeConn(brands=[[b1, u1, "Shyftd Ink"]],
                        renders=[[r1, u1, b1]])
        out = s6.record_external_post(conn, u1, None, r1, "tiktok", "v_inbox_file~v2.1",
                                      "ACQR-TEST-1", posted_by="api", acqr_tag=TAG,
                                      source="swap_ugc", flip=True, ads_only=False)
        self.assertTrue(out["flip"])
        self.assertFalse(out["ads_only"])
        post = conn.posts[0]
        self.assertTrue(post[10])   # flip
        self.assertFalse(post[9])   # ads_only
        self.assertEqual(post[8], TAG)

    def test_defaults_are_false_for_manual_posts(self):
        u1 = str(uuid.uuid4())
        b1 = str(uuid.uuid4())
        r1 = str(uuid.uuid4())
        conn = FakeConn(brands=[[b1, u1, "Shyftd Ink"]],
                        renders=[[r1, u1, b1]])
        out = s6.record_external_post(conn, u1, b1, r1, "tiktok", "post-1", "KW-1")
        self.assertFalse(out["flip"])
        self.assertFalse(out["ads_only"])


class TestServerRouteWiring(unittest.TestCase):
    """Static check: server.py routes the TikTok endpoints, the worker
    handles the tiktok_draft job kind, and the PATCH handler only
    updates platform_post_id for the owning user."""

    def _server(self):
        return (ROOT / "app" / "server.py").read_text()

    def _worker(self):
        return (ROOT / "app" / "worker.py").read_text()

    def test_draft_and_authorize_are_step6_user_token_routes(self):
        src = self._server()
        self.assertIn('"/tiktok/draft", "/tiktok/oauth/authorize"', src)
        self.assertIn('if path == "/tiktok/draft":', src)
        self.assertIn('if path == "/tiktok/oauth/authorize":', src)
        self.assertIn("validate_draft_request(body)", src)
        # Ownership is checked before enqueue, and a missing render is
        # a 400 — never a 404, which the frontend reads as "not deployed".
        self.assertIn('"render not found for this user"', src)
        self.assertIn('queue.enqueue(conn, user_id, "tiktok_draft"', src)
        self.assertIn('cleaned["source"] == "swap_ugc"', src)
        self.assertIn('cleaned["source"] == "asset"', src)
        self.assertIn('cleaned["source"] == "video_url"', src)
        self.assertIn("validate_draft_video_url(cleaned[\"video_url\"], resolve=True)", src)
        self.assertIn("asset_row_error(row)", src)
        # Same 201 shape for every source.
        self.assertIn('return self._send(201, {"job_id": str(jid), "status": "queued"})', src)

    def test_status_and_callback_intercepted_before_legacy_auth(self):
        src = self._server()
        self.assertIn('if path == "/tiktok/status":', src)
        self.assertIn('if path == "/tiktok/oauth/callback":', src)
        self.assertIn("connection_status(conn, user_id, CONFIG)", src)
        self.assertIn("verify_state(state, CONFIG.swap_signing_secret, user_id)", src)
        self.assertIn("save_connection(conn, user_id, tokens", src)
        # Callback is public (TikTok redirects the browser) — it must
        # not sit behind the user-token check.
        cb = src[src.index('if path == "/tiktok/oauth/callback":'):]
        cb = cb[:cb.index('if path == "/tiktok/status":')]
        self.assertNotIn("_auth_user()", cb)

    def test_status_handler_logs_traceback_and_hides_raw_error(self):
        # 2026-12-09: the Post screen showed the raw "tuple index out
        # of range" repr. The handler must log the traceback to the
        # server log and return a plain message to the app.
        src = self._server()
        st = src[src.index('if path == "/tiktok/status":'):]
        st = st[:st.index('if path == "/edit/options":')]
        self.assertIn("traceback.print_exc()", st)
        self.assertIn('"TikTok status check failed"', st)
        self.assertNotIn('{"error": str(e)}', st)

    def test_patch_handler_is_owner_checked_and_narrow(self):
        src = self._server()
        self.assertIn("def do_PATCH(self):", src)
        self.assertIn('path.startswith("/external_posts/")', src)
        self.assertIn("UPDATE external_posts SET platform_post_id=%s WHERE id=%s AND user_id=%s", src)
        self.assertIn("Access-Control-Allow-Methods\", \"GET, POST, PATCH, OPTIONS\"", src)

    def test_worker_handles_tiktok_draft_and_fails_terminal_kinds(self):
        src = self._worker()
        self.assertIn('elif kind == "tiktok_draft":', src)
        self.assertIn("execute_tiktok_draft(conn, get_storage(CONFIG), user_id, payload, job_id=jid)", src)
        self.assertIn('"publish_id": out["publish_id"]', src)
        self.assertIn('"external_post_id": out["external_post_id"]', src)
        self.assertIn('"render_id": out["render_id"]', src)
        self.assertIn('"status": "sent"', src)
        self.assertIn("td.KIND_INVALID_SOURCE", src)
        self.assertIn("_fail_now(conn, jid, e.message)", src)


def _asset_row(asset_id, user_id, brand_id, path, kind="finished_video", status="active"):
    return (asset_id, user_id, brand_id, kind, "finished_video", "synthetic",
            "assembled", "abc123", status, path)


def _connected(user_id):
    access_exp = NOW + datetime.timedelta(hours=2)
    return {user_id: ["oid-1", "clip.savage421", "at-old", "rt-old", access_exp,
                      NOW + datetime.timedelta(days=300)]}


class _Headers:
    def __init__(self, items):
        self._items = {k.lower(): v for k, v in items.items()}

    def get(self, key, default=None):
        return self._items.get(key.lower(), default)


class _FakeResp:
    def __init__(self, body, headers):
        self._body = body
        self._i = 0
        self.headers = headers

    def read(self, n):
        chunk = self._body[self._i:self._i + n]
        self._i += n
        return chunk

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _FakeOpener:
    def __init__(self, resp=None, exc=None):
        self.resp = resp
        self.exc = exc
        self.urls = []

    def open(self, req, timeout=None):
        self.urls.append(req.full_url)
        if self.exc:
            raise self.exc
        return self.resp


class TestDownloadDraftVideo(unittest.TestCase):
    URL = "https://cdn.example/library/clip.mp4?token=signed"

    def test_video_content_type_is_saved_and_query_is_kept(self):
        opener = _FakeOpener(_FakeResp(b"URL-VIDEO-BYTES", _Headers({"Content-Type": "video/mp4"})))
        with tempfile.TemporaryDirectory() as tmp:
            path = td.download_draft_video(self.URL, tmp, opener=opener, resolve=False)
            with open(path, "rb") as f:
                self.assertEqual(f.read(), b"URL-VIDEO-BYTES")
            self.assertTrue(path.startswith(tmp))
            self.assertEqual(os.path.basename(path), "draft-source.mp4")
        self.assertEqual(opener.urls, [self.URL])

    def test_octet_stream_mp4_sniff_passes_and_html_fails_and_is_removed(self):
        mp4 = b"\x00\x00\x00\x18ftypisom" + b"\x00" * 8
        opener = _FakeOpener(_FakeResp(mp4, _Headers({"Content-Type": "application/octet-stream"})))
        with tempfile.TemporaryDirectory() as tmp:
            path = td.download_draft_video(self.URL, tmp, opener=opener, resolve=False)
            self.assertTrue(os.path.exists(path))
        html = _FakeOpener(_FakeResp(b"<html>nope</html>", _Headers({"Content-Type": "application/octet-stream"})))
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(td.TikTokDraftError) as ctx:
                td.download_draft_video(self.URL, tmp, opener=html, resolve=False)
            self.assertEqual(ctx.exception.kind, td.KIND_INVALID_SOURCE)
            self.assertEqual(os.listdir(tmp), [])

    def test_non_video_type_oversize_and_http_error(self):
        page = _FakeOpener(_FakeResp(b"hi", _Headers({"Content-Type": "text/html"})))
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(td.TikTokDraftError) as ctx:
                td.download_draft_video(self.URL, tmp, opener=page, resolve=False)
            self.assertEqual(ctx.exception.kind, td.KIND_INVALID_SOURCE)
            self.assertIn("Content-Type", str(ctx.exception))
            self.assertEqual(os.listdir(tmp), [])
        huge = _FakeOpener(_FakeResp(b"abcdef", _Headers({
            "Content-Type": "video/mp4", "Content-Length": "999999999"})))
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(td.TikTokDraftError) as ctx:
                td.download_draft_video(self.URL, tmp, opener=huge, resolve=False, max_bytes=4)
            self.assertEqual(ctx.exception.kind, td.KIND_INVALID_SOURCE)
        streamed = _FakeOpener(_FakeResp(b"abcdef", _Headers({"Content-Type": "video/mp4"})))
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(td.TikTokDraftError) as ctx:
                td.download_draft_video(self.URL, tmp, opener=streamed, resolve=False, max_bytes=4)
            self.assertEqual(ctx.exception.kind, td.KIND_INVALID_SOURCE)
            self.assertEqual(os.listdir(tmp), [])
        err = urllib.error.HTTPError(self.URL, 500, "nope", None, None)
        down = _FakeOpener(exc=err)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(td.TikTokDraftError) as ctx:
                td.download_draft_video(self.URL, tmp, opener=down, resolve=False)
            self.assertEqual(ctx.exception.kind, td.KIND_UPLOAD_FAILED)

    def test_redirect_to_loopback_is_refused(self):
        handler = td._DraftRedirectHandler()
        with self.assertRaisesRegex(ValueError, "not allowed"):
            handler.redirect_request(None, None, 302, "Found", {}, "http://127.0.0.1/secret.mp4")
        with self.assertRaisesRegex(ValueError, "not allowed"):
            handler.redirect_request(None, None, 302, "Found", {}, "http://169.254.169.254/x")


class TestNonSwapDraft(unittest.TestCase):
    def _run_ffmpeg(self, calls):
        def run(cmd, timeout=600):
            calls.append(cmd)
            if cmd[0] == "ffprobe":
                return FakeResult(0, stdout='{"streams": [{"codec_type": "video"}]}')
            if cmd[0] == "ffmpeg":
                with open(cmd[-1], "wb") as fh:
                    fh.write(b"FLIPPED-URL-BYTES")
                return FakeResult(0)
            return FakeResult(0)
        return run

    def _asset_setup(self, tmp, kind="finished_video", status="active", file_bytes=b"ASSET-VIDEO-BYTES"):
        u1 = str(uuid.uuid4())
        b1 = str(uuid.uuid4())
        a1 = str(uuid.uuid4())
        path = os.path.join(tmp, "asset.mp4")
        with open(path, "wb") as f:
            f.write(file_bytes)
        conn = FakeConn(brands=[[b1, u1, "FridgeSpy"]],
                        connections=_connected(u1),
                        assets=[_asset_row(a1, u1, b1, path, kind=kind, status=status)])
        return u1, b1, a1, path, conn, FakeStorage({path: file_bytes})

    def test_asset_upload_logs_null_render_and_optional_cta(self):
        http = FakeTikTokHttp()
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, a1, path, conn, storage = self._asset_setup(tmp)
            out = td.execute_tiktok_draft(
                conn, storage, u1,
                {"source": "asset", "asset_id": a1, "acqr_tag": TAG},
                client=_client(http))
        self.assertEqual(out["status"], "sent")
        self.assertEqual(out["source"], "asset")
        self.assertEqual(out["asset_id"], a1)
        self.assertIsNone(out["render_id"])
        self.assertEqual(out["flip"], False)
        self.assertEqual(http.uploaded, b"ASSET-VIDEO-BYTES")
        self.assertEqual(len(conn.posts), 1)
        post = conn.posts[0]
        self.assertIsNone(post[3])          # render_id
        self.assertIsNone(post[6])          # cta omitted
        self.assertEqual(post[7], "api")
        self.assertEqual(post[8], TAG)
        self.assertFalse(post[9])           # ads_only
        self.assertFalse(post[10])          # flip
        self.assertEqual(post[12], a1)      # asset_id
        self.assertEqual(post[2], b1)       # filed under the asset's brand
        self.assertEqual(out["external_post_id"], post[0])
        self.assertFalse(any(b[2] == "Default" for b in conn.brands))

    def test_asset_flip_leaves_the_stored_file_and_sends_the_copy(self):
        http = FakeTikTokHttp()
        calls = []
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, a1, path, conn, storage = self._asset_setup(tmp)
            out = td.execute_tiktok_draft(
                conn, storage, u1,
                {"source": "asset", "asset_id": a1, "flip": True, "cta_keyword": "FRIDGE"},
                client=_client(http), run=self._run_ffmpeg(calls))
            with open(path, "rb") as f:
                self.assertEqual(f.read(), b"ASSET-VIDEO-BYTES")
        self.assertTrue(out["flip"])
        self.assertEqual(http.uploaded, b"FLIPPED-URL-BYTES")
        self.assertEqual(conn.posts[0][6], "FRIDGE")
        self.assertTrue(conn.posts[0][10])

    def test_foreign_photo_and_inactive_assets_never_call_tiktok(self):
        http = FakeTikTokHttp()
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, a1, path, conn, storage = self._asset_setup(tmp)
            with self.assertRaises(td.TikTokDraftError) as ctx:
                td.execute_tiktok_draft(
                    conn, storage, u1,
                    {"source": "asset", "asset_id": str(uuid.uuid4())},
                    client=_client(http))
            self.assertEqual(ctx.exception.kind, td.KIND_INVALID_SOURCE)
            self.assertIn("asset not found", str(ctx.exception))
            conn.assets[0] = _asset_row(a1, u1, b1, path, kind="photo", status="active")
            with self.assertRaisesRegex(td.TikTokDraftError, "kind=photo"):
                td.execute_tiktok_draft(
                    conn, storage, u1, {"source": "asset", "asset_id": a1},
                    client=_client(http))
            conn.assets[0] = _asset_row(a1, u1, b1, path, kind="video_clip", status="quarantined")
            with self.assertRaisesRegex(td.TikTokDraftError, "not active"):
                td.execute_tiktok_draft(
                    conn, storage, u1, {"source": "asset", "asset_id": a1},
                    client=_client(http))
        self.assertEqual(http.calls, [])
        self.assertEqual(conn.posts, [])

    def test_missing_asset_file_is_upload_failed_and_reference_video_is_accepted(self):
        http = FakeTikTokHttp()
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, a1, path, conn, storage = self._asset_setup(tmp, kind="reference_video")
            os.remove(path)
            with self.assertRaises(td.TikTokDraftError) as ctx:
                td.execute_tiktok_draft(
                    conn, storage, u1, {"source": "asset", "asset_id": a1},
                    client=_client(http))
            self.assertEqual(ctx.exception.kind, td.KIND_UPLOAD_FAILED)
            self.assertEqual(http.calls, [])
            with open(path, "wb") as f:
                f.write(b"REF-VIDEO")
            out = td.execute_tiktok_draft(
                conn, storage, u1, {"source": "asset", "asset_id": a1},
                client=_client(http))
        self.assertEqual(out["status"], "sent")
        self.assertEqual(http.uploaded, b"REF-VIDEO")

    def test_oversized_local_file_is_invalid_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "big.mp4")
            with open(path, "wb") as f:
                f.write(b"12345")
            with self.assertRaises(td.TikTokDraftError) as ctx:
                td.assert_local_video(path, max_bytes=4)
            self.assertEqual(ctx.exception.kind, td.KIND_INVALID_SOURCE)

    def test_video_url_uploads_downloaded_bytes_and_deletes_the_temp_file(self):
        http = FakeTikTokHttp()
        seen = {}

        def download(url, tmpdir):
            path = os.path.join(tmpdir, "draft-source.mp4")
            with open(path, "wb") as f:
                f.write(b"DOWNLOADED-VIDEO")
            seen["url"] = url
            seen["path"] = path
            return path

        u1 = str(uuid.uuid4())
        conn = FakeConn(connections=_connected(u1))
        url = "https://cdn.example/fridge.mp4?token=signed"
        out = td.execute_tiktok_draft(
            conn, FakeStorage({}), u1,
            {"source": "video_url", "video_url": url, "cta_keyword": " SPY "},
            client=_client(http), download=download)
        self.assertEqual(seen["url"], url)
        self.assertFalse(os.path.exists(seen["path"]))
        self.assertEqual(http.uploaded, b"DOWNLOADED-VIDEO")
        self.assertEqual(out["source"], "video_url")
        self.assertIsNone(out["render_id"])
        self.assertIsNone(out["asset_id"])
        self.assertEqual(out["status"], "sent")
        post = conn.posts[0]
        self.assertEqual(post[6], "SPY")
        self.assertIsNone(post[3])
        self.assertIsNone(post[12])
        self.assertTrue(any(b[2] == "Default" for b in conn.brands))

    def test_video_url_flip_and_failed_upload_still_removes_the_download(self):
        calls = []
        seen = {}

        def download(url, tmpdir):
            path = os.path.join(tmpdir, "draft-source.mp4")
            with open(path, "wb") as f:
                f.write(b"DOWNLOADED-VIDEO")
            seen["path"] = path
            return path

        u1 = str(uuid.uuid4())
        conn = FakeConn(connections=_connected(u1))
        http = FakeTikTokHttp()
        out = td.execute_tiktok_draft(
            conn, FakeStorage({}), u1,
            {"source": "video_url", "video_url": "https://cdn.example/a.mp4", "flip": True},
            client=_client(http), download=download, run=self._run_ffmpeg(calls))
        self.assertEqual(http.uploaded, b"FLIPPED-URL-BYTES")
        self.assertTrue(out["flip"])
        self.assertFalse(os.path.exists(seen["path"]))
        self.assertIsNone(conn.posts[0][6])  # cta omitted

        seen2 = {}

        def download_fail(url, tmpdir):
            path = os.path.join(tmpdir, "draft-source.mp4")
            with open(path, "wb") as f:
                f.write(b"DOWNLOADED-VIDEO")
            seen2["path"] = path
            return path

        http2 = FakeTikTokHttp(put_status=500)
        with self.assertRaises(td.TikTokDraftError):
            td.execute_tiktok_draft(
                conn, FakeStorage({}), u1,
                {"source": "video_url", "video_url": "https://cdn.example/a.mp4"},
                client=_client(http2), download=download_fail)
        self.assertFalse(os.path.exists(seen2["path"]))

    def test_not_connected_and_daily_limit_skip_the_download(self):
        calls = []

        def download(url, tmpdir):
            calls.append(url)
            raise AssertionError("download should not run")

        u1 = str(uuid.uuid4())
        conn = FakeConn()
        http = FakeTikTokHttp()
        payload = {"source": "video_url", "video_url": "https://cdn.example/a.mp4"}
        with self.assertRaises(td.TikTokDraftError) as ctx:
            td.execute_tiktok_draft(conn, FakeStorage({}), u1, payload,
                                    client=_client(http), download=download)
        self.assertEqual(ctx.exception.kind, td.KIND_NOT_CONNECTED)
        conn.connections = _connected(u1)
        b1 = str(uuid.uuid4())
        conn.brands.append([b1, u1, "FridgeSpy"])
        for i in range(5):
            conn.posts.append([str(uuid.uuid4()), u1, b1, None, "tiktok",
                               f"v_inbox_file~v2.{i}", "KW-%d" % i, "api",
                               None, False, False, NOW, None])
        with self.assertRaises(td.TikTokDraftError) as ctx:
            td.execute_tiktok_draft(conn, FakeStorage({}), u1, payload,
                                    client=_client(http), download=download)
        self.assertEqual(ctx.exception.kind, td.KIND_LIMIT_REACHED)
        self.assertEqual(calls, [])
        self.assertEqual(http.calls, [])

    def test_duplicate_cta_reuses_the_row_and_null_cta_does_not_collide(self):
        http = FakeTikTokHttp()
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, a1, path, conn, storage = self._asset_setup(tmp)
            first = td.execute_tiktok_draft(
                conn, storage, u1,
                {"source": "asset", "asset_id": a1, "cta_keyword": "SAME"},
                client=_client(http))
            second = td.execute_tiktok_draft(
                conn, storage, u1,
                {"source": "asset", "asset_id": a1, "cta_keyword": "SAME"},
                client=_client(http))
        self.assertEqual(first["external_post_id"], second["external_post_id"])
        self.assertEqual(len(conn.posts), 1)
        u2 = str(uuid.uuid4())
        conn2 = FakeConn(connections=_connected(u2))
        http2 = FakeTikTokHttp()

        def download(url, tmpdir):
            path = os.path.join(tmpdir, "draft-source.mp4")
            with open(path, "wb") as f:
                f.write(b"V")
            return path

        td.execute_tiktok_draft(
            conn2, FakeStorage({}), u2,
            {"source": "video_url", "video_url": "https://cdn.example/a.mp4"},
            client=_client(http2), download=download)
        td.execute_tiktok_draft(
            conn2, FakeStorage({}), u2,
            {"source": "video_url", "video_url": "https://cdn.example/b.mp4"},
            client=_client(http2), download=download)
        self.assertEqual(len(conn2.posts), 2)
        self.assertIsNone(conn2.posts[0][6])
        self.assertIsNone(conn2.posts[1][6])

    def test_bad_video_url_payload_is_terminal_invalid_source(self):
        http = FakeTikTokHttp()
        u1 = str(uuid.uuid4())
        conn = FakeConn(connections=_connected(u1))
        with self.assertRaises(td.TikTokDraftError) as ctx:
            td.execute_tiktok_draft(
                conn, FakeStorage({}), u1,
                {"source": "video_url", "video_url": "http://127.0.0.1/a.mp4"},
                client=_client(http))
        self.assertEqual(ctx.exception.kind, td.KIND_INVALID_SOURCE)
        self.assertEqual(http.calls, [])

    def test_schema_allows_null_render_and_asset_id(self):
        schema = (ROOT / "db" / "schema.sql").read_text()
        self.assertIn("asset_id uuid REFERENCES assets(id)", schema)
        self.assertNotIn("render_id uuid NOT NULL", schema)
        self.assertNotIn("cta_keyword text NOT NULL", schema)
        migration = (ROOT / "db" / "migrations" / "20261211_tiktok_draft_any_video.sql").read_text()
        self.assertIn("ALTER COLUMN render_id DROP NOT NULL", migration)
        self.assertIn("ALTER COLUMN cta_keyword DROP NOT NULL", migration)
        self.assertIn("ADD COLUMN IF NOT EXISTS asset_id", migration)


if __name__ == "__main__":
    unittest.main()
