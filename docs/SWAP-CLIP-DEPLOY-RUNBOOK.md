# Deploy runbook — Klipr swap + clip worker (effects v1 + swap + clip, one deploy)

Bundle: `klipr-swap-clip-deploy.tar.gz` — copy it to the VPS with Termius SFTP first.
Target dir on the VPS: `/root/klipr` (API + worker both run from there).
Services: `klipr-api` and `klipr-worker` (systemd, restart BOTH after any `.env` change).

Paste ONE line at a time in Termius and check the output before the next line.
Do NOT number the commands. Two failed SSH taps = 30-minute fail2ban ban, so go slow.

## 1. Back up what is live now

cp /root/klipr/app/server.py /root/server.py.swap-clip-v1.bak
cp /root/klipr/app/worker.py /root/worker.py.swap-clip-v1.bak
cp /root/klipr/app/config.py /root/config.py.swap-clip-v1.bak
cp /root/klipr/.env /root/env.swap-clip-v1.bak
ls -la /root/*.bak

## 2. Extract the bundle (the Nov 27 effects deploy FAILED here — tar errored and nothing extracted, so verify before restarting anything)

cd /root/klipr
tar --no-same-owner -xzf /root/klipr-swap-clip-deploy.tar.gz
ls app/swap.py app/clipcut.py
grep -c "def " app/swap.py app/clipcut.py
grep -n "/swap" app/server.py | head
grep -n "swap_signing_secret" app/config.py

If any of those greps come back empty, STOP — the extract did not land. Do not restart.

## 3. Compile-check on the VPS before restarting

/root/klipr/.venv/bin/python -m py_compile app/server.py app/worker.py app/swap.py app/clipcut.py app/config.py app/effects.py app/adapters.py
echo COMPILE-OK

If py_compile fails, STOP and restore the .bak files from step 1.

## 4. Env vars — add the three swap vars to /root/klipr/.env (edit the file, do not paste secrets into chat)

First check what is already there (counts only, values never printed):

grep -c "^OPENROUTER_API_KEY=" /root/klipr/.env
grep -c "^KLIPR_PUBLIC_BASE_URL=" /root/klipr/.env
grep -c "^KLIPR_SWAP_SIGNING_SECRET=" /root/klipr/.env

OPENROUTER_API_KEY must already be 1 (it is the key from the Nov 27 OpenRouter switch).
If it is 0, STOP — add it from the Lovable secret first, do not proceed without it.

If KLIPR_PUBLIC_BASE_URL is 0, append this line to /root/klipr/.env:

KLIPR_PUBLIC_BASE_URL=https://klipr.dreamwebworkz.com

If KLIPR_SWAP_SIGNING_SECRET is 0, generate one and append it — generate the value on the VPS, never in chat:

openssl rand -hex 32

Take that output and append this line to /root/klipr/.env (replace the value with what openssl printed):

KLIPR_SWAP_SIGNING_SECRET=<paste the openssl output here>

Then confirm all three are present (counts only):

grep -c "^OPENROUTER_API_KEY=" /root/klipr/.env
grep -c "^KLIPR_PUBLIC_BASE_URL=" /root/klipr/.env
grep -c "^KLIPR_SWAP_SIGNING_SECRET=" /root/klipr/.env

All three must print 1.

## 5. Restart BOTH services

systemctl restart klipr-api klipr-worker
systemctl status klipr-api klipr-worker --no-pager | head -30

Both must show active (running). If either failed, check the log before anything else:

journalctl -u klipr-api -n 50 --no-pager
journalctl -u klipr-worker -n 50 --no-pager

## 6. Verify the deploy (no token = 401 proves the route is live AND auth-gated)

curl -s https://klipr.dreamwebworkz.com/health
curl -s -X POST https://klipr.dreamwebworkz.com/swap -H "Content-Type: application/json" -d '{}'
curl -s -X POST https://klipr.dreamwebworkz.com/clip -H "Content-Type: application/json" -d '{}'
curl -s -X POST https://klipr.dreamwebworkz.com/effects/render -H "Content-Type: application/json" -d '{}'

Health must return status ok. All three POSTs must return 401 unauthorized (no token sent on purpose).
A 404 on /swap or /clip means the new code did not land — do not run a live test, go back to step 2.
A 500 means the server is up but the handler broke — check journalctl (step 5) before retrying.

## 7. Phase 0 live tests (after deploy verifies — costs real money, Matt's call)

Run these only when Matt says go. Clip first ($0, no AI call), then one swap (~$0.45 for 15s).
Needs a real user token (22 chars, from Termius output, never from a screenshot) and a brand id + an active video_clip asset id from GET /assets.

Clip test — cut two shorts from a long-form asset (expect 201, then poll GET /jobs until done, then check GET /assets for the two new shorts):

curl -s -X POST https://klipr.dreamwebworkz.com/clip -H "Authorization: Bearer <USER_TOKEN>" -H "Content-Type: application/json" -d '{"brand_id":"<BRAND_ID>","asset_id":"<ASSET_ID>","moments":[{"start":10,"end":40},{"start":100,"end":130}]}'

Swap test — Gracie clip + a character, UGC lane (expect 201, then poll GET /jobs; FLUX takes minutes per chunk):

curl -s -X POST https://klipr.dreamwebworkz.com/swap -H "Authorization: Bearer <USER_TOKEN>" -H "Content-Type: application/json" -d '{"brand_id":"<BRAND_ID>","kind":"character","lane":"ugc","asset_id":"<ASSET_ID>","character":"Fatt Matt, tattoo artist, black cap"}'

Poll the job (replace JOB_ID):

curl -s https://klipr.dreamwebworkz.com/jobs -H "Authorization: Bearer <USER_TOKEN>" | python3 -c "import json,sys; [print(j['id'], j['kind'], j['status'], j.get('error')) for j in json.load(sys.stdin)['jobs'] if j['id']=='<JOB_ID>']"

When the swap job is done, download the render and watch it before calling it good:

curl -s https://klipr.dreamwebworkz.com/renders/<RENDER_ID>/file -H "Authorization: Bearer <USER_TOKEN>" -o /tmp/swap-test.mp4

## Rollback (if the deploy breaks the API)

cp /root/server.py.swap-clip-v1.bak /root/klipr/app/server.py
cp /root/worker.py.swap-clip-v1.bak /root/klipr/app/worker.py
cp /root/config.py.swap-clip-v1.bak /root/klipr/app/config.py
cp /root/env.swap-clip-v1.bak /root/klipr/.env
systemctl restart klipr-api klipr-worker
curl -s https://klipr.dreamwebworkz.com/health
