# Import from link — POST /media/fetch spec (draft, 2026-11-25)

Status: DEPLOYED + VERIFIED LIVE (2026-11-26). Slim bundle deployed to
VPS, health ok, POST /media/fetch returns 401 without token. Live test:
Matt's IG reel Dd61iQoh4SN, format audio → job 36daba4e-1595-44ea-ae46-
8c58b9c7322a done in 1 attempt, asset 734938ef-50d4-4a6d-8114-de62abe48cc0
(29.05s, uploader "Matt Faxon"), GET /assets/<id>/file 200, activated
to status active. First test failed with yt-dlp missing on VPS; fixed
by installing yt-dlp to /usr/local/bin. Frontend prompt now at
~/workspace/klipr/docs/LOVABLE-PROMPT-media-fetch-frontend.md.

## Build note (2026-11-25)

Files changed (local repo only):
- `app/media_fetch.py` (new) — URL validation, yt-dlp probe/download,
  ffmpeg audio extraction, ffprobe probe, `execute_media_fetch()`.
- `app/server.py` — `POST /media/fetch` (Step 6, user token only,
  enqueue only, 201 `{"job_id","status":"queued","format"}`); `GET /jobs`
  now also returns `payload` so a polling client can read `asset_id`.
- `app/worker.py` — `media_fetch` job branch; on success merges
  `asset_id`/`source_url`/`uploader` into the job payload and logs a
  `media_fetch_done` CRM event (source URL + uploader + asset_id).
- `app/queue.py` — `set_result()` merges a result dict into a job's payload.
- `app/step6.py` — `store_imported_asset()` stores the downloaded file
  as a `quarantined` asset (activate via `POST /assets/<id>/activate`).
- `tests/test_media_fetch.py` (new) — 13 new tests (23 total in suite).

Scope decided for v1: own-content only. `attest_own_content` must be
`true` or the route returns 400; the worker re-checks it and the URL.

IMPORTANT DEVIATION FROM THE DRAFT SPEC — enum values:
The draft said `source_origin` = pasted URL host (e.g. `youtube`) and
`production_method` = `imported_link`. Both would violate
`db/schema.sql` CHECKs (`source_origin` only `authentic`/`synthetic`;
`production_method` only `original`/`enhanced`/`assembled`) and fail
the insert, and `app/step6.py` enforces the same lists. The build
therefore uses the existing values only: kind `audio`/`video_clip`,
category `source_video`, source_origin `authentic`, production_method
`original`. The real host, source URL and uploader are preserved in the
asset `description` and in the job payload / CRM log instead. Do not
change this without a schema migration. A test
(`TestEnumConsistencyWithSchema`) pins this against schema.sql.

Verified locally (2026-11-25):
- `python3 -m py_compile` on all changed files: OK.
- `python3 -m unittest discover -s tests`: 23 tests, OK (1 pre-existing
  skip: DB check, no KLIPR_DATABASE_URL).
- Real HTTP handler smoke test (fake DB/auth, localhost only):
  no token → 401, admin token → 403, bad token → 401, attest false →
  400, bad host → 400, playlist → 400, bad format → 400, valid →
  201 queued, second fetch while one is in flight → 409. All PASS.
- yt-dlp/ffmpeg download tested with mocked subprocess only.

NOT verified (needs the VPS deploy + a real link):
- Real yt-dlp download from YouTube/TikTok/Instagram, real ffmpeg
  extraction, real DB insert, live `POST /media/fetch` on
  klipr.dreamwebworkz.com, the Lovable frontend (not built, per scope).
- `yt-dlp` / `deno` / `ffmpeg` presence on the VPS (ffmpeg is in the
  local venv only in this check; the VPS needs the deploy-step check).

## Deploy (Termius, VPS — not yet run)
Source of the request: Lovable proposed "Import from link" (YouTube /
TikTok / Instagram → audio or full video into the library) and asked
whether to build the frontend modal first or deploy the endpoint first.

## Verdict in one line

Endpoint first — but on the Klipr API, not on Voicebox, and with
own-content scope as the v1 default. A modal with no endpoint is a
dead button (same as the /swap prompts, which show "being installed"
on a 404).

## What Lovable got wrong — verified from server source

