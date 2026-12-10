# Lovable prompt — Klipr: natural-language asset search + Pexels stock, in the manual editor

Paste this into Lovable as-is. It adds ONE search box to the manual
editor's Library / Media panel that searches two sources together:
(1) Matt's own library, and (2) free Pexels stock video. No
Filmsupply — Filmsupply is $109–$219+ per clip with no public API,
and Matt explicitly does not want it. Pexels is free, and the idea
is Filmsupply-style search ("describe the shot in words"), not
Filmsupply footage.

## Setup (before this prompt)

1. Run `klipr/db/seed-asset-search.sql` in the Supabase SQL editor
   (project qexvqansnxsohgpxhhvh). It adds `mood_tags text[]` and
   `search_keywords text[]` to `base_clips` and backfills the 5
   proven base clips. Idempotent — safe to re-run.
2. Get a free Pexels API key at https://www.pexels.com/api/ (free
   account, instant key). Put it in the Supabase / Lovable secrets
   as `PEXELS_API_KEY`. NEVER paste the key into this chat, never
   hardcode it in the app, never ship it in client code. If there
   is no secret set, the Pexels section must show "Pexels key not
   set — add PEXELS_API_KEY in secrets" and My Library search must
   still work.

## Step 0 — inspect first, do not guess (mandatory)

Before writing any search code, inspect what actually exists and
report it in your reply:
- Which Supabase tables/columns the app can already read for the
  Library / Media panel, and what the panel currently reads from
  (`assets`? `base_clips`? Supabase Storage directly?). List the
  exact column names you verified.
- The existing upload path: the exact `kind` and `category` values
  it already sends (from the live code, not from memory). Reuse
  those exact values when a Pexels clip is added to a project.
  Do NOT invent a new kind/category value.
- Whether a Supabase Edge Function already exists in this project.
  If none exists, create one for Pexels (Step 2) — do not call
  Pexels from the browser.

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
My Library first, then Pexels. Typing is words-only in v1 — no
search-by-image, no AI embedding, no pgvector (see Out of scope).

**1. Natural-language expansion (client-side, no AI call).**
Pexels search is keyword search, and My Library search is tag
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

**3. Pexels search (via Edge Function proxy — never from the browser).**
Create a Supabase Edge Function named `pexels-search`. It reads
`PEXELS_API_KEY` from secrets only, and calls the VERIFIED Pexels
endpoint — use this exact path, the old `/videos/` path is
deprecated:
- `GET https://api.pexels.com/v1/videos/search?query=<expanded keywords>&orientation=portrait&per_page=15`
- Header: `Authorization: <PEXELS_API_KEY>`
- Also support `GET https://api.pexels.com/v1/search` for photos
  with the same auth, for later — v1 is video only.
- Pexels limits: 200 requests/hour, 20,000/month. Debounce the
  search box (wait until the user stops typing ~400ms) and cache
  identical queries in the session so one search does not burn
  the quota. On a 429, show "Pexels limit reached — try again
  later" and keep My Library results visible.
- The function returns a NORMALISED list only: pexels id, page
  url, photographer name + photographer url, duration, width,
  height, thumbnail image url, and the mp4 `video_files` list.
  Pick the file in the app: prefer an hd mp4 whose height is
  portrait (height > width) when orientation=portrait was asked
  for, otherwise the hd mp4 closest to 1080p. Never pick the hls
  (.m3u8) file.
- The app calls ONLY the Edge Function, never `api.pexels.com`
  directly. The API key must not appear in client code, logs,
  or error messages.

**4. Adding a Pexels clip to a project.**
Tapping/dropping a Pexels result downloads that mp4 through the
EXISTING upload path (same kind/category values verified in
Step 0), so the clip becomes a normal library asset on the
timeline. Show a small "Downloading…" state, then the clip on
the timeline like any other clip. Store the Pexels page url +
photographer on the asset (in `description` or the tag fields
verified in Step 0) so credit survives.
- Attribution (Pexels requirement): every Pexels result card
  shows "Video by {photographer} on Pexels" with a link to the
  Pexels page, and the Library panel footer shows a "Videos
  provided by Pexels" link to https://www.pexels.com.

**5. Filters (small, next to the search box).**
Orientation: Portrait (default — Klipr is 9:16) / Landscape /
Any. Source: All / My Library / Pexels. Duration: Any / Under
10s / 10–30s. These filter the results already returned; they do
not add new API calls.

## Out of scope for this prompt

- No Filmsupply, no paid stock, no per-clip purchase flow.
- No true vector / embedding search, no pgvector, no CLIP model,
  no search-by-image — v1 is keyword + tag expansion (Step 1).
  Those are a v2 step, after this search ships and gets used.
- No auto-tagging with AI on upload. Tags come from the seed +
  existing description/tags only.
- No changes to Auto render, Voicebox, posting, metrics, templates,
  or the timeline trim/split/reorder code. No new Contabo routes.
- No new text effects, transitions, filters, or audio tools.

## Done when

- Typing "moody tattoo close-up" in the manual editor's Library
  panel returns My Library matches (tag/description match) AND
  Pexels portrait videos, in two labelled groups, with the
  expanded keywords shown.
- Typing "catch and cook" returns the carp base clip from My
  Library first.
- Typing "dark cinematic city at night" returns Pexels results
  (or a clear "Pexels key not set" / "limit reached" message, with
  My Library results still shown).
- Every Pexels card shows the photographer credit + Pexels link,
  and the panel footer links Pexels.
- Tapping a Pexels result adds that mp4 to the timeline at the
  playhead through the existing upload path, and it plays in the
  preview like any other clip.
- No API key appears in client code or in any error shown to the
  user. No direct browser call to api.pexels.com exists.
- Existing uploads, timeline, Supabase display, and background
  server save all still work exactly as before.
