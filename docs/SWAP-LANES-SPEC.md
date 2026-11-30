# Klipr Swap Lanes — build spec

**Status:** Spec — build started 2026-11-28 on Matt's go-ahead (coordinator). Written 2026-11-28.
**Direction (Matt, 2026-11-28):** make Klipr's features more defined. Three swap lanes
+ a Clipping lane in the Templates area, swap-first site format like Higgsfield / OpenArt, ACQR
tracking after the fact as the differentiator. Test on TikTok: clip.savage421
(ClipSavage) and @fattmatt444 (Matt's TikTok; his IG is @fattmatt.sr).

## 0. What already exists (verified in repo, 2026-11-28)

- **App checkout** `~/workspace/screenshot-to-spark-0408`, currently on branch
  `feature/contabo-ffmpeg-effects`. GitHub main HEAD `2562b78` — PRs #3–#8
  merged (Director script fix, chat-edit parser-v2, OpenRouter switch,
  Liquid Glass, neon tube, Train chat).
- **Character Swap engine, proven:** FLUX Video Edit
  (`black-forest-labs/flux-video-edit` via OpenRouter), **$0.03/s of output**,
  source clip geometry/duration/audio preserved, **15s input cap**
  (split + stitch for longer clips). Character is **text-described only** —
  the edit model takes **no image references**. Proven on 5s test
  (`klipr/character-swap/test/bodyswap-flux.mp4`) and on full Gracie Bestie
  clips. Full spec: `LOVABLE-PROMPT-character-swap.md`.
- **TikTok Shop Swap flow, designed but NOT built:** prompt
  `LOVABLE-PROMPT-tiktok-shop-swap.md` + seed `db/seed-shop-base-clips.sql`
  (5 clips). Shop link auto-fill is client-side `og_info` parsing (verified
  live Nov 18 — title + 800x800 image, no API call, no price in `og_info`).
  **Nothing of this flow exists in the app yet** — no Shop entry, no
  `og_info` parser, no `base_clips` read in app code (only reference is the
  Director b-roll source enum). The seed SQL was never confirmed run.
- **Base-clips library (seeded, 5 clips):** `carp-catch` (Maria Rossaless,
  ~2.1M views, 20.4s, product on screen: the fish), `gracie-top-reel`
  (Gracie Bestie, 6.7M views, 16.9s, pink phone), `gracie-street-pic`
  (18.0s, pink phone), `gracie-glizzy` (17.5s, food), `wap-stage`
  (12.2s, NO product on screen — Shop warning case). `storage_url` starts
  NULL on all five: files live on the VM, upload once through the app.
- **`/swap` worker: DOES NOT EXIST.** No `/swap` route in
  `klipr/app/server.py`, no swap job kind in `klipr/app/worker.py`
  (kinds today: vision analyze, render, `ffmpeg_effect`, `media_fetch`),
  no allowlist entry in `src/lib/klipr-allow.ts`, no price in
  `src/lib/credits/pricing.ts`. The Character Swap and Shop Swap prompts
  both assume it and specify a "being installed" fallback on 404.
  (`klipr/character-swap/prototype_swap.py` is an InsightFace face-swap
  prototype — local/GPU, NOT the FLUX `/swap` job. Do not confuse them.)
- **Templates today:** single flat list. `video_templates` table has **no
  lane/category column** (columns: slug, name, tagline, best_for,
  runtime_seconds, shot_count, aspect_ratio, template_body, placeholders,
  source_entry, source_entry_cost_usd, render_command, is_active).
  `src/lib/video-templates.ts` hardcodes
  `TEMPLATE_ORDER = ["studio-kinetic", "graphic-universe", "giant-reveal",
  "ugc-testimonial"]`. Templates page (`src/routes/templates.tsx`) renders
  one list, no tabs or sections. Templates are **generate-from-scratch**
  (Seedance shot prompts), a different job from swapping.
- **ACQR in Klipr: effectively zero.** The only mention in the app is the
  Studio placeholder (`src/routes/studio.index.tsx:78` — "Campaign
  performance will appear here once ACQR is connected"). No `acqr_events`
  table, no signup tagging, no dashboard read in Klipr code. The Nov 13
  ACQR audit (`~/workspace/fridgespy-growth/acqr-audit-2026-11-13.md`) is
  **FridgeSpy's repo, not Klipr's** — it is the reference for what "wired"
  looks like: signup paths carry `?acqr=`, but no activation event is ever
  written, the CRM dashboard never reads `acqr_events`, the demo flow
  overwrites the real campaign with hardcoded `DEMO-001`, and no RNKR/MRKTR
  handoff exists. See §7.
- **Metrics plumbing that DOES exist:** `external_posts` + `metric_snapshots`
  tables (views, likes, comments, shares, saves, reach, **follows**,
  profile_visits, avg_watch_time_sec, completion_rate, hours_since_post),
  `POST /external_posts` + `POST /metric_snapshots` already in the server
  and the app allowlist, post logging in `src/routes/post.tsx`. Viral-lane
  metrics are storable today; conversion attribution is not.
- **OpenRouter switch is merged** (main, PR #5). All AI lanes now run on
  OpenRouter, not Lovable's gateway. Note: repo `AGENTS.md` still says
  "Keep model calls on Lovable's gateway" — stale, Matt's go-ahead
  overrides; update that line with the merge.
- **Rules that bind this build** (repo `AGENTS.md`): DB schema changes go
  through Lovable — do NOT hand-edit `supabase/migrations/`. All Klipr
  calls go through authenticated proxy server functions
  (`src/lib/klipr.functions.ts`) + the `klipr-allow.ts` allowlist; new
  endpoints must be added there. Paid actions charge via
  `src/lib/credits/pricing.ts` (`charged()` / openHold-closeHold, refund on
  failure). Studio rule: "Performance data must live in a separate table
  when added" — never columns on `studio_creatives`.

## 1. The four lanes

All four live in the Templates area, separate from the general templates.
The three swap lanes run on the same engine (FLUX Video Edit via
OpenRouter, §5) and the same base-clips library. Clipping is a different
engine (moment detection + FFmpeg cuts, §1D). What differs is the **job,
the input, and what success means**.

### 1A. UGC lane — character swap into a proven video, to sell / convert

- **Input:** a TikTok / TikTok Shop link (the proven video) + a character.
- **Flow:** paste link → product auto-fills from `og_info` (title + image;
  manual title + photo fallback when `og_info` is missing) → pick a proven
  base clip (library in views order, or upload your own) → pick a character
  (saved characters first + free-text custom, no originality gate, never
  marketed for swapping in characters the user didn't create) → Swap →
  before/after preview → Keep (new non-destructive layer) / Discard → post
  card with copy-product-link + exact TikTok attach steps (TikTok attaches
  the Shop link, Klipr never does).
- **Edit prompt:** replace the person whole-body with the character (full
  lock description); keep everything else exactly — especially the
  product/object in their hands, framing, motion, timing, gestures,
  lighting, background, audio.
- **Shop rule (enforced as a warning, not a block):** clips with no product
  on screen (`product_on_screen` NULL, e.g. `wap-stage`) show "No product
  visible in this clip — TikTok Shop may reject the product link." The swap
  cannot invent a product.
- **Success = conversion:** views → Shop clicks → signups → activations →
  purchases, tracked via ACQR (§7). This is the lane the Shop Swap prompt
  already specifies in full — build from `LOVABLE-PROMPT-tiktok-shop-swap.md`,
  do not redesign it.

### 1B. Product Swap lane — swap the product, keep the person and scene

- **Input:** a video link (the proven video) + a product (from a Shop link
  or manual title + photo).
- **Flow:** same as UGC — paste link → pick base clip → pick product →
  Swap → preview → Keep / Discard → post card. The only difference is the
  edit target.
- **Edit prompt:** replace ONLY the product/object in the person's hands
  with the new product (text description: name, packaging, dominant color,
  label); keep the person, their motion, gestures, timing, framing,
  lighting, background, and audio exactly.
- **Known limitation (do not hide it):** FLUX takes no image references,
  so the product is text-described, not photo-referenced — same constraint
  as character swap. A product with a distinctive label/packaging needs a
  precise description; the preview is the judge, re-run is the remedy.
  Higgsfield Object Swap takes up to 30 reference images (§4) — that is
  the quality gap to close later, not in v1.
- **Success = conversion, same as UGC** (Shop clicks → signups →
  activations → purchases via ACQR). Product Swap is the lane for brands
  whose creator is already right but whose product needs to be in the shot.

### 1C. Viral lane — recreate a proven viral format, to gain followers/views

- **Input:** a proven viral clip (from the base-clips library or a link) +
  a character. No product, no Shop link, no sale.
- **Flow:** pick a proven format (Gracie Bestie street interaction,
  WAP stage, carp catch-and-cook, or any seeded base clip) → pick a
  character → Swap → preview → Keep / Discard → post. Same engine, same
  preview/save rules as UGC, minus the product card and post card.
- **Edit prompt:** same as UGC (whole-body character swap, keep everything
  else). The difference is intent, not mechanics: the format is the hook,
  the character is the new star.
- **Success = reach, NOT conversion:** views, follower growth (`follows`,
  `profile_visits`), shares, saves — recorded in `metric_snapshots`
  (already exists, §0). No signups, no purchases, no ACQR tag needed on
  these posts; the video's job is to grow the page so later UGC converts.
- **How it differs from UGC, in one line:** UGC swaps a character into a
  proven video to sell something; Viral recreates a proven viral format
  with your character to grow the audience. Same engine, same library,
  different goal, different metrics, no product anywhere in the flow.

### 1D. Clipping lane — long-form in, viral shorts out

- **Input:** a long-form video (upload, or a link via the existing
  `/media/fetch` path). This is the namesake feature — the name is Klipr.
- **Flow:** feed in the long-form → detect the most viral-worthy moments
  → cut each moment into a vertical 9:16 short → as many shorts as the
  source supports → each short lands in the library/editor as a normal
  clip → review / Keep / Discard per short.
- **Moment detection (open — see §9):** transcript + hook/energy scoring
  to find viral-worthy moments (hook in the first seconds, emotional
  peaks, punchy lines, topic shifts). No transcription pipeline is
  confirmed in the repo today — the detection step is the design gap in
  this lane. Do not invent one in the build; the build must name the
  actual path (on-device, server function, or Contabo) and verify it.
- **Cutting:** pure FFmpeg cuts on the Contabo worker once timestamps are
  chosen — no ML, same job pattern as the effects v1 jobs (§5). Shorts
  are vertical 9:16; length per short and max shorts per source are
  build-time decisions (see §9).
- **Success = reach:** shorts produced per long-form + views / follower
  growth per short, in `metric_snapshots` (already exists, §0). No
  product, no Shop link, no ACQR tag — the shorts' job is to grow the
  page, same as Viral, but the input is your own long-form instead of
  someone else's proven clip.
- **How it differs from Viral, in one line:** Viral recreates someone
  else's proven format with your character; Clipping mines your own
  long-form for its best moments. Same goal (reach), different source.

## 2. Templates area split

- **Sections on the Templates page** (one page, four sections — not four
  pages): **General** (existing 4, generate-from-scratch) · **Swap**
  (UGC + Product Swap) · **Viral** · **Clipping**. Swap, Viral, and
  Clipping sections sit together, apart from General.
- **Schema — new `swap_templates` table, NOT a column on
  `video_templates`.** Rationale: swap templates are not shot-prompt
  templates. A general template is `template_body` with `## SHOT` sections
  rendered by `parseTemplate()`; a swap template is a saved recipe —
  `lane` (`ugc` | `product` | `viral`), `base_clip_slug` (FK to
  `base_clips`), `edit_prompt_template`, `character_slot` (saved character
  id or free-text), `product_slot` (UGC/Product only), `thumbnail`,
  `is_active`. Reusing `video_templates` would force swap recipes into a
  shot-prompt shape they don't fit. Schema change goes through Lovable
  (AGENTS.md rule — no hand-edited migrations). Clipping is NOT a
  `swap_templates` row — a clipping recipe (moment criteria + short
  format) is a different shape; v1 needs no saved clipping templates,
  the flow is the feature. Define the shape only if saved clipping
  recipes get built later.
- **Base clips stay the shared library underneath all three lanes.**
  `base_clips` (seeded, §0) is the picker source for UGC, Product Swap,
  and Viral. Adding a base clip (upload your own proven video) adds it to
  all three lanes. Clips keep the `product_on_screen` field — Viral
  ignores it, UGC/Product Swap warn on NULL.
- **Naming collision to fix:** the general template `ugc-testimonial`
  ("UGC 8s vertical") vs the new UGC lane. Rename the general template to
  "UGC Testimonial (generated)" in display, or rename the lane
  "UGC Swap". Decide before build — do not ship two things both called
  "UGC" with no qualifier.
- **Swap templates are created by saving a successful swap** (Keep → "Save
  as template"), not authored by hand. First seed: one template per lane
  from the test plan (§8).

## 3. Swap-first site format (Higgsfield / OpenArt parallel)

- **Entry:** Create opens on the three lane cards (UGC / Product Swap /
  Viral), not on a blank editor. Each card: one-line job description +
  "Paste a link to start". General templates sit below the fold.
- **Per-lane flow is 4 steps, same skeleton:** paste link → pick base clip
  → pick character / product → Swap → preview → post. No prompt
  engineering exposed — presets (base clips + saved characters) do the
  job, matching how Higgsfield Genjutsu runs mostly off presets.
- **Higgsfield Genjutsu, verified Nov 2026 (web search):** two modes —
  Object Swap (replace the thing you point at, keep the rest of the
  footage) and Motion Transfer (keep only the motion, rebuild the scene).
  Source clip 4–30s, up to 30 reference images, up to 1080p. Video face
  swap 22–77 credits per 10s at 720p (~$1.10–$3.85); Recast (whole
  character) 33 credits (~$1.65) per 10s. Klipr's parallel: UGC/Viral =
  their Recast, Product Swap = their Object Swap, Motion Transfer has no
  Klipr equivalent (out of scope).
- **Klipr's edge, stated plainly on the page:** (1) cheaper per second —
  FLUX $0.03/s = **$0.30 per 10s** vs Higgsfield ~$1.10–$3.85 per 10s;
  (2) text-described characters — no reference photo needed; (3) **ACQR
  tracking after the fact** — Higgsfield ends at the download, Klipr
  follows the video through signup → activation → purchase (§7). Do not
  claim (3) until §7 is built — today it is a placeholder (Studio:
  "Campaign performance will appear here once ACQR is connected").
- **Guardrails (already the rule, keep them):** 18+ age gate on all swap
  lanes; invisible watermark + "AI-generated" metadata on every swapped
  export; never marketed for swapping in characters the user didn't create.
- **Export (DECIDED 2026-11-28, Matt): no scrubbing layer.** Do NOT build
  any export step whose purpose is hiding AI from TikTok/Meta/YouTube
  detection — detection is pixel-level, not metadata, so it wouldn't
  reliably work, and getting caught costs more (strikes, demonetization)
  than labeling. What IS in scope: a clean-metadata export — fresh FFmpeg
  re-encode, no source metadata or provenance tags carried over — plus the
  AI label on AI-edited content. That is the version that keeps the test
  accounts (clip.savage421, @fattmatt444) standing. The AI
  label/watermark is our own marking applied at export, not source
  metadata carried over.
- **OpenArt:** Matt's OpenArt prompts run through OpenRouter at ~half
  OpenArt's price; OpenArt is generation-first. Its exact swap flow was
  NOT verified for this spec — treat OpenArt as the generation reference
  only, Higgsfield as the swap-format reference.

## 4. Engine & costs

- **Engine (all three lanes):** FLUX Video Edit via OpenRouter, model
  `black-forest-labs/flux-video-edit`. Input: source video at an HTTPS URL
  + text edit prompt. Output preserves source geometry, duration, audio.
  **15s input cap** — worker splits longer clips into ≤15s chunks and
  stitches (already the Character Swap design; the app shows one progress
  bar for the whole job).
- **Cost:** **$0.03/s of output.** 15s swap = $0.45. 20s video (2 chunks)
  ≈ $0.60. Compare: generate-from-scratch ~$4–6 per video (Seedance
  ~$0.23/s); Higgsfield Recast ~$1.65 per 10s.
- **Credit price in Klipr: NOT SET — Matt to approve.** `pricing.ts` has
  no swap entries. Anchors: `ai_transition` 15, `studio_scene_video` 15,
  `auto_render` 20, `ffmpeg_effect` 5 (guess, unapproved). **Proposal:**
  15 credits per swap (up to 15s), +5 per extra chunk — same band as a
  scene video. Matt approves or changes before build. Async-job charging
  follows the existing pattern (openHold at start, closeHold on terminal
  status, refund on failure).
- **OpenRouter balance note:** $13.10 on Nov 27, $20 top-up recommended
  before video testing. Swap testing (§8) at ~$0.45–$0.60 per video is
  cheap, but the top-up still stands.

## 5. The /swap worker deployment gap (build blocker #1)

Nothing in this spec works until `/swap` is live on the Contabo VPS.

- **Server (Termius job):** add a `swap` job kind to `klipr/app/worker.py`
  (same async pattern as `/speak/jobs` and `ffmpeg_effect`: host the
  source at a signed HTTPS URL → submit FLUX edit → poll → download →
  save). Add the `POST /effects/render`-style route in `klipr/app/server.py`
  (one endpoint, `POST /swap`, payload `{ kind: "character" | "product",
  lane: "ugc" | "product" | "viral", source_url | asset_id, character |
  product, edit_prompt }` — Viral uses `kind: "character"` with
  `lane: "viral"`; it is not a separate engine call). Restart BOTH
  `klipr-api` and `klipr-worker` after any `.env` change; 2 failed taps =
  30-min fail2ban ban.
- **Deploy runbook:** bundle → Termius SFTP to `/root` → extract → verify
  → restart → live-call test. The FFmpeg effects bundle **failed to land
  Nov 27** (tar failed, nothing extracted, API/worker still on old code,
  health ok) — follow the same runbook and verify with a real `/swap`
  call, not just a health check.
- **App (Lovable prompt):** add `POST /swap` (and `GET /jobs` polling) to
  `src/lib/klipr-allow.ts` + a proxy server function; add the credit price
  to `src/lib/credits/pricing.ts`; keep the "Character Swap is being
  installed — check back soon" fallback while `/swap` answers 404.
- **Base-video sourcing — DECIDED 2026-11-28 (Matt): third-party base clips ARE the model.** The swap flow is a separate import path: paste a third-party link as a base clip. Do NOT gate it behind `/media/fetch`'s own-content attestation — that attestation stays as-is for `/media/fetch`'s own flow only. The worker downloads the linked video directly. The swap itself is the transformation: replacing the person/product whole-body is a real edit, stronger than the sticker/emoji example Matt cited (Ms Rachel: people redo her actual videos, add a sticker, pull ~125k views day one). AI-generated/edited content gets the AI label. Known platform risks stay front and center: Meta unoriginal-content crackdown (one flag can mean 90-day demonetization) and TikTok strikes.

## 6. ACQR loop — the work that makes the tracking claim real

Today Klipr has no ACQR loop at all (§0). The FridgeSpy audit is the
reference model, not a Klipr status. Build order:

1. **Tag taxonomy (Klipr side):** every swap post gets a tag at Keep time:
   `?acqr=<lane>-<video-slug>-<page>` (e.g. `acqr=ugc-budder-jar-01-clip Savage` —
   exact format TBD in build, but fixed before the first test post).
   The tag is stored on the `external_posts` row with the post (add an
   `acqr_tag` field via Lovable) and shown on the post card so Matt can
   copy it into the bio / Shop context.
2. **Signup capture (destination side):** the destination product
   (FridgeSpy, Budder Buddy, Blue Dream Budder, Squid Ink) must carry the
   tag from the link into the user record at signup. FridgeSpy already
   does this on all three signup paths (audit-verified) — reuse that
   pattern; other destinations unverified.
3. **Activation events (destination side — the missing piece):** write one
   `acqr_events` row per activation: first item, first recipe, first Cook
   With Me session, Daily Driver use, trial start (FridgeSpy's missing
   list, from the audit). No activation event is written anywhere today.
   Free users need an attribution row too — per the audit brief, free
   users have none today.
4. **Dashboard read:** Studio's placeholder becomes a real performance
   view reading `acqr_events` + `metric_snapshots`. Per the Studio rule,
   performance data lives in a **separate table** — do not bolt columns
   onto `studio_creatives`. The FridgeSpy CRM dashboard never reads
   `acqr_events` at all today; same gap must not be repeated in Klipr.
5. **Do not claim it until 1–4 are live.** Until then the site copy says
   tracking is coming, not that it works. The Nov 27 alignment note
   stands: the loop isn't fully wired, so the tracking claim is empty
   until this section is built.

## 7. Test plan — TikTok: clip.savage421 + @fattmatt444

**Pages:** ClipSavage TikTok **clip.savage421** (viral-clips account;
reference bar: Bernie Mac clip, 147,100 plays verified) and Matt's
TikTok **@fattmatt444** (IG is @fattmatt.sr — TikTok never changed).
**Unverified:** the older account map also lists Matt Faxon TikTok as
"mattfaxon" — confirm @fattmatt444 is the posting handle before the
first test goes out.

**Phase 0 — engine check (before any post):** deploy `/swap` (§5), then
one live in-app swap per lane: UGC (Gracie clip + a character),
Product Swap (a clip where the person holds something + Blue Dream
Budder), Viral (WAP or carp clip + Fatt Matt / Alina). Verify preview
quality, watermark + AI label, Keep/Discard. Cost ≈ $1.50 total.

**Phase 1 — first posts (6 videos: 3 lanes × 2 pages):**

| Lane | clip.savage421 | @fattmatt444 | Measure |
| --- | --- | --- | --- |
| Viral | Gracie street clip, Alina or Fatt Matt | WAP or carp clip, Fatt Matt | views, follows, profile_visits, shares, saves |
| UGC | proven clip + character + Shop link attached in TikTok | proven clip + character + Shop link attached in TikTok | views + Shop clicks (TikTok Shop analytics, manual) + signups via ACQR tag |
| Product Swap | clip holding a product → Blue Dream Budder jar | clip holding a product → Blue Dream Budder jar | views + Shop clicks + signups via ACQR tag |

- **Page split rationale (proposal):** clip.savage421 leads on Viral —
  it is the viral-clips account. @fattmatt444 leads on UGC/Product Swap —
  it is Matt's personal brand page. Both pages run all three lanes in
  Phase 1 so the comparison is real; lean into the split from Phase 2
  based on what the numbers say.
- **Logging:** every post gets an `external_posts` row (link, platform,
  lane, ACQR tag) at post time via the existing post flow. Metric
  snapshots at **24h / 72h / 7d** per post (views, follows,
  profile_visits, shares, saves, completion) — manual entry through the
  existing `metric_snapshots` flow until/unless automated.
- **Pass bars (proposal, Matt sets final):** Viral — beat the page's
  recent median views (clip.savage421 bar: 147k Bernie Mac clip is the
  ceiling, not the bar; use the page's median of the last 10 posts).
  UGC / Product Swap — at least 1 ACQR-tagged signup per video once the
  loop (§6) is live; before the loop is live, judge on views + Shop
  clicks only and say so.
- **What kills a lane:** two consecutive videos under the page median
  with no Shop clicks / follows → pause that lane on that page, keep the
  other.

## 8. Build order (phased — each phase its own go-ahead)

1. **Deploy `/swap`** (§5) + live-call test. No app work lands before
   the engine answers.
2. **UGC lane** — build from `LOVABLE-PROMPT-tiktok-shop-swap.md`
   (already written, never pasted into Lovable). Includes base-clips
   picker + `og_info` parser + character picker + preview/save + post card.
3. **Product Swap lane** — same flow, product edit prompt, product picker.
   Shares the `/swap` endpoint (`kind: "product"`).
4. **Viral lane** — same engine, no product card, reach metrics only.
5. **Clipping lane** (§1D) — long-form in → moment detection → FFmpeg
   cuts on Contabo → shorts in the library. Detection path is the open
   design gap (§9) — resolve it before this phase starts, not during.
6. **Templates split** (§2) — `swap_templates` table via Lovable + four
   sections on the Templates page + rename the `ugc-testimonial`
   collision.
7. **ACQR loop** (§6) — tags → activation events → dashboard. Can run in
   parallel with 2–5, but nothing may claim tracking until it is live.
8. **Test plan** (§7) — Phase 0 engine check, then Phase 1 posts, plus
   one long-form clipping batch.

## 9. Open questions for Matt (decide before build)

1. **Base-clip rights — DECIDED 2026-11-28 (Matt):** third-party base clips ARE the model. Swap and link-recreation videos are NOT based on our own content. Platform rules want original content, but repurposing other content is what people do every day and make a killing off it — even adding an emoji or sticker makes it original. His example: Ms Rachel — people redo her actual videos, add a sticker, ~125k views day one. Build implication: swap base-clip import is a SEPARATE path from `/media/fetch`'s own-content attestation (do not gate it behind the attestation). The swap itself is the transformation — a whole-body person/product replacement is a real edit, stronger than the sticker example — and AI-edited content gets the AI label. Platform risk stays real (Meta unoriginal-content crackdown, TikTok strikes), so swaps must genuinely transform, not re-upload.
2. **Product on TikTok Shop?** Product Swap / UGC assume a TikTok Shop
   product link exists (Blue Dream Budder or other). Is Blue Dream
   Budder on TikTok Shop, or is the first Shop test a different product?
3. **Credit price:** 15 credits per swap + 5 per extra chunk (§4) — approve
   or set your own number.
4. **Handle check:** confirm @fattmatt444 is the posting handle for the
   tests (older map also lists "mattfaxon").
5. **Characters for the test:** which character(s) for each lane — Fatt
   Matt, Alina Noire, or both? Alina keeps the 18+ gate front and center.
6. **UGC naming:** rename the general `ugc-testimonial` template or the
   UGC lane (§2)?
7. **Viral lane scope:** recreate proven formats only, or also
   original-format viral attempts with the same engine? Spec assumes
   proven-format recreations only.
8. **Clipping detection:** what transcribes the long-form and scores the
   moments — and where does it run (on-device, server function, or
   Contabo)? Also: short length and max shorts per source — fixed
   (e.g. 30–60s, up to 10) or let the source decide?

## 10. Unverified — flag, don't assume

- OpenArt's exact swap flow (cited only as generation reference; not
  verified).
- Whether the `base_clips` seed SQL was ever run in Supabase (prompt says
  run before pasting; no confirmation on file).
- Whether the 5 seed clip files were ever uploaded (all start with
  `storage_url` NULL).
- Whether Blue Dream Budder (or any Matt product) has a live TikTok Shop
  listing with a shareable link.
- Free-user attribution rows on the destination side (per the audit
  brief; not verified in code here).
- Higgsfield prices are from public guides checked Nov 2026 and may have
  changed; verify on higgsfield.ai before quoting them on the site.
- TikTok Shop's "real product on screen" rule is per the Shop prompt's
  research, not re-verified for this spec.

## Sources (files read for this spec)

- `~/workspace/klipr/docs/LOVABLE-PROMPT-tiktok-shop-swap.md`
- `~/workspace/klipr/docs/LOVABLE-PROMPT-character-swap.md`
- `~/workspace/klipr/db/seed-shop-base-clips.sql`
- `~/workspace/klipr/db/seed-video-templates.sql`
- `~/workspace/fridgespy-growth/acqr-audit-2026-11-13.md`
- `~/workspace/screenshot-to-spark-0408/src/lib/video-templates.ts`
- `~/workspace/screenshot-to-spark-0408/src/routes/templates.tsx`
- `~/workspace/screenshot-to-spark-0408/src/lib/klipr-allow.ts`
- `~/workspace/screenshot-to-spark-0408/src/lib/credits/pricing.ts`
- `~/workspace/screenshot-to-spark-0408/src/lib/studio-store.ts`
- `~/workspace/screenshot-to-spark-0408/src/routes/studio.index.tsx`
- `~/workspace/screenshot-to-spark-0408/src/routes/post.tsx`
- `~/workspace/screenshot-to-spark-0408/AGENTS.md`
- `~/workspace/klipr/app/server.py`, `~/workspace/klipr/app/worker.py`
  (route + job-kind grep)
- Web search: Higgsfield Genjutsu Object Swap / Motion Transfer, pricing
  Nov 2026 (higgsfield.ai, geo.higgsfield.ai, imagesart.ai).
