# DEPLOY RUNBOOK — Server merge endpoint (POST /merge)

## What this is

Exposes the dub's ffmpeg mux as a server endpoint so the Lovable-built
editor can merge voice onto video on the server instead of in the
browser. One endpoint, one job kind, no new infrastructure:

- `POST /merge` (user token only) — names a video (a finished
  `video_render_id` or a `video_asset_id`) and an `audio_asset_id`
  (an `audio` asset uploaded first via POST /assets and activated).
  Enqueues a `merge` job; poll GET /jobs, download the finished MP4
  via GET /renders/<render_id>/file.
- Worker kind `merge` (app/merge.py) — fits the audio to the video
  duration (trim if longer, pad with silence if shorter), then muxes
  through the dub's `mux_dub()` — the new audio REPLACES the video's
  original audio, the video stream is copied, the source is never
  touched. The merged video is a new finished_video asset + render
  row; the original-audio video stays intact.
- No migration, no DB steps, no new env vars, no new secrets.
  Free: $0, local ffmpeg only.

## Contents

- app/merge.py — validate_merge_request, build_merge_blueprint,
  fit_audio_to_duration, execute_merge (new)
- app/server.py — POST /merge handler (Step 6 writes, user token only)
- app/worker.py — "merge" job-kind branch
- tests/test_merge.py — 21 tests (validation, fit, worker with fakes,
  one real-ffmpeg end-to-end test, skipped without ffmpeg)
- DEPLOY-RUNBOOK-merge-endpoint.md — this file

## Limits (v1)

- Video <= 120s, audio file <= 100MB (swap parity).
- Audio must be an active `audio` asset (upload via POST /assets,
  kind="audio", then POST /assets/<id>/activate — uploads land
  quarantined).
- Mode is "replace" only: the new audio replaces the original, it is
  not mixed over it. Mixing is a follow-up, not in v1.
- Formats are whatever ffmpeg can read (mp4/mov video; mp3/wav/m4a/
  aac/ogg audio) — probed, not extension-checked.

## Deploy (Termius; SFTP this bundle to /root first, then paste one line at a time)

cp /root/klipr/app/server.py /root/server.py.merge-v1.bak
cp /root/klipr/app/worker.py /root/worker.py.merge-v1.bak
ls -la /root/*.bak
cd /root/klipr
tar --no-same-owner -xzf /root/klipr-merge-endpoint-deploy.tar.gz
ls app/merge.py tests/test_merge.py DEPLOY-RUNBOOK-merge-endpoint.md
grep -n "def validate_merge_request" app/merge.py
grep -n '"/merge"' app/server.py
grep -n 'kind == "merge"' app/worker.py
/root/klipr/.venv/bin/python -m py_compile app/merge.py app/server.py app/worker.py
echo COMPILE-OK
/root/klipr/.venv/bin/python -m unittest tests.test_merge -v
systemctl restart klipr-api klipr-worker
systemctl status klipr-api klipr-worker --no-pager | head -30
curl -s https://klipr.dreamwebworkz.com/health
curl -s -X POST https://klipr.dreamwebworkz.com/merge -H "Content-Type: application/json" -d '{}'

## Expected results

- grep validate_merge_request: the def line (+ comment mentions).
- grep '"/merge"': the Step 6 writes tuple line + the handler branch.
- grep 'kind == "merge"': the worker branch line.
- py_compile prints COMPILE-OK.
- Unit tests: 21 tests, OK.
- Both services active (running).
- health returns status ok.
- POST /merge with no token returns 401 (proves the route is live and
  auth-gated). A 404 means the code didn't land; a 500 means check
  `journalctl -u klipr-api -n 50 --no-pager` before retrying.

## Live check after deploy (proves the merge works without the app publish)

1. Upload a voiceover as an audio asset (POST /assets, kind="audio",
   category="voice", content_base64) with a user token, then activate
   it (POST /assets/<id>/activate).
2. POST /merge with a user token:
   {"video_render_id": "<a finished swap render>", "audio_asset_id": "<the audio asset>"}
   Expect 201 {"job_id": ..., "status": "queued", "project_id": ...}.
3. Poll GET /jobs until the job is done; the payload carries
   render_id. Download it via GET /renders/<render_id>/file and check
   the video plays with the new voice and the original audio gone.

## Rollback

cp /root/server.py.merge-v1.bak /root/klipr/app/server.py
cp /root/worker.py.merge-v1.bak /root/klipr/app/worker.py
rm /root/klipr/app/merge.py /root/klipr/tests/test_merge.py
systemctl restart klipr-api klipr-worker
curl -s https://klipr.dreamwebworkz.com/health
