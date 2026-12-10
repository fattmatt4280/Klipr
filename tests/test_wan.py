"""Tests for Wan 3.0 video generation (Dajavue, 2026-12-10).

Stdlib unittest only, no DB, no network, no spend, no real Qwen
Cloud key. Same fake-cursor style as test_tiktok_draft.py: the fake
models assets / renders / jobs exactly as the server code queries
them. Wan HTTP goes through an injected fake transport (no urllib
calls at all); the poll sleep is injected (no real waiting); ffprobe
is patched out (no binary invoked).

Run: python3 -m unittest tests.test_wan -v
"""
import base64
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

import app.wan as wn

FAKE_KEY = "sk-ws-testkey-0123456789abcdef"
BASE = "https://ap-southeast-1.maas.qwencloudapi.com/api/v1"
VIDEO_URL = "https://video.example/wan-task-1.mp4"
VIDEO_BYTES = b"FAKE-WAN-MP4-BYTES-0123456789"


def _image_row(asset_id, brand_id, user_id, kind="photo", status="active",
               storage_path="img/face.jpg"):
    # _check_asset_owner row: id, brand_id, kind, category,
    # source_origin, production_method, hash, status, storage_path
    # (plus the owning user_id as a 10th element, so the fake can
    # enforce the same ownership check the SQL WHERE does).
    return (asset_id, brand_id, kind, "character_reference", "authentic",
            "original", "hash", status, storage_path, user_id)


class FakeCursor:
    """Models assets / renders / jobs as wan.execute_wan_video and
    queue.set_result query them."""

    def __init__(self, conn):
        self.conn = conn
        self._row = None

    def execute(self, sql, params=None):
        s = " ".join(sql.split())
        if s.startswith("SELECT set_config"):
            self._row = None
            return
        if s.startswith("SELECT id, brand_id, kind, category, source_origin"):
            row = self.conn.assets.get(str(params[0]))
            if row and str(row[9]) == str(params[1]):
                self._row = row
            else:
                self._row = None
            return
        if s.startswith("INSERT INTO assets"):
            aid = str(uuid.uuid4())
            self.conn.asset_inserts.append(params)
            self._row = (aid,)
            return
        if s.startswith("INSERT INTO renders"):
            self.conn.renders.append(list(params))
            self._row = (params[0],)
            return
        if s.startswith("UPDATE jobs SET payload"):
            self.conn.job_results.append(json.loads(params[0]))
            self._row = None
            return
        raise AssertionError(f"unexpected SQL: {sql}")

    def fetchone(self):
        return self._row

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeConn:
    def __init__(self, assets=None):
        self.assets = assets if assets is not None else {}
        self.asset_inserts = []
        self.renders = []
        self.job_results = []
        self.commits = 0

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        self.commits += 1

    def rollback(self):
        pass


class FakeStorage:
    def __init__(self, files, keep_dir):
        self.files = files  # rel_path -> local path
        self.keep_dir = keep_dir
        self.puts = []

    def get_path(self, rel_path):
        return self.files[rel_path]

    def put(self, user_id, brand_id, kind, filename, local_path):
        self.puts.append((user_id, brand_id, kind, filename))
        rel = f"wan/{filename}"
        dest = os.path.join(self.keep_dir, filename)
        shutil.copyfile(local_path, dest)
        self.files[rel] = dest
        return rel


