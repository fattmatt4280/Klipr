# Swap + Clipping lanes — Contabo server v1

**Branch:** `feature/swap-clip-worker` (from `feature/contabo-ffmpeg-effects`).
**Spec:** `docs/SWAP-LANES-SPEC.md` §5 (the `/swap` worker deployment gap).
**Status:** Built + unit-tested locally, NOT deployed. Deploy is Matt's Termius job —
see `DEPLOY-RUNBOOK.md` (bundle root). **$0 spent: no live OpenRouter call was made.**

## What this is

Server side of the three swap lanes (UGC / Product Swap / Viral — one engine)
plus the Clipping lane. One deploy lands effects v1 + swap + clip together
(the Nov 27 effects bundle never extracted, so this bundle re-ships it).

## Endpoints

All Step 6 style: **user token only** (admin token rejected with 403),
`Authorization: Bearer <user token>`. Enqueue-only — the worker does the work.
Poll `GET /jobs` for status; the worker merges the result into the job payload.

### POST /swap — 201 / 400 / 401 / 403

Submit a FLUX Video Edit swap job.

Request JSON:

```json
{
  "brand_id": "<uuid>",
  "kind": "character",
  "lane": "ugc",
  "asset_id": "<uuid>",
  "character": "Fatt Matt, tattoo artist, black cap, ..."
}
```

| Field | Required | Notes |
| --- | --- | --- |
| `brand_id` | yes | Must belong to the token user |
| `kind` | yes | `"character"` or `"product"` |
| `lane` | yes | `"ugc"`, `"product"`, or `"viral"`. Viral is `kind: "character"` + `lane: "viral"` — not a separate engine call |
| `asset_id` | one of | Library video_clip asset, active, same brand |
| `source_url` | one of | Direct video-file URL, OR a pasted TikTok / Instagram / YouTube link |
| `character` | kind=character | Free text (saved character lock description, or custom) |
| `product` | kind=product | Free text (name, packaging, dominant color, label) |
| `edit_prompt` | no | Overrides the built prompt (max 2000 chars) |

Response 201:

```json
{"job_id": "<uuid>", "status": "queued", "kind": "character", "lane": "ugc", "project_id": "<uuid>"}
```

Job result (merged into the job payload on completion):

```json
{"render_id": "<uuid>", "project_id": "<uuid>", "kind": "character", "lane": "ugc",
 "file_path": "<storage rel path>", "asset_id": "<uuid>", "duration_sec": 15.0,
 "chunks": 1, "source_asset_id": "<uuid>"}
```

Download the finished MP4 via the existing `GET /renders/<render_id>/file`.

### POST /clip — 201 / 400 / 401 / 403

Cut moments from a long-form source into vertical 9:16 shorts.

Request JSON:

```json
{
  "brand_id": "<uuid>",
  "asset_id": "<uuid>",
  "moments": [{"start": 42, "end": 88}, {"start": 300, "end": 345}]
}
```

| Field | Required | Notes |
| --- | --- | --- |
| `brand_id` | yes | Must belong to the token user |
| `asset_id` | one of | Library video_clip asset, active, same brand |
| `source_url` | one of | Direct video-file URL only (link import for clipping goes through `/media/fetch`) |
| `moments` | yes | 1–10 moments, each 5–90s, `end > start`, no overlaps, sorted by the worker |

Response 201:

```json
{"job_id": "<uuid>", "status": "queued", "project_id": "<uuid>", "shorts": 2}
```

Job result (merged into the job payload on completion):

```json
{"project_id": "<uuid>", "source_asset_id": "<uuid>", "source_url": null,
 "source_duration_sec": 612.4, "count": 2,
 "shorts": [{"asset_id": "<uuid>", "start": 42, "end": 88, "duration_sec": 46,
             "file_path": "<storage rel path>"}]}
```

Each short is a normal `video_clip` asset (active, listed in `GET /assets`,
served by `GET /assets/<id>/file`) — not a renders row.

### GET /swap-source/<job_id>/<chunk> — 200 / 403 / 404

Public, no bearer token. Serves a staged swap chunk to OpenRouter only when
the URL's HMAC signature verifies and has not expired (1h TTL). The worker
deletes the staging dir when the job ends, so a finished job's URLs 404.

## How a swap job runs (worker, `app/swap.py`)

1. Resolve the source: `asset_id` → library file; `source_url` → if it is a
   TikTok / Instagram / YouTube link, download with yt-dlp (see below);
   otherwise download the video file directly. 100MB cap.
2. Probe duration (ffprobe). V1 limits: 1–120s.
3. Split into ≤15s chunks (re-encode libx264 / yuv420p + aac).
4. Stage chunks in `KLIPR_SWAP_STAGING_DIR` and sign one HTTPS URL per chunk
   (`{KLIPR_PUBLIC_BASE_URL}/swap-source/<job>/<chunk>?exp=…&sig=…`).
5. Per chunk: `POST /api/v1/videos` (model `black-forest-labs/flux-video-edit`,
   prompt + `input_references: [{type: "video_url", …}]` — edit models reject
   `generate_audio` / `duration` / `aspect_ratio` / `resolution`, so those are
   never sent) → poll every 30s (30 min timeout) → download
   `GET /api/v1/videos/<id>/content?index=0`.
