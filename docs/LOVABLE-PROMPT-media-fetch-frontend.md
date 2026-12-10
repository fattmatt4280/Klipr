# Lovable prompt — Klipr: "Import from link" modal (frontend only)

Paste this into Lovable as-is. The server endpoint is ALREADY BUILT,
DEPLOYED, and VERIFIED LIVE — do not rebuild it, do not invent a new
one, do not change the contract below. This prompt is frontend only:
one modal that calls the live endpoint.

## Verified live (2026-11-26 — do not re-derive, do not guess)

- `POST https://klipr.dreamwebworkz.com/media/fetch` returned 201
  and queued job `36daba4e-1595-44ea-ae46-8c58b9c7322a` for Matt's own
  IG reel `Dd61iQoh4SN`, format `audio`. The job finished `done` in
  1 attempt and created asset `734938ef-50d4-4a6d-8114-de62abe48cc0`
  (29.05s, uploader "Matt Faxon"). `GET /assets/<id>/file` returned
  200, and `POST /assets/<id>/activate` set it to `active`.
- The host is `https://klipr.dreamwebworkz.com` — the Klipr API.
  Do NOT use `https://voicebox.dreamwebworkz.com/media/fetch`.
  Voicebox is the Qwen TTS service (`POST /speak` only, no CORS).
  That wrong host was Lovable's earlier suggestion — do not reuse it.
- Do NOT use a function called `fetchSocialVideo`, and do NOT use a
  Supabase table called `media_items`. Neither exists. Server storage
  is Contabo: the `assets` table, served at `GET /assets/<id>/file`.
- A first test failed with `[Errno 2] No such file or directory:
  'yt-dlp'` because yt-dlp was not installed on the VPS. That is
  fixed — yt-dlp is installed at `/usr/local/bin/yt-dlp` now. Do not
  reinstall it, do not add an install step to this build.

## Step 0 — inspect first, do not guess (mandatory)

Before writing any modal code, inspect what actually exists and
report it in your reply:
- Where the app keeps the Klipr user token and API base URL today
  (Setup / sessionStorage / wherever the live code reads it from).
  Reuse that exact token handling for this modal. Do NOT invent a
  new token field, do NOT hardcode a token, do NOT log it, do NOT
  put it in a browser URL.
- Which brand the app currently has selected, and how it gets the
  `brand_id` for other Step 6 writes (`POST /assets`, render).
  Reuse that exact brand source — do not hardcode a brand UUID.
- Where the Library / Assets panel and the editor music selector
  live, and how assets already appear there after an upload.
  The imported asset must appear the same way, through the same
  refresh path — do not build a second library list.

If any of the above does not exist in the live code, say so and
stop — do not guess a token store, brand source, or library path.

## What already exists (do not rebuild or break)

- Supabase integration is connected (project qexvqansnxsohgpxhhvh);
  saves go to Supabase for instant display, with a background save
  to the Contabo server. Keep that split exactly as it is.
- Manual editor with timeline (trim / split at playhead / drag
  reorder / playhead-preview sync) — do not change it.
- Asset upload already works through the existing path. Do not
  change it, do not change the API base URL, do not invent new
  Contabo server endpoints.

## Feature — "Import from link" modal

Add one modal, reachable from the Library / Assets panel AND from
the editor music selector (same modal, same code, both entry points).
Title: "Import from link". Subtitle: "Paste a link to your own
YouTube, TikTok or Instagram video."

Fields, in order:
1. URL — text input, placeholder
   `https://www.instagram.com/reel/...`
2. Format — two-way toggle: `Audio` (default) / `Full video`.
   Audio extracts the audio only (mp3). Full video keeps the video.
3. Brand — the current brand, shown read-only (reuse Step 0 source).
4. Attestation — checkbox, REQUIRED, unchecked by default:
   "This is my own video, or I have the right to use this audio."
   Submit is disabled until it is checked. This is own-content
   only in v1 — no open-to-any-link mode, no "import anyone's reel"
   wording anywhere in the UI.

On submit, call the VERIFIED endpoint — use this exact contract:

- `POST https://klipr.dreamwebworkz.com/media/fetch`
- Auth: `Authorization: Bearer <user token>` — the SAME user token
  the app already uses for Step 6 writes. Admin token → 403, no
  token → 401. Never send the token anywhere else.
