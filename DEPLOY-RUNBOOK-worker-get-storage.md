# DEPLOY RUNBOOK — Worker get_storage fix for swap + clip_cut (2026-11-29)

## What this is
Fixes the first live UGC swap failing in the worker with:
"cannot access local variable 'get_storage' where it is not associated
with a value" (UnboundLocalError).

Root cause: run_once() in app/worker.py imported get_storage only
inside the render, ffmpeg_effect and media_fetch branches. In Python a
name assigned anywhere in a function body (an import counts) is a local
for the WHOLE function — so the swap and clip_cut branches, which call
get_storage(CONFIG) without importing it first, read an unbound local
and crashed. Media fetch / render / effects never tripped it because
their branches import before they call. This is why the swap got past
the brand check (server side, already fixed) and died in the worker.

Fix: import get_storage once at module level in app/worker.py; the three
per-branch imports are removed. No other behavior changes. No migration,
no DB steps. The failed job is marked failed — retry the swap from the
app after this deploy; it will not auto-retry.

## Contents
- app/worker.py — module-level get_storage import
- tests/test_worker_storage.py — 2 new mocked tests (swap + clip_cut jobs
  through run_once with the real get_storage; both fail on the old code
  with the exact error Matt saw, pass after the fix)
- DEPLOY-RUNBOOK.md — this file

## Deploy (Termius; SFTP this bundle to /root first, then paste one line at a time)

cp /root/klipr/app/worker.py /root/worker.py.get-storage-v1.bak
cd /root/klipr
tar --no-same-owner -xzf /root/klipr-worker-get-storage-deploy.tar.gz
ls app/worker.py tests/test_worker_storage.py DEPLOY-RUNBOOK.md
grep -n "from app.storage import get_storage" app/worker.py
/root/klipr/.venv/bin/python -m py_compile app/worker.py
echo COMPILE-OK
/root/klipr/.venv/bin/python -m unittest tests.test_worker_storage tests.test_swap_no_brand tests.test_brand_upsert -v
systemctl restart klipr-api klipr-worker
systemctl status klipr-api klipr-worker --no-pager | head -30
curl -s https://klipr.dreamwebworkz.com/health

## Expected results
- grep "from app.storage import get_storage": exactly 1 line — the
  module-level import near the top of the file. Zero per-branch imports.
- py_compile prints COMPILE-OK.
- Unit tests: 19 tests, OK (2 new + 10 no-brand + 7 upsert).
- Both services active (running).
- health returns status ok.

## Live check after deploy
Retry the UGC Swap from the app (same comforter product + video links,
character Me). It should move past 0% and start the job. If it fails
again, send the exact error text back — it would be a new failure
deeper in the swap (download, FLUX call, chunking), not this one.

## Rollback (restores the pre-fix worker — swaps fail again, same error)

cp /root/worker.py.get-storage-v1.bak /root/klipr/app/worker.py
systemctl restart klipr-api klipr-worker
curl -s https://klipr.dreamwebworkz.com/health
