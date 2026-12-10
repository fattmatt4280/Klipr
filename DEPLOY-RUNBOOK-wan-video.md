# DEPLOY-RUNBOOK-wan-video

Deploy the Wan 3.0 video generation endpoint (branch `feature/wan-video`).

## Pre-flight (on the VM, do this first)

- This branch adds **POST /wan/generate** (async video generation via Qwen
  Cloud Wan 3.0). The key is already on the server: `WAN_API_KEY` is stored
  in `/root/klipr/.env` (117 chars, verified Dec 10, 2026) and the systemd
  units load that file (`EnvironmentFile=/root/klipr/.env`), so a plain
  service restart picks it up. **Do not paste the key anywhere; never
  print it.** Verify only its presence and length:
  `awk -F= '/^WAN_API_KEY/ {print $1, length($2)}' /root/klipr/.env`
  (expect `WAN_API_KEY 117`).
- The key was created on **Qwen Cloud** (home.qwencloud.com), NOT in the
  Model Studio console. The server therefore calls the Qwen Cloud host,
  `https://ap-southeast-1.maas.qwencloudapi.com/api/v1` (Singapore).
  The Model Studio host (`{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com`)
  is a DIFFERENT service and must NOT be used with a Qwen Cloud key.
  Qwen Cloud keys are region-specific: a key minted in Singapore 401s on
  another region's host.
- Cost: wan3.0-video standard is **$0.05/s at 480P, $0.10/s at 720P,
  $0.20/s at 1080P** (Singapore; other regions ~20% cheaper). Billable
  seconds = input video + output video. The server defaults to **720P**
  (the API default is 1080P — a cost trap — so the server sets 720P
  explicitly). Singapore has a **30-second free quota** (90 days, one-off);
  when it runs out the account auto-bills unless the "stop when quota is
  exhausted" switch is flipped in the Qwen Cloud console.
- No live test generation is part of this deploy. The first live test
  needs Matt's approval of cost and reference photo first.

## Deploy (from the VM)

```text
tar --no-same-owner -xzf /root/klipr-wan-video-deploy.tar.gz
ls app/wan.py tests/test_wan.py DEPLOY-RUNBOOK-wan-video.md
grep -n "wan_api_key" app/config.py
grep -n '"/wan/generate"' app/server.py
grep -n 'kind == "wan_video"' app/worker.py
/root/klipr/.venv/bin/python -m py_compile app/wan.py app/server.py app/worker.py app/config.py
echo COMPILE-OK
/root/klipr/.venv/bin/python -m unittest tests.test_wan -v
systemctl restart klipr-api klipr-worker
systemctl status klipr-api klipr-worker --no-pager | head -30
curl -s https://klipr.dreamwebworkz.com/health
curl -s -X POST https://klipr.dreamwebworkz.com/wan/generate -H "Content-Type: application/json" -d '{}'
```

## Expected results

- grep wan_api_key: the config line reading WAN_API_KEY.
- grep '"/wan/generate"': the Step 6 writes tuple line + the handler branch.
- grep 'kind == "wan_video"': the worker branch line.
- py_compile prints COMPILE-OK.
- Unit tests: 29 tests, OK.
- Both services active (running).
- health returns status ok.
- POST /wan/generate with no token returns 401 (proves the route is live
  and auth-gated). A 404 means the code didn't land; a 500 means check
  `journalctl -u klipr-api -n 50 --no-pager` before retrying.

## Live check after deploy (needs Matt's approval first)

1. Upload a reference image as an asset (POST /assets, kind="photo",
   category="character_reference", content_base64) with a user token,
   then activate it (POST /assets/<id>/activate).
2. POST /wan/generate with a user token:
   {"prompt": "<short prompt>", "duration": 5, "resolution": "720P",
    "reference_image_asset_ids": ["<the asset id>"]}
   Expect 201 {"job_id": ..., "status": "queued", "project_id": ...,
   "model": "wan3.0-video"}.
3. Poll GET /jobs/<id> until done. The job takes minutes (Qwen Cloud
   task polling, ~15 s interval). On success the payload carries
   render_id, task_id, model, and usage (billable seconds + resolution).
   Download via GET /renders/<render_id>/file and check the video.
4. Check the billable seconds in the job payload against the Qwen Cloud
   console — the first 30 s in Singapore are free quota, then it bills.

## Rollback

```text
cp /root/server.py.wan-v1.bak /root/klipr/app/server.py
cp /root/worker.py.wan-v1.bak /root/klipr/app/worker.py
cp /root/config.py.wan-v1.bak /root/klipr/app/config.py
rm /root/klipr/app/wan.py /root/klipr/tests/test_wan.py
systemctl restart klipr-api klipr-worker
curl -s https://klipr.dreamwebworkz.com/health
```