- Body (JSON, exact keys):
  ```json
  {
    "brand_id": "<current brand uuid>",
    "url": "<pasted url>",
    "format": "audio",
    "attest_own_content": true
  }
  ```
  `format` is `"audio"` or `"video"` only. `attest_own_content`
  must be `true` — the server returns 400 if it is not.
- Response on success: `201 {"job_id": "<uuid>", "status":
  "queued", "format": "audio"}` — enqueue only. The download
  does NOT run inline. Do not show a success state yet.

Polling — after a 201:
- Poll `GET https://klipr.dreamwebworkz.com/jobs` with the same
  user token, every 3 seconds, up to 3 minutes.
- Find the job by the returned `job_id`. Show "Queued…" then
  "Downloading…" while `status` is `queued` / `running`.
- On `status: "done"`: the job `payload` carries the new
  `asset_id`, plus `duration`, `platform`, `uploader`, `source_url`.
  New assets start `quarantined` — immediately call
  `POST https://klipr.dreamwebworkz.com/assets/<asset_id>/activate`
  with the same user token, then refresh the Library / Assets
  panel through the existing refresh path so the new asset appears
  like any other asset. Show "Imported — [duration]s audio from
  [platform]" with a tap to preview it.
- On `status: "failed"`: show the job's `error` text VERBATIM,
  e.g. "yt-dlp download failed: …". Do NOT show a generic success,
  do NOT show "being installed", do NOT hide the error.
- If a second fetch is submitted while one is in flight for the
  same user, the server returns 409 — show its error verbatim and
  keep the first job polling. Disable Submit while a fetch is
  in flight.

Error handling — show the server's error, verbatim, never a
generic message:
- 400 (bad URL / bad host / playlist / attest false / bad format):
  show the returned `error` text.
- 401: "Sign in again — your Klipr token is not working."
  Do NOT paste the token, do NOT show it in the error.
- 403: "This token cannot import — use your user token, not the
  admin token."
- 409: "A fetch is already running — wait for it to finish."
- Network / timeout: "Could not reach klipr.dreamwebworkz.com —
  check your connection and try again."

Caps the server enforces (do not promise more in the UI):
- Domains only: `youtube.com`, `youtu.be`, `tiktok.com`,
  `instagram.com`. Anything else → 400. Validate the host in the
  modal before submitting and show "Only YouTube, TikTok or
  Instagram links" for anything else.
- One video per request, no playlists, no channels, no live streams.
- Max duration 60 seconds, max file 100 MB, one fetch at a time
  per user. YouTube needs deno + up-to-date yt-dlp server-side —
  that is already handled on the VPS, do not add client logic for it.

Do NOT invent or change any of these values: the stored asset is
kind `audio` or `video_clip`, category `source_video`,
`source_origin` `authentic`, `production_method` `original`.
Those are the server's schema CHECK values — do not send
`imported_link`, a URL host, or any other value for them, and do
not create a new kind/category. The real source URL, platform and
uploader are already preserved in the job payload and the asset
description server-side.

## Out of scope for this prompt

- No server code, no new endpoints, no Supabase Edge Function,
  no `media_items` table, no `fetchSocialVideo` function.
- No changes to Auto render, Voicebox, posting, metrics, templates,
  timeline trim/split/reorder, asset search, or Pixabay.
- No open-to-any-link mode, no download of other creators' content
  without attestation, no removal of the attestation checkbox.
- No new text effects, transitions, filters, or audio tools.
- No token storage changes, no new auth flow.

## Done when

- The modal opens from the Library / Assets panel and from the
  editor music selector.
- Submit is disabled until a URL is pasted AND the attestation
  checkbox is checked.
- Pasting Matt's own IG reel with format Audio returns a 201,
  shows "Queued…" then "Downloading…", then on job done calls
  activate and shows the new audio asset in the Library, playable
  in preview, with its duration shown.
- Pasting a non-YouTube/TikTok/Instagram URL shows "Only YouTube,
  TikTok or Instagram links" before any request is sent.
- Pasting a YouTube playlist URL shows the server's 400 error
  verbatim.
- Submitting with the attestation unchecked is impossible.
- No token appears in client code, in a browser URL, in logs, or
  in any error shown to the user. No request goes to
  voicebox.dreamwebworkz.com. No `fetchSocialVideo` or
  `media_items` reference exists in the code.
- Existing uploads, timeline, Supabase display, and background
  server save all still work exactly as before.
