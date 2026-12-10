# DEPLOY-RUNBOOK-wan-mcp-tool

Wire Wan 3.0 into the MCP: add a `wan_generate` tool to the MCP
manifest (branch `feature/wan-mcp-tool`).

## What this is

`POST /wan/generate` is already built, merged, and live on the server,
but nothing calls it: the MCP manifest (`app/mcp_tools.json` v1) had
only the five edit tools, no video-generation tool, and the MCP's
`start_video` routes to Veo through Lovable. This branch adds one
tool entry — `wan_generate`, a thin wrapper over `POST /wan/generate`
— and bumps the manifest to v2. The description names Wan 3.0 as the
MCP video-generation path and says the Veo route is superseded.
Polling and download reuse the existing `edit_job_status` and
`edit_download_result` tools (they already work for any job kind),
so nothing is duplicated.

The schema is the exact `/wan/generate` contract (from `app/wan.py`):
prompt required; first_frame_asset_id / last_frame_asset_id and
reference_image_asset_ids (max 10) mutually exclusive; duration 2-30
(default 5); resolution 480P/720P/1080P (default 720P — the Wan API
defaults to 1080P, a cost trap, so the manifest presents 720P);
ratio, audio (default true), seed (default -1), watermark (default
false), prompt_extend (default true). No brand_id — the server
resolves the brand, same as the edit tools.

## Pre-flight

- The server does NOT read this file at runtime (no `mcp` reference
  in `app/server.py`); it is the contract Lovable implements. Shipping
  it to the VPS keeps the deployed tree in sync with main, but no
  service restart is needed for the manifest itself to take effect.
- How Lovable picks up a new manifest version is NOT established in
  this repo: there is no endpoint serving the file, no sync job, and
  no Lovable prompt checked in. The edit-job runbook says only "this
  file is what [Lovable] implements". After merge + deploy, Lovable
  still needs to implement the new tool (wiring/publish) before an
  MCP client can call it — that step is manual and unproven. Do not
  call the MCP wired until a live MCP test returns a Wan job.

## Deploy (from the VM)

```text
tar --no-same-owner -xzf /root/klipr-wan-mcp-tool-deploy.tar.gz
python3 -c "import json; m=json.load(open('app/mcp_tools.json')); print(m['version'], [t['name'] for t in m['tools']])"
~/workspace/.venv-klipr/bin/python -m unittest tests.test_edit_job.McpManifestTests -v
```

On the VPS the test command is `/root/klipr/.venv/bin/python -m unittest
tests.test_edit_job.McpManifestTests -v`.

## Expected results

- Manifest prints `v2` with six tools, `wan_generate` after
  `edit_submit`.
- 3 manifest tests, OK.

## Live check after deploy (needs Matt's approval first)

1. In the MCP client (Grok), ask for a video generation. The tool
   list should now include `wan_generate`; the assistant must pick
   it, not a Veo/Google video tool.
2. A 5s 720P test (~$0.50, likely covered by the 30s Singapore free
   quota) should return a `wan_video` job via `GET /jobs/<id>` and a
   finished MP4 with no Google C2PA/SynthID metadata.
3. If the MCP still returns Google/Veo output, the Lovable wiring
   step has not landed — the manifest alone does not reroute
   `start_video`.

## Rollback

```text
cp /root/mcp_tools.json.wan-mcp-v1.bak /root/klipr/app/mcp_tools.json
```

The endpoint itself is untouched by this change; rolling back the
manifest only removes the tool from the MCP contract.
