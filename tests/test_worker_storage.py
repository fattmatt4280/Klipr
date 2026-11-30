"""Regression test: worker run_once() must be able to reach get_storage
for EVERY job kind (2026-11-29).

Matt's first live UGC swap got past the brand check and died in the worker
with: "cannot access local variable 'get_storage' where it is not
associated with a value" (UnboundLocalError).

Root cause: run_once() imported get_storage only inside the render,
ffmpeg_effect and media_fetch branches. In Python, a name assigned
anywhere in a function body (an import counts as an assignment) is a
local for the WHOLE function — so the swap and clip_cut branches, which
call get_storage(CONFIG) without importing it first, read an unbound
local and crashed. Media fetch / render / effects never tripped it
because their branches import before they call.

Fix: import get_storage once at module level in app/worker.py and drop
the per-branch imports. These tests drive run_once() with a fake queued
swap job and a fake queued clip_cut job (fake conn, fake queue, fake
handlers, real get_storage) and prove the job completes and the handler
receives a real Storage object. On the old code both return False
(the UnboundLocalError is caught by run_once's except and the job is
marked failed) — so they fail before the fix and pass after it.

Stdlib unittest only, no DB, no network, no spend.
Run: python3 -m unittest discover -s tests -v
"""
import sys
import unittest
import uuid
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app.queue as queue
import app.worker as worker
from app.storage import Storage

USER_ID = str(uuid.uuid4())
BRAND_ID = str(uuid.uuid4())
PROJECT_ID = str(uuid.uuid4())
JOB_ID = str(uuid.uuid4())


def _row(kind):
    # (jid, kind, payload, attempts, max_attempts, credit_cost,
    #  user_id, brand_id, project_id) — the shape queue.claim_next returns.
    return (JOB_ID, kind, {"lane": "ugc"}, 0, 3, 0, USER_ID, BRAND_ID, PROJECT_ID)


class TestWorkerStorage(unittest.TestCase):
    def _run(self, kind, handler_path, result):
        calls = {}
        handler = mock.Mock(return_value=result)
        with mock.patch.object(worker, "get_conn", return_value=object()), \
             mock.patch.object(queue, "claim_next", return_value=_row(kind)), \
             mock.patch.object(queue, "set_result") as set_result, \
             mock.patch.object(queue, "finish") as finish, \
             mock.patch.object(worker, "log_event"), \
             mock.patch(handler_path, handler):
            self.assertTrue(worker.run_once())
        # The handler got a real Storage, built by the real get_storage.
        storage = handler.call_args.args[1]
        self.assertIsInstance(storage, Storage)
        calls["storage"] = storage
        set_result.assert_called_once()
        finish.assert_called_once()
        self.assertTrue(finish.call_args.args[2])  # success=True
        return calls

    def test_swap_job_reaches_storage(self):
        self._run("swap", "app.swap.execute_swap", {
            "render_id": str(uuid.uuid4()), "project_id": PROJECT_ID,
            "kind": "swap", "lane": "ugc", "file_path": "x.mp4",
            "asset_id": str(uuid.uuid4()), "duration_sec": 11,
            "chunks": 1, "source_asset_id": str(uuid.uuid4()),
        })

    def test_clip_cut_job_reaches_storage(self):
        self._run("clip_cut", "app.clipcut.execute_clip_cut", {
            "project_id": PROJECT_ID,
            "source_asset_id": str(uuid.uuid4()),
            "source_url": "https://example.invalid/clip.mp4",
            "source_duration_sec": 60, "count": 2, "shorts": [],
        })


if __name__ == "__main__":
    unittest.main()