1. Wrong host. Lovable named `https://voicebox.dreamwebworkz.com/media/fetch`.
   Voicebox is the Qwen TTS service (CPU-only, one request at a time,
   no CORS, `POST /speak` only). Media download + ffmpeg belongs on
   the Klipr API at `https://klipr.dreamwebworkz.com`, the worker that
   already has ffmpeg and the assets pipeline.
2. It does not exist. Verified from `~/workspace/klipr/app/server.py`
   (read 2026-11-25) and the 2026-11-18 forensic audit: zero hits for
   `media/fetch`, `fetchSocialVideo`, or `media_items` in the Klipr
   server code or `db/*.sql`. The 404 is "never built", not "not
   deployed yet".
3. Lovable's claim that the frontend function `fetchSocialVideo` is
   already written, and that media lands in a Supabase bucket indexed
   in `media_items`, is UNVERIFIED — Lovable was not connected, so its
   code was not read. Do not paste a prompt that asserts either until
   it is read.
4. Server storage is Contabo, not Supabase, for Klipr assets.
   `app/server.py` stores assets via `get_storage(CONFIG)` + the
   `assets` table, and serves them at `GET /assets/<id>/file` (user
   token only). The Lovable Supabase display fork is a separate path;
   if the frontend expects Supabase, that integration has to be
   specified, not assumed.

## Endpoint contract (proposed, follows server.py Step 6 patterns)