class FakeWanHttp:
    """Records every Wan call; answers create/poll/download from a
    scripted poll sequence. `poll_statuses` is consumed in order;
    the last entry repeats. `create` / `download` may be an Exception
    or a (status, payload, raw) tuple to force an error."""

    def __init__(self, poll_statuses=None, create=None, download=None):
        self.poll_statuses = list(poll_statuses) if poll_statuses else ["SUCCEEDED"]
        self.create = create
        self.download = download
        self.calls = []

    def _poll_output(self):
        status = self.poll_statuses[0]
        if len(self.poll_statuses) > 1:
            self.poll_statuses.pop(0)
        out = {"task_status": status}
        if status == "SUCCEEDED":
            out["video_url"] = VIDEO_URL
            out["usage"] = {"served_model": "wan3.0-video", "duration": 5,
                            "resolution": "720P", "output_video_duration": 5,
                            "input_video_duration": 0, "fps": 30, "ratio": "adaptive"}
        elif status in ("FAILED", "CANCELED", "UNKNOWN"):
            out["code"] = "InvalidParameter"
            out["message"] = "the prompt was rejected"
        return out

    def __call__(self, method, url, headers=None, body=None):
        self.calls.append((method, url, headers or {}, body))
        if "video-synthesis" in url:
            if isinstance(self.create, Exception):
                raise self.create
            if isinstance(self.create, tuple):
                return self.create
            return 200, {"output": {"task_id": "task-1", "task_status": "PENDING"},
                         "request_id": "req-1"}, b"{}"
        if "/tasks/" in url:
            return 200, {"output": self._poll_output(), "request_id": "req-2"}, b"{}"
        if url == VIDEO_URL:
            if isinstance(self.download, Exception):
                raise self.download
            if isinstance(self.download, tuple):
                return self.download
            return 200, None, VIDEO_BYTES
        raise AssertionError(f"unexpected Wan URL: {url}")


class FakeSleep:
    def __init__(self):
        self.calls = []

    def __call__(self, seconds):
        self.calls.append(seconds)


def _client(http=None, sleep=None):
    return wn.WanClient(FAKE_KEY, BASE, http=http, sleep=sleep or FakeSleep())


def _setup(tmpdir, kind="photo", status="active", refs=0):
    """A user with `refs` reference images + one first-frame photo on
    disk, all owned and active unless told otherwise."""
    u1 = str(uuid.uuid4())
    b1 = str(uuid.uuid4())
    assets = {}
    first_id = str(uuid.uuid4())
    face_path = os.path.join(tmpdir, "face.jpg")
    with open(face_path, "wb") as f:
        f.write(b"\xff\xd8\xff\xe0FAKE-JPEG-BYTES")
    assets[first_id] = _image_row(first_id, b1, u1, kind=kind, status=status,
                                  storage_path="img/face.jpg")
    ref_ids = []
    for i in range(refs):
        rid = str(uuid.uuid4())
        p = os.path.join(tmpdir, f"ref{i}.png")
        with open(p, "wb") as f:
            f.write(b"\x89PNG-FAKE-BYTES")
        assets[rid] = _image_row(rid, b1, u1, kind="reference_image",
                                 storage_path=f"img/ref{i}.png")
        ref_ids.append(rid)
    files = {"img/face.jpg": face_path}
    for i in range(refs):
        files[f"img/ref{i}.png"] = os.path.join(tmpdir, f"ref{i}.png")
    conn = FakeConn(assets=assets)
    storage = FakeStorage(files, tmpdir)
    payload = {"prompt": "a cat running on the grass",
               "duration": 5, "resolution": "720P", "ratio": "adaptive",
               "audio": True, "seed": -1, "watermark": False,
               "prompt_extend": True, "mode": "text",
               "first_frame_asset_id": None, "last_frame_asset_id": None,
               "reference_image_asset_ids": [],
               "project_id": str(uuid.uuid4()), "brand_id": b1}
    return u1, b1, first_id, ref_ids, conn, storage, payload


