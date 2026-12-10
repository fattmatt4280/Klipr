# DEPLOY RUNBOOK — TikTok /tiktok/status degrade fix — 2026-12-09

## What this is

The live Post screen showed a bare `tuple index out of range`
instead of a clean not-configured state when it checked the TikTok
connection. This makes the read-only status report degrade instead
of 500ing, and stops leaking raw Python exception text to the app.

- `app/tiktok_draft.py` — `connection_status` now catches DB
  hiccups reading the stored connection or the drafts count and
  reports not-connected / 0 used (traceback goes to the server log,
  where the real cause can be found). A naive DB expiry timestamp
  is read as UTC instead of crashing the compare. The send path
  keeps its own strict reads — only this report degrades.
- `app/server.py` — the /tiktok/status handler no longer returns
  `str(e)` to the app; on an unexpected failure it logs the
  traceback and returns a plain "TikTok status check failed".

No migration, no new env vars, no behaviour change to the draft
send path. Tests: `python3 -m unittest tests.test_tiktok_draft`
(29 tests, no DB, no network, no spend) plus a simulated exploding-DB
repro that returns configured=false / connected=false / 0 used.

## Deploy (Termius; SFTP this bundle to /root first, then paste one line at a time)

Bundle: `klipr-tiktok-status-fix-deploy.tar.gz` (app/tiktok_draft.py,
app/server.py, from branch `feature/server-tiktok-status-fix`,
commit `1a90454`).

Back up, extract, verify, restart:

cp /root/klipr/app/tiktok_draft.py /root/tiktok_draft.py.status-fix.bak
cp /root/klipr/app/server.py /root/server.py.status-fix.bak
cd /root/klipr
tar --no-same-owner -xzf /root/klipr-tiktok-status-fix-deploy.tar.gz
/root/klipr/.venv/bin/python -m py_compile app/server.py app/tiktok_draft.py
echo COMPILE-OK
/root/klipr/.venv/bin/python -m unittest tests.test_tiktok_draft
systemctl restart klipr-api klipr-worker
systemctl status klipr-api klipr-worker --no-pager | head -20
curl -s https://klipr.dreamwebworkz.com/health
curl -s https://klipr.dreamwebworkz.com/tiktok/status

## Expected results

- py_compile prints COMPILE-OK.
- The unittest run passes (29 tests OK).
- Both services active; health returns OK.
- Unauthenticated GET /tiktok/status returns 401 (routes live).
- Real check (in the app, no token needed from Termius): open a
  finished video's Post screen. The `tuple index out of range`
  error is gone — the TikTok section shows the clean not-configured
  / not-connected checklist instead.

## What this does NOT do

It does not configure TikTok (no keys yet) and does not connect an
account. After this deploy the status correctly reports
configured=false until the client key/secret go in the VPS env, and
connected=false until the TikTok account is connected once through
Login Kit. Those are the next two steps, in that order — and the
OAuth redirect URI only works once the developer-portal form is
saved, which is waiting on the demo video.
