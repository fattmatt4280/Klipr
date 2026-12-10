# Lovable prompt — Klipr: TikTok Shop Swap (paste link → swap a proven clip)

Paste this into Lovable as-is. It adds Shop Swap — the TikTok Shop
affiliate flow: paste a TikTok Shop product link, the product fills
itself in, pick a character, pick an already-proven video, and swap
the character into it. No video is generated from scratch. The swap
runs through the existing `/swap` worker job (same engine as
Character Swap). The app is the link parser, the pickers, the preview,
and the save — TikTok attaches the product link at post time, the app
never does.

## Setup (before this prompt — the engine, not the app)

The swap is the Character Swap engine, unchanged: FLUX Video Edit
(`black-forest-labs/flux-video-edit` via the existing OpenRouter
connection), $0.03/second of output. It takes the source video at an
HTTPS URL plus a text edit prompt, and returns the edited video with
the source clip's geometry, duration, and audio preserved. The
worker's `/swap` job orchestrates it (host the source → submit → poll
→ download → save), same async pattern as `/speak/jobs`. Until the
endpoint is live, the app must show "Character Swap is being
installed — check back soon" instead of failing when `/swap` answers
404. (The deploy is a separate Termius job; this prompt does not
deploy anything.)

The product auto-fill is pure client-side parsing — no server, no
API, no key, no cost. TikTok's own share link carries the product in
the URL: a chunk called `og_info`, URL-encoded JSON with `title` and
`image`. Verified live Nov 18, 2026: decoding a real share link's
`og_info` returned the exact product title and an 800x800 product
image URL. The parser: (1) follow short links (`vt.tiktok.com`) to
the canonical URL; (2) take the product ID from `/view/product/<id>`
or `/pdp/.../<id>` in the URL; (3) URL-decode the `og_info` query
param as JSON and read `title` and `image`. Price is NOT in `og_info`
— leave price blank unless the title itself carries it (it often
does, e.g. "$35 Value"). If `og_info` is missing, do not block: show
the manual fields (title text + photo upload) and let the user fill
them in. A plain server fetch of the product page is NOT the fallback
— tested Nov 18, the raw page has no og tags in it (all JavaScript),
so do not build on fetching.

## What already exists (do not rebuild or break)