class TestValidateWanRequest(unittest.TestCase):
    def test_text_only_defaults(self):
        out = wn.validate_wan_request({"prompt": "  a cat  "})
        self.assertEqual(out["prompt"], "a cat")
        self.assertEqual(out["mode"], "text")
        self.assertEqual(out["duration"], 5)
        self.assertEqual(out["resolution"], "720P")  # NOT the API's 1080P default
        self.assertEqual(out["ratio"], "adaptive")
        self.assertTrue(out["audio"])
        self.assertEqual(out["seed"], -1)
        self.assertFalse(out["watermark"])
        self.assertTrue(out["prompt_extend"])
        self.assertIsNone(out["first_frame_asset_id"])
        self.assertEqual(out["reference_image_asset_ids"], [])

    def test_first_frame_mode_and_options_kept(self):
        fid = str(uuid.uuid4())
        out = wn.validate_wan_request({"prompt": "p", "duration": 10,
                                       "resolution": "1080P", "ratio": "9:16",
                                       "audio": False, "seed": 7,
                                       "first_frame_asset_id": fid})
        self.assertEqual(out["mode"], "first_frame")
        self.assertEqual(out["first_frame_asset_id"], fid)
        self.assertEqual(out["duration"], 10)
        self.assertEqual(out["resolution"], "1080P")
        self.assertFalse(out["audio"])
        self.assertEqual(out["seed"], 7)

    def test_reference_mode(self):
        r1, r2 = str(uuid.uuid4()), str(uuid.uuid4())
        out = wn.validate_wan_request({"prompt": "p",
                                       "reference_image_asset_ids": [r1, r2]})
        self.assertEqual(out["mode"], "reference")
        self.assertEqual(out["reference_image_asset_ids"], [r1, r2])

    def test_rejects_bad_prompt_duration_resolution_ratio(self):
        with self.assertRaisesRegex(ValueError, "prompt is required"):
            wn.validate_wan_request({"prompt": "   "})
        with self.assertRaisesRegex(ValueError, "prompt must be"):
            wn.validate_wan_request({"prompt": "x" * 20001})
        with self.assertRaisesRegex(ValueError, "duration must be"):
            wn.validate_wan_request({"prompt": "p", "duration": 1})
        with self.assertRaisesRegex(ValueError, "duration must be"):
            wn.validate_wan_request({"prompt": "p", "duration": 31})
        with self.assertRaisesRegex(ValueError, "duration must be"):
            wn.validate_wan_request({"prompt": "p", "duration": "5"})
        with self.assertRaisesRegex(ValueError, "duration must be"):
            wn.validate_wan_request({"prompt": "p", "duration": True})
        with self.assertRaisesRegex(ValueError, "resolution must be"):
            wn.validate_wan_request({"prompt": "p", "resolution": "4K"})
        with self.assertRaisesRegex(ValueError, "ratio must be"):
            wn.validate_wan_request({"prompt": "p", "ratio": "2:1"})
        with self.assertRaisesRegex(ValueError, "audio must be"):
            wn.validate_wan_request({"prompt": "p", "audio": "yes"})
        with self.assertRaisesRegex(ValueError, "seed must be"):
            wn.validate_wan_request({"prompt": "p", "seed": -2})

    def test_rejects_mutually_exclusive_and_bad_images(self):
        fid = str(uuid.uuid4())
        rid = str(uuid.uuid4())
        with self.assertRaisesRegex(ValueError, "mutually exclusive"):
            wn.validate_wan_request({"prompt": "p", "first_frame_asset_id": fid,
                                     "reference_image_asset_ids": [rid]})
        with self.assertRaisesRegex(ValueError, "requires first_frame"):
            wn.validate_wan_request({"prompt": "p", "last_frame_asset_id": fid})
        with self.assertRaisesRegex(ValueError, "at most 10"):
            wn.validate_wan_request({"prompt": "p", "reference_image_asset_ids":
                                     [str(uuid.uuid4()) for _ in range(11)]})
        with self.assertRaisesRegex(ValueError, "duplicates"):
            wn.validate_wan_request({"prompt": "p", "reference_image_asset_ids": [rid, rid]})
        with self.assertRaisesRegex(ValueError, "must contain uuids"):
            wn.validate_wan_request({"prompt": "p", "reference_image_asset_ids": ["nope"]})
        with self.assertRaisesRegex(ValueError, "must be a JSON object"):
            wn.validate_wan_request("nope")

    def test_blueprint_has_all_keys(self):
        import app.step6 as s6
        bp = wn.build_wan_blueprint()
        self.assertEqual(sorted(bp), sorted(s6.BLUEPRINT_KEYS))
        self.assertEqual(bp["recipe_name"], "wan_video")


class TestBuildCreateBody(unittest.TestCase):
    def test_text_body_has_model_prompt_and_explicit_resolution(self):
        cleaned = wn.validate_wan_request({"prompt": "a cat"})
        body = wn.build_create_body(cleaned, [])
        self.assertEqual(body["model"], "wan3.0-video")
        self.assertEqual(body["input"]["prompt"], "a cat")
        self.assertNotIn("media", body["input"])
        self.assertEqual(body["parameters"]["resolution"], "720P")
        self.assertEqual(body["parameters"]["duration"], 5)

    def test_media_passthrough(self):
        cleaned = wn.validate_wan_request({"prompt": "p"})
        media = [{"type": "first_frame", "url": "data:image/jpeg;base64,AAA"}]
        body = wn.build_create_body(cleaned, media)
        self.assertEqual(body["input"]["media"], media)


