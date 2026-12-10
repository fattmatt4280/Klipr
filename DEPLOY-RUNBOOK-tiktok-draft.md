# DEPLOY RUNBOOK — TikTok Upload/draft (Shop Flow v1) — 2026-11-30

## What this is

Makes the Shop review screen's "Send to TikTok as draft" button work
end to end, and makes the optional flip toggle actually flip the video.

- POST /tiktok/draft: validates the request, checks the render belongs
  to the caller, enforces TikTok's 5-pending-drafts-per-24h limit, and
  enqueues a `tiktok_draft` job (201 `{job_id, status: "queued"}`).
- The worker refreshes the creator's TikTok token, optionally hflips a
  TEMP copy (the stored render is never overwritten), uploads it to
  TikTok as an inbox draft (video.upload scope, NOT Direct Post — no
  audit needed), and logs the external_posts row itself
  (posted_by='api', platform_post_id = TikTok publish_id, acqr_tag,
  ads_only=false, flip stored). Poll GET /jobs: the worker merges
  publish_id + external_post_id into the job payload on success.
- GET /tiktok/status: {deployed, configured, connected, handle,
  drafts_used_today, drafts_remaining} — the app degrades to its setup
  checklist while any of these is false.
- POST /tiktok/oauth/authorize: Login Kit authorize URL (video.upload
  scope), state HMAC-signed; GET /tiktok/oauth/callback exchanges the
  code and stores tokens server-side. Tokens live in the new
  `tiktok_connections` table, VPS only — RLS owner_or_admin, and the
  Supabase/Lovable client can never satisfy it (it never sets
  app.current_user_id).
- PATCH /external_posts/<id>: attach the live TikTok link after Matt
  publishes the draft in-app (owner-checked; only platform_post_id
  changes). This also frees a slot against the 5-pending limit.
- Terminal TikTok errors (not-configured / not-connected /
  limit-reached / token-expired) fail the job outright instead of
  burning its 3 retries; transient upload errors retry normally.

## Contents

- app/tiktok_draft.py — NEW: validation, hflip, TikTok API client
  (init/PUT/token refresh/user info), token store, status, worker
  execute_tiktok_draft
- app/server.py — /tiktok/status, /tiktok/oauth/authorize,
  /tiktok/oauth/callback, /tiktok/draft, PATCH /external_posts/<id>
- app/worker.py — tiktok_draft job kind + _fail_now for terminal errors
- app/step6.py — record_external_post stores flip + ads_only
- app/config.py — TIKTOK_CLIENT_KEY / TIKTOK_CLIENT_SECRET /
  TIKTOK_REDIRECT_URI (env only, never in code)
- db/schema.sql — tiktok_connections table + external_posts
  ads_only/flip columns + RLS
- db/migrations/20261130_tiktok_draft.sql — the migration to apply to
  the LIVE database FIRST (see step 1)
- tests/test_tiktok_draft.py — NEW, 26 tests (no DB, no network, no spend)
- tests/test_external_post_acqr.py — INSERT now lists ads_only, flip
- tests/test_step0.py — schema table count 29 -> 30 (tiktok_connections)
- .env.example — the three new TikTok vars (no values)

## BEFORE the deploy — Matt's TikTok developer app (do this first)

The code works the moment the keys are on the VPS, but it cannot
create them. In the TikTok for Developers portal:

- Create an app (name it Dajavue, or whatever reads as the app).
- Add the Login Kit product AND the Content Posting API product.
- Request the `video.upload` scope (Upload/draft — NOT video.publish;
  Direct Post needs a separate audit and is deliberately not wired).
  `user.info.basic` comes with Login Kit. If TikTok returns
  scope_not_authorized on the first draft, the scope was not approved
  yet — that is a portal approval wait, not a code bug.
- Register the redirect URI exactly:
  https://klipr.dreamwebworkz.com/tiktok/oauth/callback
  (it must match TIKTOK_REDIRECT_URI / KLIPR_PUBLIC_BASE_URL on the
  VPS character for character).
- Copy the app's client key + client secret into the VPS env (step 2).
  Never paste them in chat; Termius only.

## Deploy (Termius; SFTP this bundle to /root first, then paste one line at a time)

### 1. Apply the migration to the LIVE database FIRST

The new code INSERTs ads_only/flip on every external_posts row and
SELECTs tiktok_connections — deploying the code first would 500
every post log. In the Supabase Dashboard -> SQL Editor, paste the
contents of db/migrations/20261130_tiktok_draft.sql and run it, OR
from the VPS:

psql "$KLIPR_DATABASE_URL" -f /root/klipr/db/migrations/20261130_tiktok_draft.sql

Verify it landed (Supabase SQL editor or psql):

SELECT column_name FROM information_schema.columns WHERE table_name='external_posts' AND column_name IN ('ads_only','flip');
SELECT count(*) FROM tiktok_connections;

Expected: two column rows (ads_only, flip); count 0 is fine — nobody
has connected a TikTok account yet. Also confirm the tokens are
invisible to the app client: run `SELECT * FROM tiktok_connections;`
with the anon key — it must return no rows, never a token.

