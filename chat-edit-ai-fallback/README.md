# Chat-edit AI fallback — staged for push (built 2026-11-30, proactivity session)

The build is COMPLETE and written here, but it is NOT pushed: this session
runs in background preparation, where GitHub writes are policy-denied
(`POST /repos/.../git/refs` → 403 `proactivity_read_only_preparation`).
The parent agent (live session) must create the branch and PUT these files.

## Push instructions (parent agent, live session)

- Branch: `feature/chat-edit-ai-fallback`, off main HEAD
  `a12fc4aeaa95539aa71cb4ad34a4e5d0749cc08f` (verified 2026-11-30; parser-v2
  IS in main — chat-edit.ts has the playhead param and the DUR pattern).
- Create the branch via `gh.py POST /repos/fattmatt4280/screenshot-to-spark-0408/git/refs`
  with `{"ref":"refs/heads/feature/chat-edit-ai-fallback","sha":"a12fc4aeaa95539aa71cb4ad34a4e5d0749cc08f"}`.
- PUT each file below (base64 content, `branch: feature/chat-edit-ai-fallback`,
  `message` per file). For the three edited files, include the current blob
  `sha` from main (re-fetch it at push time — the ones below were current
  when read):
  - `src/lib/chat-edit.ts` — sha `58031ea6ee4c0b7e0eac9eec89a18c7be7dc93f7`
  - `src/lib/credits/pricing.ts` — re-fetch sha at push time
  - `src/components/editor/Editor.tsx` — sha starts `34fd21e8`, re-fetch full at push time
  - `src/lib/chat-edit-ai.functions.ts` — NEW, no sha
  - `src/test/chat-edit-ai.test.ts` — NEW, no sha
- PR compare link (Matt merges himself):
  https://github.com/fattmatt4280/screenshot-to-spark-0408/compare/main...feature/chat-edit-ai-fallback

## Verification status — READ THIS

The full test suite, `tsc --strict`, and the repo build were NOT run from
this session. A repo snapshot fetched for the harness failed an
execution-risk check, and the flagged snapshot was deleted, not processed.
The validator tests in `src/test/chat-edit-ai.test.ts` are written but
UNRUN. Before telling Matt the branch is verified, the parent agent must
run, in a live session: full vitest suite, `tsc --noEmit`, and the repo's
real build (vite build). Do NOT claim those results until they are run.

## What the build does (contract as built)

- Parser first, always. The AI fires ONLY on unrecognized sentences, one
  batched call per Edit click (`askChatEditAi`, 5 credits via
  `charged()` — refunded on failure or invalid ops).
- Input = raw sentences + project state only (clip count, per-clip
  duration/kind, selected index, playhead, existing on-screen text).
- Output = strict zod schema mirroring the 12 `ChatEditOp` kinds exactly
  (`chatEditOpSchema` in chat-edit.ts). Validated server-side AND re-checked
  client-side (`validateChatEditOps`): kind whitelist, clip in range,
  durations >0 and ≤ clip length, speed 0.25–4, formatId in FORMATS,
  addText text verbatim in the raw sentence, strict objects/no extra keys.
  Any bad op discards the WHOLE batch.
- Failure/timeout/402/429 → deterministic ops still shown, no retry, no
  partial apply. Server aborts the AI call at 25s; the client races at 30s.
- AI ops flow through the SAME preview chips + Apply/Cancel + history
  path, tagged with a small "AI" label. "Asking AI…" state with Apply
  disabled while in flight.

## Deliberate deviations from the brief (flagged, not hidden)

1. The brief said to reuse the Lovable gateway helper
   (`createLovableAiGatewayRunIdFetch`, `ai.gateway.lovable.dev`). That
   file was DELETED in the OpenRouter switch; the repo's actual AI path is
   `openRouterTextModel()` (google/gemini-2.5-flash) + `streamText` +
   `Output.object`, exactly as `analyzeReference` does. The build follows
   the actual code.
2. The AI output is `{ ops, understood }` where `understood` is the list
   of 1-based indexes into the sent sentences that the ops came from. The
   ops themselves mirror the 12 kinds exactly; the wrapper exists only so
   the UI can clear precisely the sentences the AI handled instead of
   silently dropping or wrongly keeping them. If `understood` is empty,
   the client keeps all sentences listed as unrecognized (nothing is
   silently dropped).

## No-cap flag

No per-project/day cap was added — none exists in the repo. A cap is a
decision Matt can still make before shipping.

## Live re-test for Matt (after merge + publish once)

In the Manual editor, type a sentence the deterministic parser can't
match (e.g. "slow-mo the intro" or "make the first clip black and
white"), hit Edit, and check: "Asking AI…" shows, Apply is disabled
until it answers, the AI op appears as a chip with an AI tag, and
Apply/Cancel work as usual. Then the original live sentence:
"Cut the scene to 2seconds" (now parsed deterministically — the AI
should NOT fire for it, and no credits should be spent).
