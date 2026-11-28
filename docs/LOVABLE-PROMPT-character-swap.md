# Lovable prompt — Klipr: Character Swap (upload first, whole body)

Paste this into Lovable as-is. It adds Character Swap — the WHOLE person in
the user's uploaded video replaced by their character, body and all,
keeping the motion, framing, and audio. The swap runs through the OpenRouter
video-edit API (see "Setup" below); the app is the upload, the picker, the
preview, and the save.

## Setup (before this prompt — the engine, not the app)

The swap is a hosted video-edit call, not local compute: FLUX Video Edit
(`black-forest-labs/flux-video-edit` via the existing OpenRouter
connection), $0.03/second of output. It takes the source video at an HTTPS
URL plus a text edit prompt, and returns the edited video with the source
clip's geometry, duration, and audio preserved. The worker's `/swap` job
orchestrates it (host the upload → submit → poll → download → save), same
async pattern as `/speak/jobs`. The engine is already proven on a 5s test
(see `klipr/character-swap/test/bodyswap-flux.mp4`). Until the endpoint is
live, the app must show "Character Swap is being installed — check back
soon" instead of failing when `/swap` answers 404.

Known limit, built into the design: the edit model takes NO image
references, so the character is described in text (the full lock
description from the avatar), not by photo. And it can leave tight
close-ups unswapped while wider shots swap fully — the preview exists so
the user judges each result, and a re-run with a stronger prompt is the
remedy, not a silent accept.

## What already exists (do not rebuild or break)

- Manual editor with a timeline that already loads multiple images and videos.
- Asset upload already works through the existing path: send raw base64 only
  (no data-URL prefix — the server's decoder is strict), kind `photo` or
  `video_clip`, category `source_video`, plain `.mp4` filename for video.
  (Link upload uses the same path — see
  LOVABLE-PROMPT-link-upload-recreation.md.)
- Saves go to Supabase for instant display, with a background save to the
  Contabo server. Keep that split exactly as it is.
- Completed blueprints are frozen. Editing a finished video means making a
  new version of it, never editing the frozen original.
- Auth/token handling stays as it is. Do not invent new server endpoints
  except the one `/swap` job below, which the worker already owns. Do not
  change the API base URL.

## Feature 1 — Upload the video (the entry point)

Add a "Character Swap" entry in the editor that starts with file/video
upload — the user's own footage, from their phone.

- Reuse the existing upload path above (raw base64, kind `video_clip`,
  category `source_video`). The uploaded clip becomes the swap source and
  appears in the timeline as a normal asset.
- Accept the formats the editor already accepts. If the file is not a
  video, show one clear message and lose nothing.
- Show upload progress. The original upload is never modified by the swap
  — it stays as the before-state.

## Feature 2 — Pick your character (no originality gate)

After the upload, show the character picker.

- The picker lists the user's saved characters: their own locked avatar
  and their generated characters (e.g. Alina Noire), each with its image
  thumbnail, name, and the full lock description that goes into the edit
  prompt.
- Plus a free-text "custom character" field: the user types any character
  description and the swap uses it. The app does NOT verify where a
  character came from or whether it's original — that's Matt's call, and
  the feature is never marketed or advertised for swapping in characters
  the user didn't create. The picker just offers saved characters first.
- The character is always text-described (the edit model takes no image
  references), so there is no character photo upload at all.

## Feature 3 — Swap (worker job, whole body)

- "Swap" submits an async job to the worker `/swap` endpoint with the
  source video asset and the chosen character. The worker hosts the video
  at a signed HTTPS URL, sends the edit prompt (replace the person in the
  video with the character, full lock description, keep everything else
  exactly the same: camera, framing, timing, gestures, lighting,
  background), and polls until the edited video is ready. Show progress
  while it runs. The edit preserves the source clip's geometry, duration,
  and audio — motion, lip-sync, lighting, and sound all come from the real
  clip.
- The swap replaces the WHOLE person — body, clothes, proportions — not
  just the face. The character is described in text (the edit model takes
  no image references); the full lock description from the avatar is what
  keeps it consistent.

## Feature 4 — Preview + save as a new layer (non-destructive)

- When the job finishes, show a side-by-side before/after preview (original
  vs swapped) in the editor.
- "Keep" saves the swapped video as a NEW layer/version in the EDL — the
  original stays untouched, the swap can be toggled before/after, undone,
  or re-run with a different character. "Discard" deletes the swapped render
  and keeps the original.
- Every swapped export carries the invisible watermark and the
  "AI-generated" metadata label, same as all generated video in Klipr.
- Character Swap sits behind the 18+ age gate, same as avatars.

## Out of scope for this prompt

No body/skin-only swap — the feature is the whole person. No changes to
Auto render, Voicebox, posting, or metrics. No new server routes except
`/swap`. No in-app editing of characters (character setup is its own
flow). No marketing copy for this feature beyond the user's own characters
— the picker offers saved characters first and a free-text custom field,
and the feature is never advertised for swapping in characters the user
didn't create.

## Done when

- Uploading a video from Character Swap puts the clip in the timeline
  through the existing upload path.
- The character picker shows the user's own avatar plus their generated
  characters (e.g. Alina Noire), with the no-character message when there
  are none.
- Picking a character and hitting Swap runs the worker job with progress,
  and the preview shows the swapped person with the original audio.
- "Keep" saves it as a new non-destructive layer; the original is still
  there and the before/after toggle works. "Discard" removes the swap.
- The swapped export carries the watermark + AI-generated label.
- If `/swap` is not deployed yet, the app shows the "being installed"
  message instead of an error.
- Existing uploads, timeline, Supabase display, and background server save
  all still work exactly as before.