6. Stitch chunks (concat filter re-encode; audio kept only when every chunk
   has an audio stream; a single chunk is re-encoded too, never remuxed).
   The stored output is a fresh re-encode with source metadata stripped
   (`-map_metadata -1`) and an "AI-generated" metadata label applied
   (spec SS3 guardrails). Store as `finished_video`
   + `renders` row + `asset_usage` + `asset_relationships` (`version_of`),
   exactly like effects v1. One fresh project per request
   (`recipe_name: "swap:<kind>:<lane>"`).

## Third-party base clips (Matt's call, 2026-11-28, spec §9 Q1)

Third-party clips ARE the model for swap: the worker downloads the source
video **directly from the pasted link with yt-dlp** — it does NOT route
through `/media/fetch`'s own-content attestation (that attestation stays
as-is for `/media/fetch`'s own flow only). Same yt-dlp flags as media_fetch
(`--no-playlist --no-cookies`, single video, no live/private), caps 120s /
100MB. The swap itself is the transformation; swapped exports get the AI
label. Platform risks (Meta unoriginal-content crackdown, TikTok strikes)
stay as guardrails, not blocks.

## How a clip_cut job runs (worker, `app/clipcut.py`)

Pure FFmpeg, no AI, no spend: for each moment, cut a 720x1280 vertical
short (centre-crop to cover, 30fps, libx264 / yuv420p, audio kept as aac,
`+faststart`). All shorts are stored + inserted in one transaction after
every cut succeeds, so a failed job leaves no partial shorts. Each short:
`kind video_clip`, `category source_video`, `source_origin NULL`,
`production_method assembled`, status `active`, plus an
`asset_relationships` `version_of` row to the source asset. One project
row per request (`recipe_name: "clip_cut"`).

**Not built (open design gap, spec §1D/§9): moment DETECTION.** There is no
transcription / hook-scoring pipeline in this repo, so none was invented:
moments are supplied by the caller. Detection needs its own decision before
the Clipping lane can run end-to-end from a bare long-form upload.

## Env vars (VPS `/root/klipr/.env` — see runbook)

| Var | Required for | Notes |
| --- | --- | --- |
| `OPENROUTER_API_KEY` | swap | Already needed by the OpenRouter switch; verify it is set. Never hardcode; never print. |
| `KLIPR_PUBLIC_BASE_URL` | swap | e.g. `https://klipr.dreamwebworkz.com`, no trailing slash. The origin OpenRouter fetches chunks from. |
| `KLIPR_SWAP_SIGNING_SECRET` | swap | HMAC secret for signed chunk URLs. Generate with `openssl rand -hex 32`. |
| `KLIPR_SWAP_STAGING_DIR` | swap | Optional, default `swap-staging` (relative to `/root/klipr`). Must be shared by the API + worker processes. |

Without the key / base URL / secret, a swap job fails with a clear error —
it never reports success without a real edit, and never serves an unsigned clip.

## Costs (FLUX, $0.03/s of output)

15s swap = $0.45. 20s (2 chunks) ≈ $0.60. 120s max ≈ $3.60. Klipr credit
price is NOT set (Matt to approve, spec §4) — jobs enqueue with
`credit_cost 0`, same as effects v1. OpenRouter balance was $13.10 on Nov 27;
the $20 top-up recommendation still stands before video testing.

## Files

- `app/swap.py` — validation, prompt building, chunk plan, signed URLs,
  OpenRouter `/videos` client (ported from the `openrouter_video.py` CLI),
  ffmpeg split/stitch, `execute_swap`.
- `app/clipcut.py` — moment validation, ffmpeg cuts, `execute_clip_cut`.
- `app/server.py` — `POST /swap`, `POST /clip`, `GET /swap-source/...`.
  Also fixes a latent effects-v1 bug: the `/effects/render` route checked
  `row[4] != "video_clip"` but `_check_asset_owner` returns kind at index 2
  (`row[4]` is `source_origin`), so every effects request would 400. Fixed
  to `row[2]` here and in both new routes.
- `app/worker.py` — `swap` + `clip_cut` job kinds.
- `app/config.py` — `KLIPR_PUBLIC_BASE_URL`, `KLIPR_SWAP_SIGNING_SECRET`,
  `KLIPR_SWAP_STAGING_DIR`.
- `tests/test_swap_clip.py` — 33 new tests (validation, prompts, chunk plan,
  signed URLs, platform-link detection, ffmpeg cut/split/stitch smoke).
  Full suite: **77 tests pass, 1 skipped** (`python3 -m unittest discover -s tests`).
- `docs/SWAP-CLIP-DEPLOY-RUNBOOK.md` — Termius deploy runbook (also at bundle root).

## Not verified (needs the VPS + Matt)

- No live OpenRouter call was made ($0 spent by design). The submit/poll/
  download path is ported from the proven CLI, not live-tested from the worker.
- The signed-URL fetch path (Caddy → API → staged chunk) is untested until
  deploy — it needs the real public origin + secret.
- yt-dlp on the VPS is assumed present (it is, `/media/fetch` is live on it).
- The app side (Lovable: allowlist, proxy function, credit price, lane UI)
  is a separate build; the server answers 404 until this bundle lands, and
  the app must keep its "being installed" fallback until then.
- Moment detection for Clipping is undecided (see above).