class TestWanClient(unittest.TestCase):
    def test_unconfigured_client_refuses_without_http(self):
        http = FakeWanHttp()
        with self.assertRaises(wn.WanError) as ctx:
            wn.WanClient("", BASE, http=http).create_task(
                wn.validate_wan_request({"prompt": "p"}), [])
        self.assertEqual(ctx.exception.kind, wn.KIND_NOT_CONFIGURED)
        self.assertEqual(http.calls, [])

    def test_create_posts_qwencloud_url_with_async_header_and_body(self):
        http = FakeWanHttp()
        client = _client(http=http)
        task_id = client.create_task(wn.validate_wan_request({"prompt": "a cat"}), [])
        self.assertEqual(task_id, "task-1")
        self.assertEqual(len(http.calls), 1)
        method, url, headers, body = http.calls[0]
        self.assertEqual(method, "POST")
        self.assertEqual(url, BASE + "/services/aigc/video-generation/video-synthesis")
        self.assertEqual(headers.get("Authorization"), f"Bearer {FAKE_KEY}")
        self.assertEqual(headers.get("X-DashScope-Async"), "enable")
        sent = json.loads(body.decode())
        self.assertEqual(sent["model"], "wan3.0-video")
        self.assertEqual(sent["input"]["prompt"], "a cat")
        self.assertEqual(sent["parameters"]["resolution"], "720P")

    def test_create_errors_map_to_kinds(self):
        with self.assertRaises(wn.WanError) as ctx:
            _client(http=FakeWanHttp(create=(401, {"code": "InvalidApiKey",
                                                   "message": "bad key"}, b"{}"))).create_task(
                wn.validate_wan_request({"prompt": "p"}), [])
        self.assertEqual(ctx.exception.kind, wn.KIND_NOT_CONFIGURED)
        with self.assertRaises(wn.WanError) as ctx:
            _client(http=FakeWanHttp(create=(500, {"code": "ServerError",
                                                   "message": "boom"}, b"{}"))).create_task(
                wn.validate_wan_request({"prompt": "p"}), [])
        self.assertEqual(ctx.exception.kind, wn.KIND_API_ERROR)
        with self.assertRaises(wn.WanError) as ctx:
            _client(http=FakeWanHttp(create=(400, {"code": "InvalidParameter",
                                                   "message": "bad duration"}, b"{}"))).create_task(
                wn.validate_wan_request({"prompt": "p"}), [])
        self.assertEqual(ctx.exception.kind, wn.KIND_INVALID_REQUEST)
        with self.assertRaises(wn.WanError) as ctx:
            _client(http=FakeWanHttp(create=(200, {"output": {}}, b"{}"))).create_task(
                wn.validate_wan_request({"prompt": "p"}), [])
        self.assertEqual(ctx.exception.kind, wn.KIND_INVALID_REQUEST)

    def test_key_never_appears_in_error_messages(self):
        # The Bearer key goes on the wire (correct) but must never leak
        # into a message the worker stores on the job or returns.
        try:
            _client(http=FakeWanHttp(create=(401, {"code": "InvalidApiKey",
                                                   "message": "bad key"}, b"{}"))).create_task(
                wn.validate_wan_request({"prompt": "p"}), [])
        except wn.WanError as e:
            self.assertNotIn(FAKE_KEY, str(e))
            self.assertNotIn("sk-ws-testkey", str(e))
        else:
            self.fail("expected WanError")

    def test_poll_walks_pending_running_succeeded_and_returns_usage(self):
        sleep = FakeSleep()
        http = FakeWanHttp(poll_statuses=["PENDING", "RUNNING", "SUCCEEDED"])
        client = _client(http=http, sleep=sleep)
        out = client.poll_task("task-1")
        self.assertEqual(out["video_url"], VIDEO_URL)
        self.assertEqual(out["usage"]["resolution"], "720P")
        self.assertEqual(out["usage"]["duration"], 5)
        self.assertEqual(sleep.calls, [15, 15])
        polls = [c for c in http.calls if "/tasks/task-1" in c[1]]
        self.assertEqual(len(polls), 3)
        self.assertTrue(all(c[0] == "GET" for c in polls))

    def test_poll_failed_raises_task_failed_with_api_message(self):
        for status in ("FAILED", "CANCELED", "UNKNOWN"):
            with self.assertRaises(wn.WanError) as ctx:
                _client(http=FakeWanHttp(poll_statuses=[status])).poll_task("task-1")
            self.assertEqual(ctx.exception.kind, wn.KIND_TASK_FAILED)
            self.assertIn("the prompt was rejected", str(ctx.exception))

    def test_poll_timeout_raises_without_hammering(self):
        # timeout_sec=0: one poll, then out of time — the task may
        # still be running server-side; the worker resumes it by id.
        http = FakeWanHttp(poll_statuses=["PENDING"])
        with self.assertRaises(wn.WanError) as ctx:
            _client(http=http).poll_task("task-1", timeout_sec=0)
        self.assertEqual(ctx.exception.kind, wn.KIND_TIMEOUT)
        self.assertEqual(len([c for c in http.calls if "/tasks/" in c[1]]), 1)

    def test_download_writes_bytes_and_rejects_non_200(self):
        http = FakeWanHttp()
        with tempfile.TemporaryDirectory() as tmp:
            dest = os.path.join(tmp, "out.mp4")
            _client(http=http).download_video(VIDEO_URL, dest)
            with open(dest, "rb") as f:
                self.assertEqual(f.read(), VIDEO_BYTES)
        with self.assertRaises(wn.WanError) as ctx:
            _client(http=FakeWanHttp(download=(404, None, b""))).download_video(VIDEO_URL, "/tmp/x.mp4")
        self.assertEqual(ctx.exception.kind, wn.KIND_DOWNLOAD_FAILED)


