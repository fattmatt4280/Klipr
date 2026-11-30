# DEPLOY RUNBOOK — Swap/clip without brand_id (2026-11-28)

## What this is
Removes the brand/owner requirement from POST /swap and POST /clip on the
Contabo server. After this deploy, a swap works EVEN IF the app hasn't been
published yet — the server no longer needs brand_id at all. The matching
app change (feature/swap-no-brand-required) only removes dead brand UI
from the UGC lane; it is cosmetic once this bundle is live.

How it works: /swap and /clip resolve the filing brand server-side
(_resolve_swap_brand in app/server.py). A sent brand_id is used when it
names a brand this user owns; anything else — missing, empty, unknown, or
another user's — falls back to a per-user "Default" brand row created once
on first use. A library source asset files under its own brand. user_id
from the token remains the only ownership boundary; nothing cross-user
becomes possible. /media/fetch and /effects/render are UNCHANGED — they
still upsert + check brands exactly as before. No migration, no DB steps:
plain SELECT-first + INSERT, same as the earlier upsert fix.

## Contents
- app/server.py — _resolve_swap_brand helper + brand-less /swap + /clip
- tests/test_swap_no_brand.py — 10 new mocked tests for the resolver
- tests/test_brand_upsert.py — wiring counts updated (2 handlers, not 4)
- DEPLOY-RUNBOOK.md — this file

## Deploy (Termius; SFTP this bundle to /root first, then paste one line at a time)

cp /root/klipr/app/server.py /root/server.py.swap-no-brand-v1.bak
ls -la /root/*.bak
cd /root/klipr
tar --no-same-owner -xzf /root/klipr-swap-no-brand-deploy.tar.gz
ls app/server.py tests/test_swap_no_brand.py tests/test_brand_upsert.py DEPLOY-RUNBOOK.md
grep -n "_resolve_swap_brand" app/server.py
grep -n "brand not found or not owned by this user" app/server.py
/root/klipr/.venv/bin/python -m py_compile app/server.py
echo COMPILE-OK
/root/klipr/.venv/bin/python -m unittest tests.test_swap_no_brand tests.test_brand_upsert -v
systemctl restart klipr-api klipr-worker
systemctl status klipr-api klipr-worker --no-pager | head -30
curl -s https://klipr.dreamwebworkz.com/health
curl -s -X POST https://klipr.dreamwebworkz.com/swap -H "Content-Type: application/json" -d '{}'
curl -s -X POST https://klipr.dreamwebworkz.com/clip -H "Content-Type: application/json" -d '{}'
curl -s -X POST https://klipr.dreamwebworkz.com/effects/render -H "Content-Type: application/json" -d '{}'
curl -s -X POST https://klipr.dreamwebworkz.com/media/fetch -H "Content-Type: application/json" -d '{}'

## Expected results
- grep _resolve_swap_brand: the def line + 2 call lines (+ comment mentions).
- grep "brand not found or not owned by this user": exactly 2 lines — the
  /media/fetch and /effects/render handlers only. Zero in /swap or /clip.
- py_compile prints COMPILE-OK.
- Unit tests: 17 tests, OK (10 new + 7 upsert).
- Both services active (running).
- health returns status ok.
- All four POSTs return 401 (no token sent on purpose — proves the routes
  are live and auth-gated). A 404 means the code didn't land; a 500 means
  check `journalctl -u klipr-api -n 50 --no-pager` before retrying.

## Live check after deploy (proves the fix without the app publish)
The old failure was "brand not found or not owned by this user" on Swap.
That error can no longer come from /swap or /clip — retry the UGC Swap
from the published app as-is and it should start the job. If it still
400s, send the exact error text back; it would be a different check
(e.g. the source asset check), not the brand wall.

## Rollback (restores the upsert version — brand required again)

cp /root/server.py.swap-no-brand-v1.bak /root/klipr/app/server.py
rm /root/klipr/tests/test_swap_no_brand.py
systemctl restart klipr-api klipr-worker
curl -s https://klipr.dreamwebworkz.com/health
