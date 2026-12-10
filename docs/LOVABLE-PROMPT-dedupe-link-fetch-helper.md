# Lovable prompt — Klipr: point Import from link at the shared link-fetch helper (dedupe only)

Paste this into Lovable as-is. This is a small refactor only. No
new feature, no new endpoint, no behaviour change, no UI change.

## The problem

There are now two copies of the same download-and-wait steps:

1. The shared helper `src/lib/link-fetch.ts` — `fetchLinkAsset`
   (added in commit 8729f10). It queues `POST /media/fetch`,
   polls `GET /jobs`, activates the asset, then downloads it.
   Reference video analysis (`src/components/reference-breakdown.tsx`)
   already uses it.
2. The "Import from link" modal in Assets / music tools, which
   still has its own separate copy of the same steps.

Two copies will drift — one gets a fix, the other doesn't. Make
it one copy.

## Step 0 — inspect first, do not guess (mandatory)

Before changing anything, find both copies and report them in
your reply:
- The exact file(s) and function(s) for the "Import from link"
  modal's download-and-wait code.
- The exact file for the shared helper (`src/lib/link-fetch.ts`,
  `fetchLinkAsset`) and what it already does — queue, poll,
  activate, download — and its exact signature / parameters.
- How the modal currently calls the server (`kliprMediaFetch` in
  `src/lib/klipr.functions.ts`, or another path?) and how
  analysis calls it, so the refactor keeps the same call for both.

If the modal already uses the shared helper, say so and stop —
do not rewrite working code.

## The refactor

- Point the "Import from link" modal at `fetchLinkAsset` from
  `src/lib/link-fetch.ts`, with the same arguments analysis uses:
  the `kliprMediaFetch` start function, the current brand id, the
  pasted URL, the chosen format (`"audio"` or `"video"`), and the
  status callback.
- Delete the modal's own duplicate queue / poll / activate /
  download code. Do not leave a second copy, a wrapper that just
  re-implements it, or a dead function behind.
- Keep everything else in the modal exactly as it is: the URL
  input, the Audio / Full video toggle, the brand shown read-only,
  the "This is my own video…" attestation checkbox (submit stays
  disabled until checked), the "Queued…" / "Downloading…" status
  text, the success message with duration + platform, the
  Supabase copy / "music" folder save, and the Library refresh
  after import. If the helper returns a Blob / asset id in a
  different shape than the modal's old code expected, adapt the
  modal at the call site — do not change the helper's return
  shape to fit the modal.
- Keep the server call identical: `POST
  https://klipr.dreamwebworkz.com/media/fetch` via
  `kliprMediaFetch`, user token server-side only (env
  `KLIPR_API_TOKEN`, never in client code, never in a browser
  URL, never logged), `attest_own_content: true`, format
  `"audio"` or `"video"`, brand id from the current session.
- Keep error handling identical: server errors shown verbatim,
  401 / 403 / 409 messages as they are today, no generic success.

## Out of scope for this prompt

- No server code, no new endpoints, no new Supabase tables or
  Edge Functions, no UI changes, no new fields, no changes to
  reference video analysis, asset search, Pixabay, Auto render,
  Voicebox, posting, metrics, templates, or the timeline.
- No open-to-any-link mode, no removal of the attestation rule.
- No token storage changes, no new auth flow.

## Done when

- There is exactly one implementation of queue → poll → activate
  → download for link imports: `fetchLinkAsset` in
  `src/lib/link-fetch.ts`. A codebase search for `/media/fetch`
  call sites shows both Import from link and reference analysis
  going through it (via `kliprMediaFetch`).
- The modal's old duplicate code is deleted — no second copy,
  no dead function.
- Import from link still works end-to-end in the app: paste
  Matt's own IG reel, Audio, tick the box, see "Queued…" then
  "Downloading…", then "Imported — [duration]s audio from
  instagram", playable in Assets.
- Reference video analysis still works end-to-end: paste a link,
  tick the box, import as video, analysis runs on it.
- All existing tests pass, with no new test failures.