- `POST https://klipr.dreamwebworkz.com/media/fetch`
- Auth: **user token only**, exactly like every other Step 6 write in
  `app/server.py`. Admin token → 403 ("admin token cannot write
  another user's private assets via Step 6 endpoints"). No token →
  401. This matches `POST /assets`, `POST /projects/<id>/render`.
- Request body (JSON):
  ```json
  {
    "brand_id": "<uuid>",
    "url": "https://www.youtube.com/watch?v=...",
    "format": "audio",
    "attest_own_content": true
  }
  ```
  `format` is `"audio"` or `"video"` only. `attest_own_content` is
  required true in v1 (see Scope below).
- Response: `201 {"job_id": "<uuid>", "status": "queued", "format": "audio"}`
  — enqueue only, like `POST /projects/<id>/render` enqueues a
  `render_photo_motion` job. The download does NOT run inline in the
  request handler. Poll `GET /jobs` for status; on success the job
  payload carries the new `asset_id`.
- Job kind: `media_fetch` (new, in `app/queue.py` / `app/worker.py`,
  alongside `render` / `render_photo_motion`).
- Worker (in `app/worker.py`, same server as the API):
  1. Validate URL again server-side (allowlist only, single video,
     no playlist, no login/cookies).
  2. `yt-dlp` download. YouTube needs **deno + an up-to-date yt-dlp**,
     otherwise 403 (verified note in the skills-library review).
     IG/TikTok reels work with yt-dlp directly.
  3. If `format == "audio"`: `ffmpeg` extract audio only
     (e.g. mp3/m4a), no video file kept.
     If `format == "video"`: keep the video file, capped (see Caps).
  4. Store via the same path as `s6.upload_asset` in `app/step6.py`:
     `assets` row, kind `audio` or `video_clip`, category
     `source_video`, `source_origin` = the pasted URL's host
     (e.g. `youtube`), `production_method` = `imported_link`,
     `hash_sha256`, mime, width/height/duration where known.
     Do NOT invent a new kind/category enum — reuse the existing
     ones, character for character (Lovable verification rule).
  5. On failure: job `error` set, no partial asset row left active.

## Caps (proposed v1)

- Domains: `youtube.com`, `youtu.be`, `tiktok.com`, `instagram.com`
  only. Anything else → 400.
- One video per request, no playlists, no channels, no live streams.
- Max duration 60 seconds for audio, 60 seconds for video in v1
  (reels/shorts length; raise only after v1 works).
- Max file size 100 MB; yt-dlp timeout 120 s; one fetch at a time
  per user (queue it, don't parallelise on the CPU box).
- No cookies, no account login, no age-gated / private content.
  Narrow exception (2026-11-30, Matt's call): YouTube bot-checks the
  VPS IP ("Sign in to confirm you're not a bot") even with deno
  installed, so for YouTube links ONLY, if a readable cookies file
  exists at YTDLP_COOKIES_FILE (default /root/klipr/.youtube-cookies.txt),
  yt-dlp gets --cookies <file> instead of --no-cookies, in both the
  probe and the download. No file -> old behavior. Instagram / TikTok
  never get the flag. The file is Matt's own YouTube session exported
  from his browser; it expires and needs re-exporting. No other auth
  (--cookies-from-browser, username/password, PO tokens) is used.

## Scope decision — Matt's call (not decided)

**Recommended v1: own-content only.**
The UI must carry an "this is my own video / I have the right to
use this audio" attestation, and the server must log the source URL
+ uploader + asset_id for every fetch. That is the only scope that
does not turn Klipr into a tool for ripping other creators' music
and reels.

Why it matters: YouTube's terms prohibit downloading except through
authorised means, TikTok/IG are the same, and pulling third-party
music into edits is exactly the unoriginal-content pattern that
gets Meta/TikTok accounts demonetised or struck. Klipr's users
posting that output would carry the risk, and Klipr would be the
tool that enabled it.

Open-to-any-link is a later, separate decision, with its own legal
review — do not build v1 as if that decision is already made.

## Deploy (Termius, VPS — not yet run)

Code is already written locally; deploy is copy + verify + restart,
not writing code on the VPS.

1. On this machine (Muse): build the deploy bundle —
   `bash scripts/build-deploy-bundle.sh` — it writes
   `~/workspace/klipr-step6-deploy.tar.gz` (excludes .env, token
   files, storage, backups — verify the secret check prints empty).
2. Copy the bundle to the VPS `/root/klipr` and extract it there
   (same path as the Step 6 deploy: copy bundle, extract in
   `/root/klipr`, overwriting the old `app/` files).
3. On the VPS (`/root/klipr`, as root): install/verify the new tools
   yt-dlp needs for YouTube — `yt-dlp` (latest) and `deno` — plus
   `ffmpeg` (already a Step 6 dependency):
   `yt-dlp --version`, `deno --version`, `ffmpeg -version`.
   Install yt-dlp via pip (`/root/klipr/.venv/bin/pip install -U yt-dlp`)
   or the standalone binary; install deno from its official installer.
   Without deno + up-to-date yt-dlp, YouTube returns 403.
4. Restart BOTH services (any code change needs both):
   `systemctl restart klipr-api klipr-worker`
   then `systemctl status klipr-api klipr-worker --no-pager`
   and `curl -s https://klipr.dreamwebworkz.com/health`.
5. Test with Matt's OWN reel only, with his user token (never paste
   the token in chat; copy it from Termius output only):
   `curl -s -X POST https://klipr.dreamwebworkz.com/media/fetch`
   with body `{"brand_id": "<his brand>", "url": "<his own reel>",
   "format": "audio", "attest_own_content": true}`, then poll
   `GET /jobs` (payload carries `asset_id` when done), then
   `GET /assets/<id>/file` to confirm the audio asset exists, then
   `POST /assets/<id>/activate` — new assets start quarantined.
6. Only after the endpoint test passes, paste the Lovable frontend
   prompt for the "Import from link" modal — with the CORRECT host
   (`klipr.dreamwebworkz.com`, not voicebox) and the CORRECT
   contract above, and naming the wrong `voicebox.../media/fetch`
   suggestion so Lovable does not reuse it.

## Frontend prompt (to write after the endpoint is live)

- One modal in Assets / music selector: "Import from link".
- Fields: URL, format Audio / Full video, brand, own-content
  attestation checkbox (required).
- On submit: `POST /media/fetch` with the user token, show
  "queued", poll `GET /jobs`, show the new asset in the library
  when the job completes. On 404/400 show the server's error,
  not a generic success.
- Do NOT build this before step 4 above passes.

## Open questions for Matt

1. Scope: own-content only for v1 — DECIDED 2026-11-25 (Matt picked
   "build the server endpoint first, on the Klipr API"; v1 is
   own-content only per the task). Open-to-any-link stays a later,
   separate decision.
2. Audio cap: 60 s enough, or do you need full-length songs?
3. Do you want this in Assets, in the editor music selector, or both?
