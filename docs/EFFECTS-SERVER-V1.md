# Contabo FFmpeg effects — server v1 (2026-11-27)

Server side of wiring the editor effects to Contabo FFmpeg. App side is
built in parallel; this doc is the contract the app agent codes against.

Branch: `feature/contabo-ffmpeg-effects` (server files only — no app/UI
changes in this branch). No new env vars, no secrets in code, no schema
migration. Deploy is copy + `systemctl restart klipr-api klipr-worker`
(see deploy steps in the handoff — NOT live until Matt runs them).

## Endpoint

`POST /effects/render` — user token only (`Authorization: Bearer <user
token>`), same auth pattern as `POST /projects/<id>/render`. Admin token
is rejected (403), exactly like the other Step 6 writes.

Request body:

```json
{
  "brand_id": "<uuid, must be owned by the token user>",
  "effect": "collage | glitch",
  "asset_ids": ["<uuid>", "..."],
  "params": { "duration": 3.0 }
}
```

- `collage`: 2–4 `asset_ids`, all `kind=video_clip`, all `status=active`,
  all under the same `brand_id`. `params.duration` optional, 1–15s,
  default 3.0.
- `glitch`: exactly 1 `asset_id` (same ownership/kind/status rules).
  `params` optional: `duration` 1–15s default 5.0, `intensity`
  `low|medium|high` default `medium`, `burst_every` 1–10s default 3.0,
  `burst_len` 0.2–1s default 0.5.
- Photos are rejected in v1 (`effects v1 only handles video_clip
  assets`). Archived/quarantined assets are rejected (`asset is not
  active`). An asset from another brand is rejected. Unknown effect,
  wrong asset count, duplicate asset ids, or out-of-range params all
  return 400 with an `error` string.

Success response (201) — same shape as the render flow:

```json
{"job_id": "<uuid>", "status": "queued", "effect": "collage", "project_id": "<uuid>"}
```

`project_id` is a fresh project created per request (synthesized
blueprint, `recipe_name: "effect:<name>"`) — it exists because the
`renders` table requires a `project_id`, and one project per request
means the "blueprint frozen" rule can never block a re-run.

## Polling (same as render / media_fetch)

- `GET /jobs` (user token) returns the job list including `payload`.
  Statuses are the existing ones: `queued` → `running` → `done`, or
  `failed` (with `error`). On completion the worker merges this into
  the job payload via `queue.set_result`:
  ```json
  {"render_id": "<uuid>", "project_id": "<uuid>", "effect": "collage",
   "file_path": "<storage rel path>", "asset_id": "<uuid>",
   "duration_sec": 3.0}
  ```
- `GET /renders` lists the finished render once done.
- Download: the existing `GET /renders/<render_id>/file` (user token
  only). No second download system was invented.

Queue job kind: `ffmpeg_effect`. Worker branch in `app/worker.py`
mirrors `media_fetch`: runs `app/effects.py::execute_effect_render`,
merges the result into the job payload, logs `effects_done` + `job_done`.

## The two ffmpeg commands (v1, CPU-only, no ML)

Both output 1080x1920 30fps, libx264, yuv420p, `+faststart`, no audio
(`-an`). Duration is capped at the shortest source clip (ffprobe),
same rule as the existing render adapters.

**Collage** (`VideoAdapter.collage`, recipe from the proven E-009 demo
`demo/e9/build_collage.sh` — centre-crop strips + hstack, no title
text in v1):

```
ffmpeg -y -v error -t <dur> -i <clip1> -t <dur> -i <clip2> [-t <dur> -i <clip3> ...]
  -filter_complex "[0:v]fps=30,scale=<sw>:1920:force_original_aspect_ratio=increase,crop=<sw>:1920,setsar=1[s0];
                   [1:v]fps=30,scale=<sw>:1920:force_original_aspect_ratio=increase,crop=<sw>:1920,setsar=1[s1];
                   [s0][s1]hstack=inputs=<n>[v]"
  -map "[v]" -an -c:v libx264 -pix_fmt yuv420p -movflags +faststart <out>.mp4
```

`<sw>` = 1080 / strip count (540 / 360 / 270 for 2 / 3 / 4 clips).
Each strip is scale-to-cover then centre-cropped; strips play
simultaneously left-to-right in the order given.

**Glitch** (`VideoAdapter.glitch`, E-002 bible recipe — clean most of
the time, brief RGB-split + static bursts):

```
ffmpeg -y -v error -t <dur> -i <clip>
  -filter_complex "[0:v]fps=30,scale=1080:1920,setsar=1,split=2[base][g];
                   [g]rgbashift=rh=<shift>:rv=0:gh=<-shift>:gv=0:bh=0:bv=0,
                       noise=alls=<noise>:allf=t+u,format=yuv420p[gl];
                   [base][gl]overlay=0:0:enable='between(t,3.00,3.50)+between(t,6.00,6.50)...'[v]"
  -map "[v]" -an -c:v libx264 -pix_fmt yuv420p -movflags +faststart <out>.mp4
```

Intensity maps to `(rgbashift px, noise level)`: low (4, 10), medium
(8, 18), high (14, 30). Bursts start every `burst_every` seconds and
last `burst_len`; the `enable` expression is built from the params. A
clip too short for a full gap still gets one burst (at 0.5s, or 0s if
under 1s) instead of a silent clean re-encode.

## Out of scope in v1 (explicit)

Silhouette / rotoscope / mask-reveal are NOT built here — they need
segmentation, which plain ffmpeg cannot do. They stay demo-only /
Phase 2 until a segmentation path is approved. Do not ask the server
for them; there is no effect name for them and the endpoint 400s on
unknown effects.

## Files

- `app/effects.py` (new) — validation + worker execution, mirrors
  `app/media_fetch.py` in structure.
- `app/adapters.py` — `VideoAdapter.collage` / `VideoAdapter.glitch`.
- `app/server.py` — `POST /effects/render` (Step 6 writes block).
- `app/worker.py` — `ffmpeg_effect` job kind.
- `tests/test_effects.py` — validation unit tests + ffmpeg smoke test
  on generated testsrc clips.
