# Lovable prompt — Klipr: natural-language asset search + Pixabay stock, in the manual editor

Paste this into Lovable as-is. It adds ONE search box to the manual
editor's Library / Media panel that searches two sources together:
(1) Matt's own library, and (2) free Pixabay stock video + photos.
No Filmsupply — $109–$219+ per clip, no public API, Matt does not
want it. No Pexels either for now — Pexels paused new API key
issuance on 2026-09-30 ("New API key issuance is currently
paused"), no reopening date, existing keys still work. Pixabay is
the direct swap: free, video + photos in one API, key shown on
the docs page when logged in, no pause notice found 2026-11-24.

## Setup (before this prompt)

1. Run `klipr/db/seed-asset-search.sql` in the Supabase SQL editor
   (project qexvqansnxsohgpxhhvh). It adds `mood_tags text[]` and
   `search_keywords text[]` to `base_clips` and backfills the 5
   proven base clips. Idempotent — safe to re-run.
2. Get a free Pixabay API key: create a free account at
   pixabay.com, log in, open https://pixabay.com/api/docs/ — your
   key is shown on that page while logged in. Put it in the
   Supabase / Lovable secrets as `PIXABAY_API_KEY`. NEVER paste
   the key into this chat, never hardcode it in the app, never
   ship it in client code. If there is no secret set, the Pixabay
   section must show "Pixabay key not set — add PIXABAY_API_KEY
   in secrets" and My Library search must still work.
   Note: full-resolution / original image URLs need separate
   "full API access" approval from Pixabay — v1 uses the standard
   sizes the API returns by default, do not request full access
   in this build.

## Step 0 — inspect first, do not guess (mandatory)

Before writing any search code, inspect what actually exists and
report it in your reply:
- Which Supabase tables/columns the app can already read for the
  Library / Media panel, and what the panel currently reads from
  (`assets`? `base_clips`? Supabase Storage directly?). List the
  exact column names you verified.
- The existing upload path: the exact `kind` and `category` values
  it already sends (from the live code, not from memory). Reuse
  those exact values when a Pixabay clip is added to a project.
  Do NOT invent a new kind/category value.
- Whether a Supabase Edge Function already exists in this project.
  If none exists, create one for Pixabay (Step 2) — do not call
  Pixabay from the browser.

If `assets` or `base_clips` does not exist in the live project,
say so and search only the sources that do exist. Do not create
duplicate library tables.

## What already exists (do not rebuild or break)

- Supabase integration is connected (project qexvqansnxsohgpxhhvh);
  saves go to Supabase for instant display, with a background save
  to the Contabo server. Keep that split exactly as it is.
- Manual editor with a timeline that already loads multiple images
  and videos. Timeline P0 is trim / split at playhead / drag
  reorder / playhead-preview sync — do not change it.
- Asset upload already works through the existing path: send raw
  base64 only (no data-URL prefix — the server's decoder is
  strict), kind `photo` or `video_clip`, category `source_video`,
  plain `.mp4` filename for video. (Verify these against the live
  code in Step 0; if the live code differs, the live code wins.)
- Auth/token handling stays as it is. Do not invent new Contabo
  server endpoints. Do not change the API base URL.
- The app reads Supabase as anon (token login, not Supabase Auth),
  so SELECT must stay open to anon + authenticated — an
  authenticated-only policy shows an empty library (same lesson
  as `video_templates` and `base_clips`).

## Feature — one search box, two sources

Add a search bar at the top of the manual editor's Library / Media
panel, above the timeline. Placeholder: "Describe the shot… e.g.
moody tattoo close-up". One box, results in two labelled groups,
My Library first, then Pixabay. Typing is words-only in v1 — no
search-by-image, no AI embedding, no pgvector (see Out of scope).

**1. Natural-language expansion (client-side, no AI call).**
Pixabay search is keyword search, and My Library search is tag
search — neither understands a sentence on its own. So expand the
typed sentence in the app before searching, with an explicit
synonym map kept in one file so it can be edited:
- moody / dark / cinematic → dark, low-key, dramatic, moody
- close-up / close up → detail, macro, tight, close-up
- wide → wide shot, establishing, landscape
- POV → first-person, hands, point of view
- slow / calm → slow motion, calm, peaceful
- energetic / hype → fast, energetic, dynamic
- night → night, dark, neon
- tattoo → tattoo, needle, ink, skin, artist working
Keep the user's original words AND the expanded words in the
query. Show the expanded keywords under the search box in small
text ("Searching: dark, close-up, tattoo…") so the user can see
why a result matched.

**2. My Library search.**
Search, in this order, the sources verified in Step 0:
- `base_clips`: `title`, `category`, `product_on_screen`,
  `product_note`, plus the new `mood_tags` and `search_keywords`
  (seeded by `seed-asset-search.sql`).
- `assets` (if the live table exists): `description`,
  `shot_tags`, `category`. If `assets` has no tag columns yet,
  add `mood_tags text[]` and `search_keywords text[]` to it the
  same way as `base_clips`, backfill only from values already in
  `description` / `shot_tags` / `category` — never invent tags
  for a clip you have not seen.
- Match on any expanded keyword, case-insensitive. Rank exact
  title/category matches first, then tag matches.
- Each result card: thumbnail, title, duration, width x height,
  source label "My Library". Tap to preview, tap/drag (use the
  existing add-to-timeline gesture) to drop it onto the timeline
  at the playhead, exactly like an existing library clip.

**3. Pixabay search (via Edge Function proxy — never from the browser).**
Create a Supabase Edge Function named `pixabay-search`. It reads
`PIXABAY_API_KEY` from secrets only, and calls the VERIFIED
Pixabay endpoints — use these exact paths:
- Video: `GET https://pixabay.com/api/videos/?key=<PIXABAY_API_KEY>&q=<expanded keywords>&per_page=15&page=1`
- Photos: `GET https://pixabay.com/api/?key=<PIXABAY_API_KEY>&q=<expanded keywords>&image_type=photo&orientation=vertical&per_page=15`
- Auth is a `key` QUERY PARAMETER, not a header. Do not send an
  Authorization header to Pixabay.
- IMPORTANT, verified from Pixabay docs 2026-11-24: `orientation`
  is an IMAGE-search parameter only. Do NOT send `orientation`
  on the video endpoint. For portrait video, filter in the app
  from the returned width/height (keep height > width first).
  Video params that DO exist: `q` (max 100 chars), `per_page`
  (3–200, default 20), `page`, `video_type` (all/film/animation),
  `category`, `min_width`, `min_height`, `safesearch`, `order`
  (popular/latest). Max 500 results per query.
- Pixabay limits: 100 requests per 60 seconds per key, 429 over
  that. Debounce the search box (wait until the user stops typing
  ~400ms) and CACHE identical queries for 24 hours (Pixabay
  requires 24-hour caching). On a 429, show "Pixabay limit reached
  — try again in a minute" and keep My Library results visible.
- The function returns a NORMALISED list only: pixabay id, page
  url, user/creator name, duration (video), width, height,
  thumbnail/preview url, and the mp4 links by size (video) or
  the webformat url (photo). Pick the file in the app: for video,
  prefer the largest mp4 whose height > width when Portrait is
  selected, otherwise the largest mp4. For photos, use the
  standard webformat size — do not request full-resolution URLs.
- The app calls ONLY the Edge Function, never `pixabay.com/api`
  directly. The API key must not appear in client code, logs,
  or error messages, and must not appear in a browser URL.

**4. Adding a Pixabay clip to a project.**
Tapping/dropping a Pixabay result downloads that mp4 (video) or
image through the EXISTING upload path (same kind/category values
verified in Step 0), so the clip becomes a normal library asset
on the timeline. This matches Pixabay's rule: download images
you use to your server first, do not permanently hotlink them;
videos may be embedded but Pixabay recommends storing them on
your server. Show a small "Downloading…" state, then the clip on
the timeline like any other clip. Store the Pixabay page url +
creator on the asset (in `description` or the tag fields verified
in Step 0) so credit survives.
- Attribution (Pixabay request): every Pixabay result card shows
  "via Pixabay" with a link to the Pixabay page, and the Library
  panel footer shows a "Stock via Pixabay" link to
  https://pixabay.com. Content is royalty-free under the Pixabay
  Content License, commercial use allowed, no attribution legally
  required — showing the source is what Pixabay asks for in
  return for free API use.

**5. Filters (small, next to the search box).**
Orientation: Portrait (default — Klipr is 9:16) / Landscape /
Any. Source: All / My Library / Pixabay. Media: Video / Photos.
Duration: Any / Under 10s / 10–30s. These filter the results
already returned; they do not add new API calls. Portrait for
video is a width/height filter in the app (see Step 3), not a
Pixabay video parameter.

## Out of scope for this prompt

- No Filmsupply, no paid stock, no per-clip purchase flow.
- No Pexels in v1 — key issuance is paused (2026-09-30, no
  reopening date). If Matt already holds a Pexels key, that is a
  separate later swap, not this build. Do not call Pexels here.
- No true vector / embedding search, no pgvector, no CLIP model,
  no search-by-image — v1 is keyword + tag expansion (Step 1).
  Those are a v2 step, after this search ships and gets used.
- No auto-tagging with AI on upload. Tags come from the seed +
  existing description/tags only.
- No changes to Auto render, Voicebox, posting, metrics, templates,
  or the timeline trim/split/reorder code. No new Contabo routes.
- No new text effects, transitions, filters, or audio tools.
- No Unsplash / Openverse / Coverr / Mixkit in v1 (see note below
  — they are photo-only, audio-only, or have no public API).

## Done when

- Typing "moody tattoo close-up" in the manual editor's Library
  panel returns My Library matches (tag/description match) AND
  Pixabay portrait videos, in two labelled groups, with the
  expanded keywords shown.
- Typing "catch and cook" returns the carp base clip from My
  Library first.
- Typing "dark cinematic city at night" returns Pixabay results
  (or a clear "Pixabay key not set" / "limit reached" message, with
  My Library results still shown).
- Every Pixabay card shows "via Pixabay" + a link, and the panel
  footer links Pixabay.
- Tapping a Pixabay result adds that mp4 to the timeline at the
  playhead through the existing upload path, and it plays in the
  preview like any other clip.
- No API key appears in client code, in a browser URL, or in any
  error shown to the user. No direct browser call to pixabay.com/api
  exists.
- Existing uploads, timeline, Supabase display, and background
  server save all still work exactly as before.
