# Lovable prompt — Klipr: link upload + recreation (MVP weekend)

Paste this into Lovable as-is. It covers exactly the two features Matt named
on 2026-11-13 ("Link upload and recreation") — nothing extra.

## What already exists (do not rebuild or break)

- Manual editor with a timeline that already loads multiple images and videos.
- Asset upload already works through the existing path: send raw base64 only
  (no data-URL prefix — the server's decoder is strict), kind `photo` or
  `video_clip`, category `source_video`, plain `.mp4` filename for video.
- Saves go to Supabase for instant display, with a background save to the
  Contabo server. Keep that split exactly as it is.
- Completed blueprints are frozen. Editing a finished video means making a
  new version of it, never editing the frozen original.
- Auth/token handling stays as it is. Do not invent new server endpoints;
  reuse the existing asset upload. Do not change the API base URL.

## Feature 1 — Link upload

Add a "Paste link" input in the editor (next to the existing upload button).

- If the pasted URL points directly at an image or video file
  (.jpg / .jpeg / .png / .mp4 / .mov / .webm), fetch it, then import it into
  the timeline as a normal asset through the existing upload path above
  (raw base64, correct kind/category). It must then behave exactly like an
  asset uploaded from the phone: trimmable, reorderable, deletable.
- If the URL is not a direct media file (for example an Instagram or TikTok
  reel page), do not fail silently and do not guess. Show one clear message:
  "That link isn't a direct file — paste the direct image/video link, or
  save it to your phone and upload it." Keep whatever is already in the
  timeline untouched.
- Show download/import progress while it fetches, and an error message if
  the fetch fails.

## Feature 2 — Recreation

Add a "Recreate" action with two modes, both creating a new editable draft
(the original is never overwritten):

1. **New version of my video** — on any finished video, "Recreate" copies its
   frozen blueprint into a fresh editable draft (same clips, order, timings,
   text, and effects as a starting point). The finished original stays
   untouched and still shows as finished.
2. **Recreate from a reference link** — "Recreate" also accepts a pasted
   reference link, stores that link on the new draft as its reference, and
   if the link is a direct media file, imports it into the timeline via
   Feature 1. The draft otherwise starts empty for a manual rebuild in the
   editor.

## Out of scope for this prompt

No new text effects, transitions, filters, or audio tools. No changes to
Auto render, Voicebox, posting, or metrics. No new server routes.

## Done when

- Pasting a direct .mp4 link puts that clip in the timeline and it plays.
- Pasting a reel-page link shows the clear message and loses nothing.
- "Recreate" on a finished video opens an editable copy while the original
  stays finished.
- "Recreate" from a reference link saves the link on the draft.
- Existing uploads, timeline, Supabase display, and background server save
  all still work exactly as before.