class TestExecuteWanVideo(unittest.TestCase):
    def _execute(self, tmpdir, payload, http, client=None, patch_probe=None):
        u1, b1, first_id, ref_ids, conn, storage, base = _setup(tmpdir)
        payload = {**base, **payload}
        client = client or _client(http=http)
        patcher = mock.patch("app.dub.probe_duration", return_value=patch_probe) \
            if patch_probe is not None else mock.patch("app.dub.probe_duration", return_value=None)
        with patcher:
            out = wn.execute_wan_video(conn, storage, u1, payload, job_id="job-1",
                                       client=client)
        return u1, b1, first_id, ref_ids, conn, storage, out

    def test_text_only_happy_path_stores_render_and_persists_task_id(self):
        http = FakeWanHttp(poll_statuses=["PENDING", "SUCCEEDED"])
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, first_id, ref_ids, conn, storage, out = self._execute(
                tmp, {}, http)
            self.assertEqual(out["model"], "wan3.0-video")
            self.assertEqual(out["task_id"], "task-1")
            self.assertEqual(out["duration_sec"], 5)  # usage fallback (probe patched None)
            self.assertEqual(out["usage"]["resolution"], "720P")
            self.assertEqual(len(storage.puts), 1)
            self.assertEqual(storage.puts[0][2], "finished_video")
            self.assertEqual(len(conn.renders), 1)
            self.assertEqual(len(conn.asset_inserts), 1)
            self.assertEqual(conn.asset_inserts[0][4], "qwencloud")
            self.assertEqual(conn.asset_inserts[0][5], "wan3.0-video")
            render = conn.renders[0]
            self.assertEqual(render[0], out["render_id"])  # renders INSERT got the render id
            self.assertEqual(json.loads(render[5])["model"], "wan3.0-video")
            # The task id was persisted into the job payload BEFORE polling
            # finished, so a retry resumes it instead of creating a new one.
            self.assertIn({"wan_task_id": "task-1", "model": "wan3.0-video"},
                          conn.job_results)
            create_calls = [c for c in http.calls if "video-synthesis" in c[1]]
            self.assertEqual(len(create_calls), 1)
            stored = storage.files[out["file_path"]]
            with open(stored, "rb") as f:
                self.assertEqual(f.read(), VIDEO_BYTES)

    def test_probe_duration_wins_over_usage(self):
        http = FakeWanHttp()
        with tempfile.TemporaryDirectory() as tmp:
            _, _, _, _, _, _, out = self._execute(tmp, {}, http, patch_probe=7.5)
        self.assertEqual(out["duration_sec"], 7.5)

    def test_first_frame_sends_data_uri_and_mode(self):
        http = FakeWanHttp()
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, first_id, ref_ids, conn, storage, base = _setup(tmp)
            payload = {**base, "first_frame_asset_id": first_id}
            with mock.patch("app.dub.probe_duration", return_value=None):
                out = wn.execute_wan_video(conn, storage, u1, payload, job_id="job-1",
                                           client=_client(http=http))
            create = [c for c in http.calls if "video-synthesis" in c[1]][0]
            sent = json.loads(create[3].decode())
            self.assertEqual(len(sent["input"]["media"]), 1)
            self.assertEqual(sent["input"]["media"][0]["type"], "first_frame")
            self.assertTrue(sent["input"]["media"][0]["url"].startswith("data:image/jpeg;base64,"))
            decoded = base64.b64decode(sent["input"]["media"][0]["url"].split(",", 1)[1])
            self.assertEqual(decoded, b"\xff\xd8\xff\xe0FAKE-JPEG-BYTES")
            self.assertEqual(out["model"], "wan3.0-video")

    def test_reference_images_full_flow(self):
        http = FakeWanHttp()
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, first_id, ref_ids, conn, storage, base = _setup(tmp, refs=2)
            payload = {**base, "reference_image_asset_ids": ref_ids}
            with mock.patch("app.dub.probe_duration", return_value=None):
                out = wn.execute_wan_video(conn, storage, u1, payload, job_id="job-1",
                                           client=_client(http=http))
        create = [c for c in http.calls if "video-synthesis" in c[1]][0]
        sent = json.loads(create[3].decode())
        self.assertEqual([m["type"] for m in sent["input"]["media"]],
                         ["reference_image", "reference_image"])
        self.assertTrue(all(m["url"].startswith("data:image/png;base64,")
                            for m in sent["input"]["media"]))

    def test_retry_resumes_stored_task_id_without_creating(self):
        http = FakeWanHttp(poll_statuses=["SUCCEEDED"])
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, first_id, ref_ids, conn, storage, base = _setup(tmp)
            payload = {**base, "wan_task_id": "task-9"}
            with mock.patch("app.dub.probe_duration", return_value=None):
                out = wn.execute_wan_video(conn, storage, u1, payload, job_id="job-1",
                                           client=_client(http=http))
        self.assertEqual(out["task_id"], "task-9")
        self.assertEqual([c for c in http.calls if "video-synthesis" in c[1]], [])
        self.assertEqual(len([c for c in http.calls if "/tasks/task-9" in c[1]]), 1)

    def test_foreign_asset_rejected_before_any_http(self):
        http = FakeWanHttp()
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, first_id, ref_ids, conn, storage, base = _setup(tmp)
            payload = {**base, "first_frame_asset_id": str(uuid.uuid4())}
            with mock.patch("app.dub.probe_duration", return_value=None):
                with self.assertRaises(wn.WanError) as ctx:
                    wn.execute_wan_video(conn, storage, u1, payload, job_id="job-1",
                                         client=_client(http=http))
            self.assertEqual(ctx.exception.kind, wn.KIND_INVALID_REQUEST)
        self.assertEqual(http.calls, [])

    def test_wrong_kind_and_quarantined_assets_rejected(self):
        http = FakeWanHttp()
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, first_id, ref_ids, conn, storage, base = _setup(tmp, kind="video_clip")
            payload = {**base, "first_frame_asset_id": first_id}
            with mock.patch("app.dub.probe_duration", return_value=None):
                with self.assertRaisesRegex(wn.WanError, "photo or reference_image"):
                    wn.execute_wan_video(conn, storage, u1, payload, job_id="job-1",
                                         client=_client(http=http))
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, first_id, ref_ids, conn, storage, base = _setup(tmp, status="quarantined")
            payload = {**base, "first_frame_asset_id": first_id}
            with mock.patch("app.dub.probe_duration", return_value=None):
                with self.assertRaisesRegex(wn.WanError, "not active"):
                    wn.execute_wan_video(conn, storage, u1, payload, job_id="job-1",
                                         client=_client(http=http))
        self.assertEqual(http.calls, [])

    def test_not_configured_fails_before_any_http(self):
        http = FakeWanHttp()
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, first_id, ref_ids, conn, storage, base = _setup(tmp)
            client = wn.WanClient("", BASE, http=http)
            with mock.patch("app.dub.probe_duration", return_value=None):
                with self.assertRaises(wn.WanError) as ctx:
                    wn.execute_wan_video(conn, storage, u1, base, job_id="job-1",
                                         client=client)
            self.assertEqual(ctx.exception.kind, wn.KIND_NOT_CONFIGURED)
        self.assertEqual(http.calls, [])

    def test_missing_project_or_brand_rejected(self):
        http = FakeWanHttp()
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, first_id, ref_ids, conn, storage, base = _setup(tmp)
            for key in ("project_id", "brand_id"):
                payload = {**base, key: ""}
                with mock.patch("app.dub.probe_duration", return_value=None):
                    with self.assertRaisesRegex(wn.WanError, f"missing {key}"):
                        wn.execute_wan_video(conn, storage, u1, payload, job_id="job-1",
                                             client=_client(http=http))
        self.assertEqual(http.calls, [])

    def test_task_failed_leaves_no_render_row(self):
        http = FakeWanHttp(poll_statuses=["FAILED"])
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, first_id, ref_ids, conn, storage, base = _setup(tmp)
            with mock.patch("app.dub.probe_duration", return_value=None):
                with self.assertRaises(wn.WanError) as ctx:
                    wn.execute_wan_video(conn, storage, u1, base, job_id="job-1",
                                         client=_client(http=http))
            self.assertEqual(ctx.exception.kind, wn.KIND_TASK_FAILED)
            self.assertEqual(conn.renders, [])
            self.assertEqual(storage.puts, [])

    def test_download_failure_is_transient_and_task_id_was_persisted(self):
        http = FakeWanHttp(download=(500, None, b""))
        with tempfile.TemporaryDirectory() as tmp:
            u1, b1, first_id, ref_ids, conn, storage, base = _setup(tmp)
            with mock.patch("app.dub.probe_duration", return_value=None):
                with self.assertRaises(wn.WanError) as ctx:
                    wn.execute_wan_video(conn, storage, u1, base, job_id="job-1",
                                         client=_client(http=http))
            self.assertEqual(ctx.exception.kind, wn.KIND_DOWNLOAD_FAILED)
            # The task id was still persisted, so the retry resumes it.
            self.assertIn({"wan_task_id": "task-1", "model": "wan3.0-video"},
                          conn.job_results)


