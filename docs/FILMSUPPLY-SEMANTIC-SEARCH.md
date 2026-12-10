# Filmsupply semantic search — Klipr manual-editor fit

Source: Filmsupply Facebook reel, posted 2026-09-28
- https://facebook.com/reel/925699526930999/
- Caption: "With Filmsupply's updated search, you can describe the scene naturally to find more relevant footage on Filmsupply, faster. Create your free account to try it now."
- Transcript (summary): searching for footage used to feel like a roll of the dice. The rebuilt search uses thousands of data points and "actually understands mood, emotion, composition, aesthetics, and even concepts." Be specific when details matter, or general/conceptual when it's a concept. "You shouldn't have to understand how to use search. It should understand you."
- Related Filmsupply feature, July 2026: search by reference image or video clip — drag an image/clip in, get visually similar licensed footage. Same idea, image-in instead of words-in.

## What Filmsupply actually is

A rights-managed cinematic stock-footage library from real filmmakers.
Not a free library, not an editing effect. Per-clip licensing:
web/social from ~$219/clip, internal use from ~$109/clip (other
listings cite $199/clip). No documented public API for embedding
its search/catalogue inside another app.

## Verdict

- Filmsupply itself into Klipr: NO. Wrong price, wrong licence,
  no public API, and it would break Klipr's creator economics
  ($200+ per b-roll clip for a tattoo / TikTok / FridgeSpy reel).
- The IDEA behind it — describe the shot in plain words, get
  clips back by mood / emotion / composition / concept — YES,
  very implementable, and it fits the manual editor better than
  most effects do. It solves a real pain in Klipr: finding the
  right clip in your own library / base clips / stock without
  guessing keywords.

## Where it would live in the manual editor

Manual editor today: on-device Canvas + MediaRecorder, no FFmpeg,
no server; uploads go to Supabase Storage; timeline P0 is
trim / split at playhead / drag reorder / playhead-preview sync.
A search panel is a Library-tab addition, not a timeline rewrite:

- Search bar in the Media / Library panel, above the timeline.
- Type a sentence: "moody tattoo close-up, dark, needle detail"
  or "a shot that feels like my mind expanding".
- Results as thumbnails, tap to preview, tap/drag to drop onto
  the timeline at the playhead.
- Filters that matter for Klipr: orientation (9:16 portrait
  first), duration, mood, shot type (wide / medium / POV /
  detail — matches E-004), brand.
- "More like this" on any clip already on the timeline, and
  "search by image/clip": drop a still or a clip in, find
  similar ones. That is Filmsupply's second feature, same engine.

## Three lanes, ranked

### Lane 1 — Semantic search over YOUR OWN library (best fit, ~$0)
Search Matt's uploads, brand libraries, base clips (TikTok Shop
swap seed: 5 clips), and video templates — not the internet.
- On upload / import, auto-caption each clip: vision model
  writes mood + emotion + composition + subject + shot-type tags.
- Store a CLIP embedding per clip (or per keyframe) in Supabase
  pgvector; query embedding = the typed sentence.
- Returns own footage first. No licensing problem, no per-clip
  cost, works offline-ish once indexed. This is the lane that
  makes Klipr feel like Filmsupply without paying Filmsupply.
- Effort: medium. Needs an indexing step (Supabase Edge Function
  or Contabo worker on upload) + a pgvector table + the search UI.
  No timeline changes.

### Lane 2 — Free stock inside the editor via Pexels (closest Filmsupply-like experience, $0)
Pexels API: free, 200 requests/hour, free for commercial +
personal use, no attribution required. Klipr demos already use
Pexels clips (E-013 Times Square, E-014 cocktail, E-015 forest).
- Search bar calls Pexels video search, results drop straight
  onto the timeline.
- Add the semantic layer on top: take the user's sentence,
  expand it to Pexels keywords + re-rank results by mood tags,
  or embed Pexels thumbnails and rank by CLIP similarity.
- Key constraint: the Pexels API key must NOT ship in the
  Lovable client. It needs a Supabase Edge Function proxy
  (key in server env, client calls the function).
- Pixabay is a second free source with the same pattern.
- Risk to note: heavy stock b-roll in a reel can read as
  unoriginal to Meta/TikTok monetisation — same gate as the
  Character Swap lane. Stock is a spice (establishing / detail /
  b-roll), not the whole reel.

### Lane 3 — Filmsupply direct (do not build)
No public API found, invite-only collection in places, $109–$219+
per clip. Even if a partnership existed, every search result
would be a purchase decision. Park this unless a brand client
explicitly asks for licensed cinematic footage and pays for it.

## Recommended order

1. Lane 1 first — own-library semantic search. It makes every
   clip Matt already has findable, including the base clips and
   templates, and it is the differentiator (CapCut does not do
   this over your own library this way).
2. Lane 2 second — Pexels panel, behind the same search box,
   clearly labelled "Stock (free, Pexels)".
3. Lane 3 — never, unless a paying client asks.

## Decisions (Matt, 2026-11-24)

- BOTH lanes, one search box: own asset library + Pexels.
  No Filmsupply — idea only.
- Words-only v1, no search-by-image, no embeddings/pgvector yet.
  P0 is keyword + tag expansion (synonym map in the app).
- Backfill first: the 5 base clips (seed-asset-search.sql).
- Lovable prompt first written 2026-11-24 for Pexels:
  `klipr/docs/LOVABLE-PROMPT-asset-search-pexels.md` — SUPERSEDED
  same day, Pexels paused new key issuance 2026-09-30, no
  reopening date.
- Current prompt 2026-11-24 (Pixabay swap):
  `klipr/docs/LOVABLE-PROMPT-asset-search-pixabay.md`
  Seed: `klipr/db/seed-asset-search.sql`
  Pixabay endpoint VERIFIED from Pixabay docs 2026-11-24:
  `GET https://pixabay.com/api/videos/?key=<key>&q=...`
  (auth = key query param, NOT a header; `orientation` is
  image-search only — filter portrait video by width/height
  in the app), 100 req/60s, 24h caching required, royalty-free
  Content License, show source on results. Key goes in
  Supabase/Lovable secrets as `PIXABAY_API_KEY` — Matt still
  needs to get the free key at pixabay.com/api/docs/ (shown on
  page when logged in, no pause notice found).
- Status 2026-11-24 (Matt): Pixabay is in Klipr now, inside
  Create > Manual editing mode. Not independently verified —
  Lovable connector was not_connected that day.
