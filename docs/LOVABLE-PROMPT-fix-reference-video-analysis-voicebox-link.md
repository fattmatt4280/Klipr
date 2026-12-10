# Lovable prompt — Klipr: fix the voicebox link in reference video analysis

Paste this into Lovable as-is. This is a small, scoped fix. Do not
rebuild Import from link, do not rebuild the server endpoint, do
not change anything else in the app.

## The problem (verified)

Reference video analysis still has an older link-download path that
points at `voicebox.dreamwebworkz.com` — the wrong host. Voicebox
is the Qwen TTS service (`POST /speak` only, no CORS). It has no
media-download endpoint, so that link will 404 / fail.

The correct host is `https://klipr.dreamwebworkz.com`, and the
correct endpoint is the already-live, already-verified
`POST https://klipr.dreamwebworkz.com/media/fetch`.

Verified live 2026-11-26: that endpoint queued job
`36daba4e-1595-44ea-ae46-8c58b9c7322a` for Matt's own IG reel
`Dd61iQoh4SN`, finished done in 1 attempt, created asset
`734938ef-50d4-4a6d-8114-de62abe48cc0` (29.05s, uploader
"Matt Faxon"). The new "Import from link" modal in Assets already
calls it successfully in the app (IG reel `DbLteXCh5C`, 50.1s audio,
"Imported — 50.1s audio from instagram").

## Step 0 — inspect first, do not guess (mandatory)

Before changing anything, find the reference video analysis code
and report it in your reply:
- The exact file(s) and function(s) for reference video analysis,
  and the exact URL it calls today (copy the string from the live
  code — expect a `voicebox.dreamwebworkz.com` URL).
- What that download is for: does analysis need the video file,
  the audio only, or just a URL to play / preview?
- Whether it already reuses the "Import from link" code (the
  modal / function built in the previous prompt), or has its own
  separate download code.
- Where the Klipr user token is read from for this feature, and
  whether it is the same server-side token the Import from link
  modal uses.

If you cannot find a voicebox URL in the live code, say so, show
what you searched, and stop — do not invent a fix.

## The fix — one of these two, no third option

**Option A (preferred, if analysis needs a file):**
Route the download through the same live endpoint as Import from
link, reusing its code/function where possible — do not write a
second downloader:
- `POST https://klipr.dreamwebworkz.com/media/fetch`
- Auth: `Authorization: Bearer <user token>` — the SAME user token
  the Import from link modal uses (server-side, never in client
  code, never in a browser URL, never logged).
- Body (JSON, exact keys):
  ```json
  {
    "brand_id": "<current brand uuid>",
    "url": "<pasted url>",
    "format": "video",
    "attest_own_content": true
  }
  ```
  Use `"video"` for analysis (it needs the picture, not just
  audio), unless Step 0 shows analysis only needs audio — then
  use `"audio"`.
- `attest_own_content` must be `true` — the server returns 400
  if it is not. If this analysis flow has no attestation checkbox
  today, add the same one Import from link uses ("This is my own
  video, or I have the right to use this audio.") and block the
  call until it is checked. Own-content only in v1.
- Response is `201 {"job_id": "<uuid>", "status": "queued",
  "format": "video"}` — enqueue only. Poll
  `GET https://klipr.dreamwebworkz.com/jobs` with the same token
  until the job is `done`, read `asset_id` from its payload, then
  call `POST https://klipr.dreamwebworkz.com/assets/<asset_id>/activate`
  and run analysis on that asset — exactly like Import from link
  does. On `failed`, show the job's `error` verbatim.
- Caps the server enforces: domains `youtube.com`, `youtu.be`,
  `tiktok.com`, `instagram.com` only, one video per request, no
  playlists, max 60 seconds, max 100 MB, one fetch at a time per
  user (409 if a second is in flight). Show those errors verbatim.

**Option B (if analysis cannot meet the own-content rule, or
does not actually need to download):**
Remove the download from reference video analysis entirely.
Replace it with: "Import the reference first with Import from
link, then pick it from Assets to analyse." Point the user to the
existing Import from link button. Do NOT leave a dead download
button, do NOT leave a voicebox URL, do NOT call any other
download service.

Choose A or B based on what Step 0 finds, and say which you chose
and why in your reply. Do not do both, do not build a new
downloader, do not add a new endpoint.

## After the fix

- Search the whole codebase for `voicebox.dreamwebworkz.com`
  and report every remaining hit. The only allowed hits are
  Voicebox's own TTS calls (`POST /speak` for voice generation).
  Any media-download hit is a bug — fix it the same way or remove
  it, and list it in your reply.
- Do not leave a `voicebox.../media/fetch`, `fetchSocialVideo`,
  or `media_items` reference anywhere in the code.

## Out of scope for this prompt

- No server code, no new endpoints, no new Supabase tables or
  Edge Functions, no changes to Import from link, asset search,
  Pixabay, Auto render, Voicebox TTS, posting, metrics, templates,
  or the timeline.
- No open-to-any-link mode, no removal of the attestation rule.
- No token storage changes, no new auth flow.

## Done when

- No media-download code in the app calls
  `voicebox.dreamwebworkz.com` — a codebase search for that host
  returns only Voicebox TTS (`/speak`) hits, if any.
- Reference video analysis either (A) imports through
  `POST https://klipr.dreamwebworkz.com/media/fetch` with
  attestation, polling, and activation, and analysis runs on the
  imported asset — or (B) has no download at all and directs the
  user to Import from link first.
- Pasting Matt's own IG reel in reference video analysis works
  end-to-end (or, under B, the "import first" message shows and
  the imported asset can then be analysed).
- No token appears in client code, in a browser URL, in logs, or
  in any error shown to the user.
- Existing Import from link, uploads, timeline, Supabase display,
  and background server save all still work exactly as before.
