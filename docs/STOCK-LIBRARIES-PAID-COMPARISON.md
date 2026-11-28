# Stock libraries for Klipr — paid / reliable options (researched 2026-11-24)

Question from Matt: is there a better library than Pixabay, even paid,
to make Klipr's stock library very reliable?

## What "reliable" means here

- API stays up, keys are actually issued, search works
- High-quality, curated clips, 4K + 9:16 portrait coverage
- Licensing is clear for social / commercial / client work, with
  indemnification, and no per-clip surprise
- It can legally be searched INSIDE Klipr by Klipr users — not just
  downloaded by Matt personally

That last point splits the market in two, and it is the trap:
a personal subscription does NOT give API rights to resurface
that library inside Klipr for other users.

## 1. Personal subscriptions (best quality for Matt himself — NO public API)

These are the best libraries to pull clips from by hand and upload
into Klipr's own curated library (Lane 1). They do NOT embed as an
in-app search API on a self-serve plan.

### Artgrid — best quality / curation
- Footage-only, curated, story-driven. Creator $29.99/mo billed
  annually ($359.90/yr) = unlimited 4K–8K ProRes/DNxHR; Junior
  $19.99/mo ($239.90/yr) HD only; Pro $49.92/mo ($599/yr) adds
  RAW/LOG. 100 clips/day cap.
- Universal licence on anything used while subscribed never expires.
- No public API found. Use: Matt downloads, uploads to Klipr.

### Storyblocks — best flat-rate value
- Essentials $21/mo billed annually ($252/yr), Unlimited All Access
  $30/mo ($360/yr) adds music + SFX, Small Business $40/mo.
  Unlimited downloads, 6M+ human-made assets.
- API access is Business tier only — quote-only, contact sales.
  Self-serve plans have no API.
- Watch the licence boundary: individual plans vs client work.

## 2. Platform APIs (built to embed in an app — enterprise pricing)

### Shutterstock API — the realistic platform pick
- Official REST API, 10,000+ integrations, SDKs (JS/Python/PHP).
  Search photos/video/editorial, filters incl. orientation/length.
- Plans (from developer portal): Free Test Account — 3M images,
  0 videos, 100/hr; Unlimited — contact sales, 100M images,
  4M videos, 100K music, 1000/min; Pay Per Use — contact sales,
  370M images, 20M videos.
- Free API product can search/view but NOT license/download.
  Paid API subscription is separate from a shutterstock.com
  subscription. No published price for the API plans — sales quote.
- Verdict: most mature embeddable API. Cost is the unknown until
  a sales call, and per-licence costs would need to pass through
  to Klipr users somehow.

### Adobe Stock API — high quality, gated
- API only open to Stock for Enterprise customers and Adobe
  Affiliates at this time; others must apply. API use itself is
  free, charges apply when you license.
- Consumer plans: $29.99/mo (billed annually) for 1 video/mo up
  to $199.99/mo; a 40-credit pack ($359.99) buys ~5 HD videos.
  That is ~$72/video — expensive per clip for social reels.
- Verdict: great library, wrong gate + wrong per-clip economics
  for Klipr right now.

### Getty Images API — premium, editorial/archival
- API v3, OAuth, search + download, but no self-serve sign-up.
  Access needs a Getty agreement + credentials from a rep.
- Pricing: $130–$499 per download, subscriptions ~$145/mo
  Editorial / $195/mo Creative (annual).
- Verdict: best for news/editorial/archival, worst value for
  tattoo / TikTok b-roll. Skip.

### Pond5 API — huge, expensive to embed
- Developer API exists, advanced filters (resolution, FPS, aerial,
  greenscreen, loopable, etc.).
- Custom API pricing requires a $30,000 annual commitment, videos
  $33–$41 each in that deal. Footage Plus subscription is $199/mo
  for 10 downloads, covering only ~4.2M of 30M+ videos.
- Verdict: superb place to buy one perfect clip, terrible as
  Klipr's always-on library.

### Filmsupply — already parked
- $109–$219+/clip, no public API. Cinematic quality, wrong
  economics for Klipr.

## 3. Free (current baseline)

- Pixabay: in Klipr now (Create > Manual editing mode, 2026-11-24).
  Free, video + photos, 100 req/60s, royalty-free, mixed quality,
  keyword search only, no semantic search, 500 results/query cap.
- Pexels: same quality tier, but new key issuance paused
  2026-09-30, no reopening date. Existing keys still work.
- Unsplash: photos only, no video. Openverse: images + audio only.

## Recommendation (2026-11-24, no purchase made)

Keep Pixabay + own library as the in-app search now — it is free,
working, and in Create > Manual editing mode.

If Matt wants a reliability/quality jump without an enterprise deal,
the practical move is NOT a new API, it is a curated pool:
subscribe personally to Artgrid Creator ($360/yr) or Storyblocks
All Access ($360/yr), download the best clips by hand, and upload
them into Klipr's own library. Users then search a small, high-
quality, fully licensed curated library (Lane 1), with no per-clip
cost, no API gate, and no enterprise sales call.

Only pursue Shutterstock API when Klipr has paying users / a
business case to take to sales — that is the point where an
embeddable platform API makes sense, and the per-licence cost
can be charged through.

No paid library was bought or signed up for on 2026-11-24.
