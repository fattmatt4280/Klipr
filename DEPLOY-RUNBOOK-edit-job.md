# DEPLOY RUNBOOK — Composed edit job (POST /edit) + read-only editor info

## What this is

Lovable asked what the server's editor can actually do, because the
editing is being wired into the MCP tooling (Grok is the assistant
client for now). This branch answers that with real, working pieces —
not a capability list alone:

- **GET /edit/options** — audited list of what the server can do,
  with real code paths. Speed change and standalone crop are the only
  things still listed as unavailable (no implementation).
- **GET /edit/video-info** — ffprobe info for one owned video render
  or asset (duration, resolution, fps, codecs, audio, file size).
- **POST /edit** — the composed edit job. One edit spec renders in a
  single ffmpeg pass in the worker: trim, zoom (static or animated
  push), text overlays (drawtext, bundled Anton font), captions
  (drawtext per segment), and music (a supplied track mixed under the
  original audio, looped). Enqueue-only, user-token auth, same
  validation/error shapes as /merge. The source is never touched;
  output is a new finished_video asset + render row.
- **GET /jobs/<id>** — poll one job's status + result payload
  (previously only the 50-job list existed).
- **app/mcp_tools.json** — the MCP tool manifest for Lovable: five
  tools (edit_list_options, edit_video_info, edit_submit,
  edit_job_status, edit_download_result) as thin wrappers over the
  HTTP endpoints above. There is NO MCP server code in this repo —
  the MCP server lives in Lovable's app; this file is what it
  implements. Nothing in it is Grok-specific.

## Contents

- app/edit_job.py — POST /edit validation, ffmpeg filter builder,
  execute_edit (worker), bundled-font resolution
- app/edit_info.py — audited options payload, video-info resolver
- app/dub.py — probe_video_info() (the single stream-level probe)
- app/fonts/Anton-Regular.ttf — bundled drawtext font (DejaVuSans
  fallback at /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf)
- app/mcp_tools.json — MCP tool manifest for Lovable
- app/server.py — POST /edit handler, GET /edit/* handlers,
  GET /jobs/<id>
- app/worker.py — "edit" job kind
- tests/test_edit_job.py — 36 tests (validation, drawtext escape,
  filter build, worker dispatch with fakes, three real-ffmpeg
  end-to-end edits: trim+text, trim+zoom+captions+music, trim past
  duration fails)
- tests/test_edit_info.py — 24 tests (options payload, validation,
  resolver with fakes, real-ffprobe video info)
- DEPLOY-RUNBOOK-edit-job.md — this file

## Limits

- Video <= 120s, music file <= 100MB (same parity as /merge).
- Trim end must be within the probed video duration (worker error).
- Zoom factor 1.0-2.0 (static or animated push); focus 0-1.
- Text/captions: single line, <= 200 chars; captions <= 50 segments;
  font size 16-200px.
- Music volume 0.05-1.0, default 0.3. No music library — the caller
  supplies the track as an active audio asset.
- No speed change, no standalone crop (still unavailable).
- Formats are whatever ffmpeg can read — probed, not
  extension-checked.

## Deploy (Termius; SFTP this bundle to /root first, then paste one line at a time)

```
cp /root/klipr/app/server.py /root/server.py.edit-job-v1.bak
cp /root/klipr/app/worker.py /root/worker.py.edit-job-v1.bak
cp /root/klipr/app/dub.py /root/dub.py.edit-job-v1.bak
ls -la /root/*.bak
cd /root/klipr
tar --no-same-owner -xzf /root/klipr-edit-job-deploy.tar.gz
ls app/edit_job.py app/edit_info.py app/mcp_tools.json app/fonts/Anton-Regular.ttf tests/test_edit_job.py tests/test_edit_info.py DEPLOY-RUNBOOK-edit-job.md
grep -n "def validate_edit_request" app/edit_job.py
grep -n '"/edit"' app/server.py
grep -n 'kind == "edit"' app/worker.py
grep -n "def probe_video_info" app/dub.py
/root/klipr/.venv/bin/python -m py_compile app/edit_job.py app/edit_info.py app/dub.py app/server.py app/worker.py
echo COMPILE-OK
/root/klipr/.venv/bin/python -m unittest tests.test_edit_job tests.test_edit_info -v
systemctl restart klipr-api klipr-worker
systemctl status klipr-api klipr-worker --no-pager | head -30
curl -s https://klipr.dreamwebworkz.com/health
curl -s https://klipr.dreamwebworkz.com/edit/options
curl -s -X POST https://klipr.dreamwebworkz.com/edit -H "Content-Type: application/json" -d '{}'
```

Expected: py_compile prints COMPILE-OK; 60 tests OK; both services
active; health returns status ok; GET /edit/options without a token
returns 401; the unauthenticated POST /edit returns 401 (proves the
route is live and auth-gated — a 404 means the code didn't land).

## Live check (after deploy)

1. GET /edit/options with a user token — the payload lists
   edit_compose plus trim/zoom/text/captions/music as available, and
   only speed_change + crop_standalone as unavailable.
2. GET /edit/video-info?video_render_id=<a real render id> with a
   user token — duration/resolution/fps come back for a real clip.
3. POST /edit with a real render id and ops
   [{"op": "trim", "start": 0, "end": 3}, {"op": "text", "text": "TEST"}]
   — job queues, GET /jobs/<id> shows it done with a render_id, and
   GET /renders/<render_id>/file downloads a trimmed video with the
   text burned in.

## Rollback

Restore the three .bak files and restart — back to the mix-pad build
(POST /merge v2, no /edit, no /edit/*):

```
cp /root/server.py.edit-job-v1.bak /root/klipr/app/server.py
cp /root/worker.py.edit-job-v1.bak /root/klipr/app/worker.py
cp /root/dub.py.edit-job-v1.bak /root/klipr/app/dub.py
rm /root/klipr/app/edit_job.py /root/klipr/app/edit_info.py /root/klipr/app/mcp_tools.json
systemctl restart klipr-api klipr-worker
curl -s https://klipr.dreamwebworkz.com/health
```

Note: removing edit_info.py also removes GET /edit/options and
GET /edit/video-info (the MCP discovery layer goes back to 404 until
re-deployed). The font file under app/fonts/ is inert without
edit_job.py and can stay or go.
