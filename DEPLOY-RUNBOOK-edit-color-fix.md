# DEPLOY RUNBOOK — /edit color fix (text/captions failed live)

## What this is

Bug fix for the composed edit job (POST /edit), found by Lovable's
live test on Dec 9: every edit with a text overlay or captions
failed with "color must be a #RRGGBB hex string" — even when the
request sent "#FFFFFF" exactly.

Root cause: `_clean_color` in app/edit_job.py validated the color
against a #RRGGBB regex, then returned it converted to ffmpeg's
`0xFFFFFF` form. The handler stored that converted form in the job
payload, and the worker re-validates the stored spec with the same
function — which rejects `0x...` because the regex requires `#`.
The server rejected its own converted value. Trim and zoom worked
live because no other field is converted during validation.

Fix: the stored job spec keeps the canonical `#RRGGBB` form
(`_clean_color` now returns `"#" + hex.upper()`). ffmpeg's `0x`
form is produced only at filter-build time, inside
`_drawtext_filter` via the new `_ffmpeg_color()` helper. The
request API is unchanged — clients still send #RRGGBB, same error
message for anything else. No other normalize-then-revalidate
pattern exists in the edit code (uuids, numbers, positions, text,
zoom factors and music volume all round-trip unchanged).

## Contents

- app/edit_job.py — the fix only (`_clean_color`, `_ffmpeg_color`,
  `_drawtext_filter`); no endpoint, limit or schema change
- tests/test_edit_job.py — 4 new regression tests (40 edit-job
  tests total):
  - text color round-trip: validate "#ffffff" -> stored "#FFFFFF"
    -> re-validate the stored spec cleanly
  - captions color round-trip: same for the captions op
  - real-ffmpeg trim + text through the exact live path
    (validate -> stored spec -> worker re-validate -> render)
  - real-ffmpeg trim + captions through the same live path
  The new tests were verified to FAIL on the old code (the exact
  live error) and pass with the fix.
- DEPLOY-RUNBOOK-edit-color-fix.md — this file

## Deploy (Termius; get this bundle onto the VPS at /root first —
curl is the reliable route, SFTP silently failed once before —
then paste one line at a time)

```
curl -L -o /root/klipr-edit-color-fix-deploy.tar.gz '<BUNDLE-URL>'
ls -la /root/klipr-edit-color-fix-deploy.tar.gz
cp /root/klipr/app/edit_job.py /root/edit_job.py.color-fix-v1.bak
ls -la /root/*.bak
cd /root/klipr
tar --no-same-owner -xzf /root/klipr-edit-color-fix-deploy.tar.gz
ls app/edit_job.py tests/test_edit_job.py DEPLOY-RUNBOOK-edit-color-fix.md
grep -n "def _ffmpeg_color" app/edit_job.py
grep -n "return \"#\" + color" app/edit_job.py
/root/klipr/.venv/bin/python -m py_compile app/edit_job.py
echo COMPILE-OK
/root/klipr/.venv/bin/python -m unittest tests.test_edit_job tests.test_edit_info -v
systemctl restart klipr-api klipr-worker
systemctl status klipr-api klipr-worker --no-pager | head -30
curl -s https://klipr.dreamwebworkz.com/health
curl -s -X POST https://klipr.dreamwebworkz.com/edit -H "Content-Type: application/json" -d '{}'
```

Expected: py_compile prints COMPILE-OK; 64 tests OK (40 edit-job +
24 edit-info); both services active; health returns status ok; the
unauthenticated POST /edit returns 401 (proves the route is live and
auth-gated — a 404 means the code didn't land).

## Live check (after deploy)

Run this with a real user token and a real render id (the 6s clip
Lovable already probed works). Before the fix this job failed with
the color error; after the fix it must complete and return a
render_id.

```
curl -s -X POST https://klipr.dreamwebworkz.com/edit \
  -H "Authorization: Bearer <user token>" \
  -H "Content-Type: application/json" \
  -d '{"video_render_id": "<render id>", "ops": [{"op": "trim", "start": 0, "end": 3}, {"op": "text", "text": "TEST", "color": "#FFFFFF", "x": "center", "y": "top"}]}'
```

Then poll `GET /jobs/<job_id>` with the same token until status is
done and a render_id appears, and download it via
`GET /renders/<render_id>/file` — the video should be ~3s with
"TEST" burned in. Re-test captions the same way with an op like
`{"op": "captions", "segments": [{"start": 0, "end": 1.5, "text": "hello"}], "color": "#FFFFFF"}`.

## Rollback

Restore the one .bak file and restart — back to the edit-job build
(text/captions broken live, everything else unchanged):

```
cp /root/edit_job.py.color-fix-v1.bak /root/klipr/app/edit_job.py
systemctl restart klipr-api klipr-worker
curl -s https://klipr.dreamwebworkz.com/health
```
