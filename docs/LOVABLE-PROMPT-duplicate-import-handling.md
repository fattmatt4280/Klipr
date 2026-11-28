# Lovable prompt — Klipr: handle re-importing the same link (duplicate hash) in the app

Paste this into Lovable as-is. Small, scoped change. The server
fix for this is already done (see below) — this prompt is only the
app side, so a re-import shows the existing asset instead of a
red database error.

## The problem (verified, server-side root cause)

Re-importing the same link used to fail with a red
"duplicate active hash" error. The server created a second
quarantined asset row with the same file hash, then activation
failed on the unique index `assets_active_hash_unique`
(user_id, brand_id, hash_sha256, where status = 'active').

Server fix (already built + tested locally, 28 tests OK, deploy
pending): `app/step6.py` now dedupes by hash before inserting —
`store_imported_asset` returns the existing active / quarantined
asset instead of a second row, and `activate_asset` is idempotent:
already-active returns success, and activating a legacy duplicate
row returns the existing active asset's id with
`"duplicate": true`.

So after the server deploy, a re-import's job payload `asset_id`
will be the EXISTING asset's id, and `POST /assets/<id>/activate`
will return `200 {"id": "<existing id>", "status": "active",
"duplicate": true}` (or `"duplicate": false` for a normal
activation). The app must honour the id the server returns.

## Step 0 — inspect first, do not guess (mandatory)

Before changing anything, find the two call sites and report them
in your reply:
- `src/lib/link-fetch.ts` — `fetchLinkAsset`: how it calls
  `POST /assets/<assetId>/activate` today, and whether it uses
  the returned id at all (it currently uses the job payload's
  `asset_id` for the file download).
- `src/components/import-link.tsx` — `ImportLinkModal.submit`:
  how it reads the job payload and the activate response today.

If either file already uses the activate response's id, say so
and stop — do not rewrite working code.

## The fix

1. In `fetchLinkAsset` (`src/lib/link-fetch.ts`): after the job
   is `done`, call `POST /assets/<assetId>/activate` as today,
   but READ its response. If the response has a different `id`
   than the job payload's `asset_id`, use the response's `id`
   for the file download (`GET /assets/<id>/file`) and for
   anything else that needs the asset id. If the response says
   `"duplicate": true`, that is a SUCCESS, not an error — do not
   show an error, do not fail the job.
2. In `ImportLinkModal.submit` (`src/components/import-link.tsx`):
   use the same rule — the asset id that comes back from
   activate wins over the job payload's id. The "Imported —
   [duration]s audio from [platform]" message, filename, and
   preview must all use the live asset, not the duplicate row.
   If the job payload already points at the live asset (the
   normal case after the server fix), nothing changes — the ids
   will be identical.
3. Treat `POST /assets/<id>/activate` returning 200 with
   `status: "active"` as success in every case, even if the id
   in the response differs from the id requested, and even if
   `"duplicate": true`. Never show the raw database error
   (`assets_active_hash_unique`, "duplicate active hash") to the
   user — that string must not appear in any UI, log, or error
   shown to the user.
4. Do NOT change the server contract, do NOT add a new endpoint,
   do NOT re-implement dedup in the app (no hash check in the
   browser, no pre-flight `GET /assets` duplicate search). The
   server is the source of truth for dedup.

## Out of scope for this prompt

- No server code, no new endpoints, no Supabase changes, no UI
  changes except using the returned asset id (no new buttons,
  no new messages, no "already imported" banner unless the
  existing success message already covers it).
- No Safari / AV1 / H.264 re-encode work — that is a separate
  issue (Instagram reels in codecs iOS Safari cannot decode).
  Do not add ffmpeg / codec logic here.
- No changes to reference video analysis except through the
  shared `fetchLinkAsset` helper — it gets this fix for free.
- No token storage changes, no new auth flow.

## Done when

- Re-importing the same link twice in a row in the app succeeds
  both times: first import creates the asset, second import
  returns the same asset id, shows the same "Imported — …"
  success message, and plays the same file. No red error, no
  "duplicate active hash" text anywhere.
- Activating an already-active asset (tap Import again after it
  is already active) succeeds, it does not error.
- The existing tests pass, plus a test that the modal / helper
  uses the activate response's id when it differs from the job
  payload's id.
- Existing uploads, timeline, Supabase display, and background
  server save all still work exactly as before.