class TestServerRouteWiring(unittest.TestCase):
    """Static check: server.py routes POST /wan/generate as a Step 6
    user-token route, and the worker handles the wan_video job kind
    with terminal kinds failing fast."""

    def _server(self):
        return (ROOT / "app" / "server.py").read_text()

    def _worker(self):
        return (ROOT / "app" / "worker.py").read_text()

    def test_generate_is_a_step6_user_token_route(self):
        src = self._server()
        self.assertIn('"/wan/generate"', src)
        self.assertIn('if path == "/wan/generate":', src)
        self.assertIn("validate_wan_request(body)", src)
        self.assertIn('queue.enqueue(conn, user_id, "wan_video"', src)
        self.assertIn('"Wan video is not configured on this server', src)
        self.assertIn('"model": wn.WAN_MODEL', src)
        # Ownership is checked before enqueue, and a missing image
        # asset is a 400 — never a 404, which the frontend reads as
        # "not deployed".
        self.assertIn('"image asset not found or not owned', src)

    def test_worker_handles_wan_video_and_fails_terminal_kinds(self):
        src = self._worker()
        self.assertIn('elif kind == "wan_video":', src)
        self.assertIn("execute_wan_video(conn, get_storage(CONFIG), user_id, payload, job_id=jid)", src)
        self.assertIn('"render_id": out["render_id"]', src)
        self.assertIn('"task_id": out["task_id"]', src)
        self.assertIn("wn.KIND_NOT_CONFIGURED, wn.KIND_INVALID_REQUEST,\n                              wn.KIND_TASK_FAILED", src)
        self.assertIn("_fail_now(conn, jid, e.message)", src)


if __name__ == "__main__":
    unittest.main()