### 2. Put the TikTok keys in the VPS env

Add these to the VPS env file the services read (the same place
OPENROUTER_API_KEY lives — check how the service loads env first,
do not guess the file):

TIKTOK_CLIENT_KEY=<from the TikTok developer portal>
TIKTOK_CLIENT_SECRET=<from the TikTok developer portal>
TIKTOK_REDIRECT_URI=https://klipr.dreamwebworkz.com/tiktok/oauth/callback

Also confirm these two already exist (they do if /swap works):
KLIPR_PUBLIC_BASE_URL=https://klipr.dreamwebworkz.com
KLIPR_SWAP_SIGNING_SECRET=<already set — it also signs the OAuth state>

Leave TIKTOK_REDIRECT_URI empty only if KLIPR_PUBLIC_BASE_URL is set —
the server then defaults the redirect URI to
<KLIPR_PUBLIC_BASE_URL>/tiktok/oauth/callback.

### 3. Back up, extract, verify, restart

cp /root/klipr/app/server.py /root/server.py.tiktok-draft-v1.bak
cp /root/klipr/app/worker.py /root/worker.py.tiktok-draft-v1.bak
cp /root/klipr/app/step6.py /root/step6.py.tiktok-draft-v1.bak
cp /root/klipr/app/config.py /root/config.py.tiktok-draft-v1.bak
ls -la /root/*.bak
cd /root/klipr
tar --no-same-owner -xzf /root/klipr-tiktok-draft-deploy.tar.gz
ls app/tiktok_draft.py db/migrations/20261130_tiktok_draft.sql tests/test_tiktok_draft.py DEPLOY-RUNBOOK-tiktok-draft.md
grep -n "tiktok_draft" app/worker.py
grep -n "tiktok/status" app/server.py
/root/klipr/.venv/bin/python -m py_compile app/server.py app/worker.py app/step6.py app/config.py app/tiktok_draft.py
echo COMPILE-OK
/root/klipr/.venv/bin/python -m unittest tests.test_tiktok_draft tests.test_external_post_acqr tests.test_step0 tests.test_swap_no_brand
systemctl restart klipr-api klipr-worker
systemctl status klipr-api klipr-worker --no-pager | head -30
curl -s https://klipr.dreamwebworkz.com/health
curl -s -X POST https://klipr.dreamwebworkz.com/tiktok/draft -H "Content-Type: application/json" -d '{}'
curl -s https://klipr.dreamwebworkz.com/tiktok/status
curl -s -X POST https://klipr.dreamwebworkz.com/tiktok/oauth/authorize -H "Content-Type: application/json" -d '{}'

## Expected results

- Migration: two column rows; tiktok_connections count 0.
- grep tiktok_draft in worker.py: the `elif kind == "tiktok_draft":` line.
- grep tiktok/status in server.py: the route + status handler lines.
- py_compile prints COMPILE-OK.
- Unit tests: 58 tests, OK (1 skipped — the pre-existing git check in
  test_step0). New suite alone: 26 tests.
- Both services active (running).
- health returns status ok.
- All three POSTs / the status GET return 401 with no token sent on
  purpose — that proves the routes are live and auth-gated. A 404
  means the code didn't land; a 500 means check
  `journalctl -u klipr-api -n 50 --no-pager` before retrying.

## Live check after deploy (first real draft — needs the app + a connected account)

- In the Dajavue app, open the Shop review screen and check the TikTok
  connection state: before the keys are set it says "not set up";
  after step 2 it says "not connected" until Matt taps Connect TikTok
  once (Login Kit flow — the callback page says "TikTok connected").
- Send one draft from a kept swap (flip OFF first). It should appear
  in the TikTok inbox as a draft, NOT as a published post. The app's
  job poll should show "Draft sent — check your TikTok inbox."
- Then send one with flip ON and confirm in TikTok that the video is
  mirrored (text reads backwards) while the stored render in Dajavue is
  still unflipped.
- If a draft fails with "not configured", the keys are missing or the
  redirect URI mismatches. If it fails with "token expired", reconnect
  once. If it fails with "scope_not_authorized", the video.upload scope
  was not approved in the developer portal yet.

## Rollback

cp /root/server.py.tiktok-draft-v1.bak /root/klipr/app/server.py
cp /root/worker.py.tiktok-draft-v1.bak /root/klipr/app/worker.py
cp /root/step6.py.tiktok-draft-v1.bak /root/klipr/app/step6.py
cp /root/config.py.tiktok-draft-v1.bak /root/klipr/app/config.py
rm /root/klipr/app/tiktok_draft.py /root/klipr/tests/test_tiktok_draft.py
systemctl restart klipr-api klipr-worker
curl -s https://klipr.dreamwebworkz.com/health

Note: the rollback restores the old code, which will 404 on
/tiktok/* — the app then degrades to its manual path, exactly as
before this deploy. The migration (new columns + table) is left in
place on purpose: it is backward compatible and the old code simply
does not use it. Do NOT drop tiktok_connections — it holds the
connected account's tokens.