- Character Swap (see LOVABLE-PROMPT-character-swap.md): upload-first
  flow, character picker (saved characters first + free-text custom,
  no originality gate, never marketed for swapping in characters the
  user didn't create), `/swap` worker job, before/after preview,
  Keep-as-new-layer / Discard, invisible watermark + "AI-generated"
  metadata on every swapped export, 18+ age gate.
- Manual editor with a timeline that already loads multiple images
  and videos. Asset upload already works through the existing path:
  send raw base64 only (no data-URL prefix — the server's decoder is
  strict), kind `photo` or `video_clip`, plain `.mp4` filename for
  video.
- Saves go to Supabase for instant display, with a background save to
  the Contabo server. Keep that split exactly as it is.
- Auth/token handling stays as it is. Do not invent new server
  endpoints — Shop Swap reuses `/swap`. Do not change the API base
  URL.
- The video-templates library (video_templates table) is a separate
  flow (generate from scratch). Shop Swap does not touch it.

## Database (run first, in the Supabase SQL editor)

The seed file `klipr/db/seed-shop-base-clips.sql` creates the
`base_clips` table and loads the 5 starting clips. Run it before
pasting this prompt. The table:

- `slug` (unique), `title`, `source_handle`, `source_url`,
  `views` (bigint, NULL when unrecorded), `duration_seconds`,
  `width`, `height`, `category`, `product_on_screen` (short text:
  what the person is holding/using, or NULL), `product_note`,
  `storage_url` (NULL until the clip file is uploaded),
  `created_at`.
- Row-level security: SELECT open to `anon` AND `authenticated` —
  the app reads Supabase as anon (token login, not Supabase Auth),
  so an `authenticated`-only policy shows an empty library. This
  exact mistake already happened once with video_templates.

The 5 seed clips (source files are on the VM, upload once through
the app — see Feature 2):
- `carp-catch` — Maria Rossaless catch-and-cook FB reel, ~2.1M
  views, 20.4s, 720x1280. Product on screen: the fish she holds.
- `gracie-top-reel` — Gracie Bestie street-interaction IG reel,
  6.7M views, 16.9s, 720x1566. Product on screen: the pink phone.
- `gracie-street-pic` — Gracie Bestie "better pic" street clip,
  18.0s, 720x1566. Product on screen: the pink phone.
- `gracie-glizzy` — Gracie Bestie Flaming Glizzy challenge,
  17.5s, 720x1566. Product on screen: the food.
- `wap-stage` — sign-language-interpreter stage reel, 12.2s,
  720x1566. Product on screen: NONE — see the warning in Feature 2.

## Feature 1 — Paste the Shop link (the entry point)

Add a "Shop Swap" entry that starts with a link field, not an
upload.

- One field: paste a TikTok Shop product link (full share link,
  short `vt.tiktok.com` link, or `shop.tiktok.com` link). A Parse
  button (and paste-to-parse) runs the client-side parser above.
- On success show the product card: product image, title, product
  ID, and the shop link. The title is editable in place. Show the
  price only if it came from the title — never invent one.
- On parse failure (no `og_info`, unrecognised URL) show the manual
  fallback inline: title field + product photo upload (existing
  upload path, kind `photo`). Never show an error page; the manual
  path is the fallback, not a dead end.
- The parsed product (title, image URL, product ID, shop link)
  travels with the draft/job — it is needed again at post time.
  Keep it visible on screen through Features 2–4 so the user always
  sees what product this video is selling.

## Feature 2 — Pick a proven clip (the base video)

After the product card, show the proven-clip picker.

- Cards from the `base_clips` table, in views order: thumbnail,
  title, views, duration, category, source link. Each card also
  shows what product is on screen ("holds a fish", "holds a phone").
- Plus "Upload your own base video" — the existing upload path
  (kind `video_clip`, category `base_clip`). An uploaded clip joins
  the library for that user.
- Clips whose `storage_url` is still NULL (not yet uploaded) show
  "Upload clip" instead of a play button — tapping it opens the
  existing upload path and sets `storage_url` when done. The 5 seed
  clips start in this state until their files are uploaded once.
- WARNING, on clips with no product on screen (`product_on_screen`
  NULL, e.g. `wap-stage`): show "No product visible in this clip —
  TikTok Shop may reject the product link. Pick a clip where the
  person holds or uses something." Do not block the pick — warn and
  let the user decide. TikTok Shop's rule is that the video must show
  the real physical product; the swap keeps whatever product is in
  the person's hands, it cannot invent one.

## Feature 3 — Pick your character (reuse, do not rebuild)

After the clip, show the SAME character picker as Character Swap —
same component, same list, same rules. Saved characters first (own
locked avatar, generated characters e.g. Alina Noire, each with
thumbnail, name, and full lock description), plus the free-text
"custom character" field. No originality gate, no character photo
upload (the edit model takes no image references — the character is
always text-described).

## Feature 4 — Swap (worker job, keep the product)

- "Swap" submits an async job to the worker `/swap` endpoint with
  the chosen base clip, the chosen character, and the product. The
  edit prompt is: replace the person in the video with the character
  (full lock description), keep everything else exactly the same —
  especially the product/object in their hands, the framing, motion,
  timing, gestures, lighting, background, and audio. The swap
  replaces the WHOLE person — body, clothes, proportions — not just
  the face. The product in frame stays the product.
- Clips over 15 seconds are split into chunks by the worker and
  stitched (the edit model caps input at 15s) — the app shows one
  progress bar for the whole job, not per-chunk state.
- Show progress while it runs. Same "being installed" message as
  Character Swap while `/swap` answers 404.

## Feature 5 — Preview + save as a new layer (non-destructive)

Same as Character Swap: side-by-side before/after preview, "Keep"
saves the swapped video as a NEW layer/version in the EDL (original
stays untouched, toggle before/after, undo, re-run with a different
character), "Discard" deletes the swapped render. Every swapped
export carries the invisible watermark and the "AI-generated"
metadata label. Behind the 18+ age gate.

## Feature 6 — Post to TikTok with the Shop link

After Keep, show the post card — this is where the product link
actually gets attached, and the app is honest that it happens in
TikTok, not in Klipr.

- Show the product card again (image, title) with a "Copy product
  link" button and the exact steps: upload the kept video in the
  TikTok app → on the post screen tap Add link → Products → pick
  the product from your showcase → publish. Shoppable videos go
  through an extra TikTok review before the link appears.
- One line under it, plain: "Klipr renders the video. TikTok
  attaches the product link — the app can't do that part."
- The kept video is recorded the same way other Klipr videos are
  (project asset, metrics tracked after posting as usual). No new
  posting or metrics code in this prompt.

## Out of scope for this prompt

No TikTok Shop API, no Partner Center app, no price fetching, no
auto-posting to TikTok, no in-app Shop-link attachment (TikTok does
that). No new server routes — `/swap` is reused as-is. No generation
from scratch (that is the templates flow). No in-app editing of
characters or clips. No marketing copy for this feature beyond the
user's own characters.

## Done when

- Pasting a TikTok Shop share link auto-fills the product card
  (image + title + product ID) with no API call; a link without
  `og_info` falls back to manual title + photo, never an error.
- The proven-clip picker lists the 5 seed clips in views order
  with views/duration/category and what product is on screen;
  clips without an uploaded file show "Upload clip" and uploading
  sets them playable.
- Picking a clip with no product on screen shows the Shop warning
  and still lets the user continue.
- The character picker is the same one as Character Swap (saved
  characters + free-text custom).
- Swap runs the `/swap` job with the product-keep prompt, shows
  progress, and the preview shows the character in place of the
  original person with the product still in their hands and the
  original audio.
- "Keep" saves a new non-destructive layer; "Discard" removes the
  swap; watermark + AI-generated label on the export; 18+ gate.
- The post card shows the product, the copy-link button, and the
  exact TikTok attach steps.
- If `/swap` is not deployed yet, the app shows the "being
  installed" message instead of an error.
- Existing uploads, timeline, Character Swap, templates, Supabase
  display, and background server save all still work exactly as
  before.
