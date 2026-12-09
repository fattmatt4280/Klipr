# DEPLOY RUNBOOK — Merge mix + video padding (POST /merge v2)

## What this is

Extends the live POST /merge endpoint (deployed Dec 9, verified by a
real editor merge) with the two things Lovable asked for:

- **mode="mix"** — the voiceover is mixed WITH the video's original
  audio instead of replacing it. Voiceover at full volume, original
  ducked to 0.25 (-12 dB), `amix normalize=0`. A video with no audio
  stream degrades gracefully to replace behaviour.
- **pad_video=true** — when the voiceover outlasts the video, the
  video is extended to match the audio by freezing its last frame
  (tpad, stop_mode=clone) instead of trimming the audio. The padded
  output may not exceed 120s; a longer voiceover fails the job with
  a plain error telling the editor to trim it or send pad_video=false.

Both are opt-in. Plain `mode="replace"` with no `pad_video` behaves
exactly as v1: audio fitted to the video duration (trim if longer,
silence-pad if shorter), video stream copied, source never touched.
A padded video is the one exception to "video stream copied": tpad
re-encodes the video (libx264, yuv420p, crf 23); the original audio
stream, if any, is still copied untouched.

- Worker kind `merge` (app/merge.py) — ffmpeg runs in the worker,
  never the handler (enqueue-only, same as v1). New helpers
  `mux_mix()` and `pad_video_to_duration()`; `execute_merge()` probes
  the audio duration, pads when asked, then dispatches on mode.
- POST /merge handler (app/server.py) — unchanged logic; the comment
  block now documents mix + pad_video. Validation flows through
  `validate_merge_request` as before.
- Worker (app/worker.py) — the merge job result now also carries
  `pad_video`.
- No migration, no DB steps, no new env vars, no new secrets.
  Free: $0, local ffmpeg only.

## Contents

- app/merge.py — mix + pad helpers, validation, execute_merge
- app/server.py — POST /merge handler comment (no logic change)
- app/worker.py — merge job result gains pad_video
- tests/test_merge.py — 39 tests (validation, mix/pad units,
  worker dispatch with fakes, three real-ffmpeg end-to-end tests:
  mix, mix-degrade without original audio, full padded execute_merge)
- DEPLOY-RUNBOOK-merge-mix-pad.md — this file

## Limits (v2)

- Video <= 120s, audio file <= 100MB (swap parity, unchanged).
- Padded output <= 120s. Voiceover longer than 120s with
  pad_video=true fails the job: "voiceover is Xs — a padded merge
  would exceed the 120s limit; trim the voiceover or send
  pad_video=false".
- Audio must be an active `audio` asset (upload via POST /assets,
  kind="audio", then POST /assets/<id>/activate — uploads land
  quarantined).
- Formats are whatever ffmpeg can read (mp4/mov video; mp3/wav/m4a/
  aac/ogg audio) — probed, not extension-checked.

## Deploy (Termius; SFTP this bundle to /root first, then paste one line at a time)

cp /root/klipr/app/server.py /root/server.py.mix-pad-v1.bak
cp /root/klipr/app/worker.py /root/worker.py.mix-pad-v1.bak
cp /root/klipr/app/merge.py /root/merge.py.mix-pad-v1.bak
ls -la /root/*.bak
cd /root/klipr
tar --no-same-owner -xzf /root/klipr-merge-mix-pad-deploy.tar.gz
ls app/merge.py tests/test_merge.py DEPLOY-RUNBOOK-merge-mix-pad.md
grep -n "def mux_mix" app/merge.py
grep -n "def pad_video_to_duration" app/merge.py
grep -n 'MERGE_MODES = ' app/merge.py
/root/klipr/.venv/bin/python -m py_compile app/merge.py app/server.py app/worker.py
echo COMPILE-OK
/root/klipr/.venv/bin/python -m unittest tests.test_merge -v
systemctl restart klipr-api klipr-worker
systemctl status klipr-api klipr-worker --no-pager | head -30
curl -s https://klipr.dreamwebworkz.com/health
curl -s -X POST https://klipr.dreamwebworkz.com/merge -H "Content-Type: application/json" -d '{}'

Expected: py_compile prints COMPILE-OK; 39 tests OK; both services
active; health returns status ok; the unauthenticated POST /merge
returns 401 (proves the route is live and auth-gated — a 404 means
the code didn't land).

## Rollback

cp /root/server.py.mix-pad-v1.bak /root/klipr/app/server.py
cp /root/worker.py.mix-pad-v1.bak /root/klipr/app/worker.py
cp /root/merge.py.mix-pad-v1.bak /root/klipr/app/merge.py
systemctl restart klipr-api klipr-worker

This restores v1 exactly (replace-only, no mix, no padding).

## Live check (first proof after deploy)

From the editor: upload a voiceover, activate it, then
POST /merge with mode="mix" on a video that has original audio —
the result should carry both the voice and the original underneath.
Then POST /merge with pad_video=true and a voiceover longer than
the video — the result should run the full voiceover length with
the last frame held. Download both from GET /renders/<id>/file
and listen/watch.
