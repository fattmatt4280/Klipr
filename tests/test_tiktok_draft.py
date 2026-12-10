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
import uuid
from pathlib import Path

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
    def __init__(self, brands=None, renders=None, connections=None, posts=None):
        self.brands = brands if brands is not None else []
        self.renders = renders if renders is not None else []
        self.connections = connections if connections is not None else {}
        self.posts = posts if posts is not None else []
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
        self.assertIn("_fail_now(conn, jid, e.message)", src)


if __name__ == "__main__":
    unittest.main()
