# Lovable prompt — Klipr: Micro Drama Director (sub-director, self-directed from the user's idea)

Paste this into Lovable as-is. This adds ONE new mode to the Klipr
app: "Micro Drama Director". It does NOT rebuild the editor, the renderer,
or any server endpoint. The full spec is
`~/workspace/klipr/docs/VIDEO-DIRECTOR-MICRO-DRAMA.md` — follow it, do not
re-invent it. If anything in this prompt conflicts with that spec,
the spec wins.

## What Micro Drama Director is

The user's idea goes in — in his own words, one sentence is enough.
The director expands that idea into a micro-drama: a breakdown of
the reference video if one is given, with a locked character bible
(same character, same props, same setting every episode), then an
episode arc (2-4 parts), then one episode script at a time, written
from the user's idea + the original — not from pain-point research,
not from a product. Then that script goes into Manual / Auto editor,
one scene at a time.

This is a SUB-director under Director. The existing Director stays
exactly as it is, relabeled **Pain Point Director** in the app —
same Brief → Research → Script flow, same scorecard, same gates.
Do not change Pain Point Director's behavior. Only relabel its tab
to "Pain Point Director" and add the new "Micro Drama Director" tab next
to it, at the top level of the app (not buried in a settings page).

## Step 0 — inspect first, do not guess (mandatory)

Before writing any Micro Drama Director code, inspect what actually exists
and report it in your reply:
- How the app already calls AI today (Lovable AI gateway / server
  function / Edge Function — exact file + function name). Micro Drama
  Director scripting MUST reuse that exact path. Do NOT
  invent a new AI provider, a new API key, or a new research
  endpoint.
- How Pain Point Director is implemented today (exact files +
  components + tab label). Micro Drama Director reuses its brief form,
  script display, and editor handoff where possible — do not build
  a second copy of those.
- How the Character Swap character picker, the Swap UGC voice picker,
  and the asset library / Pixabay / Pexels search / Import from link
  are implemented today (exact files + components). Micro Drama
  Director reuses those three pickers exactly — do not build new ones.
- How projects / brands / assets are already stored (Supabase
  tables + Contabo `assets` / `projects` — exact names from the
  live code). Micro Drama Director briefs, reference sheets, arcs, and
  scripts must save to the existing project record, not a new
  table, unless no project record exists — then say so first.
- How Manual / Auto editor already receives a script / shot list
  today, if it does at all. Micro Drama Director must hand off through
  that exact path. Do not build a second editor.
- Where the Klipr user token / brand are read from today
  (`kliprMediaFetch` / `KLIPR_API_TOKEN` server-side, session
  brand). Reuse that. Do NOT hardcode a token, do NOT put it in
  client code, do NOT log it.

If any of the above does not exist in the live code, say so and
stop — do not guess a research API, a storage table, or a handoff
path.

## What already exists (do not rebuild or break)

- Supabase integration (project qexvqansnxsohgpxhhvh); saves go
  to Supabase for instant display, background save to Contabo.
  Keep that split exactly as it is.
- Pain Point Director (Brief → Research → Script, scorecard,
  approval gates) — relabel only, do not change its behavior.
- Micro Drama Director (Idea → Breakdown → Arc → Script, one
  episode at a time, generation one scene at a time) — the new mode.
- Manual editor with timeline (trim / split / drag reorder /
  playhead-preview sync) — do not change it. Auto render,
  Voicebox, posting, metrics, templates, asset search, Pixabay,
  and Import from link (`POST /media/fetch`, shared helper
  `fetchLinkAsset` in `src/lib/link-fetch.ts`) — do not change
  any of them.
- Auth/token handling stays as it is. Do not invent new Contabo
  server endpoints.

## Feature — Micro Drama Director, in 4 steps (with hard gates)

### Step 1 — Brief (gate: no breakdown without a complete brief)

One form, all fields required unless marked optional:
- Your idea (required, in your own words — this is the input that
  drives the whole drama; one sentence is enough)
- Reference video (link and/or upload — the proven original,
  optional but preferred for a sequel)
- Reference stats (views / shares / comments / followers gained —
  optional, never invented; blank means unknown)
- Character selection (required): the SAME character picker as
  Character Swap — saved characters first, then free-text custom.
  Picking a character loads its bible (look, clothes, traits,
  outfit) and locks it for the series. A custom character must
  have a reference photo before the arc is written.
- Voice selection (required): the SAME voice picker as Swap UGC —
  Voicebox voices (stock ElevenLabs / Qwen + customs). The picked
  voice is recorded on the episode/job and drives the dub step
  only, never the visual prompt text. No voice picked = no dub.
- Asset upload / selection (required): upload a reference still /
  prop / product photo, or select from the existing assets — asset
  library, Pixabay / Pexels search, or Import from link (same
  `fetchLinkAsset` path as the rest of the app). The Scene 1
  first-frame reference photo comes from these assets.
- Sequel / drama premise (one sentence, from your idea above)
- Episode plan (2-4 parts, length per episode 9-15s, TikTok 9:16)
- Platform (TikTok / IG Reel / Facebook) + Length + Format
  (Sequel / Mini-drama / Character continuation)
- Goal (one: views / follows / shares / comments)
- Cost ceiling for generation (number, $ — confirm before any paid
  generation; default to $0 ffmpeg demo for tests)
- Constraints (free text — e.g. AI label where required, no
  real-person likeness without consent)

If a required field is empty — including character, voice, or
assets — the "Start breakdown" button stays disabled and the
missing field is highlighted. Do NOT guess the character, the
voice, the assets, the premise, or the cliffhanger. Do NOT build
new pickers: reuse the existing Character Swap character picker,
the existing Swap UGC voice picker, and the existing asset
library / search / import paths exactly as they are.

## Approval gates (hard stops, show them in the UI)

0. Idea + character + voice + assets picked → breakdown / arc.
   No arc without all three picked.
1. Reference breakdown + character bible approved → arc written.
2. Arc approved → Episode 1 script written.
3. Episode script + cost + reference photo approved → Scene 1
   first frame generated.
4. Scene 1 frame reviewed at phone size → next scene, one at a time.
5. Episode render reviewed frame-by-frame at phone size → publish
   decision by Matt only.

### Step 2 — Reference breakdown + character lock (gate: no arc without an approved breakdown)

On "Start breakdown", analyze the reference video and show the
results in the app:
- Hook (first 2s, exact on-screen text + what the viewer sees)
- Setting, framing, lighting, camera
- Character (look, clothes, expression, movement, voice)
- Props in frame, in order of prominence, with exact names
- Captions, exact text + timing
- Sound / audio (exact lines)
- Structure, beat by beat, second by second, with the joke / turn
- Why it worked (public stats + what the audience reacted to —
  no invented numbers)

Save this as a one-page reference sheet on the project. The
character bible + prop list + setting from this sheet are LOCKED
for the whole series. Any episode that changes a locked item must
flag the change and get Matt's approval first.

### Step 3 — Episode arc (gate: no episode script without an approved arc)

Write the arc first, show it for approval, then write episodes one
at a time:
- Episode 1: same setup as the original, one clear flip. Ends on a
  question / cliffhanger.
- Middle episode(s): the complication. One new problem only.
- Final episode: the payoff / confrontation. Resolves the flip from
  Episode 1. No new characters in the final episode unless approved
  in the arc.

Each episode gets one line: premise + cliffhanger (or payoff).
Matt approves the arc before any episode script is written.

### Step 4 — Episode script, one at a time (gate: no generation without an approved script + cost + reference photo)

For ONE episode at a time, show the full script with the same
field-by-field contract as Pain Point Director, enforced by the
same validator:
- Hook = exact spoken line, ~7 words max (not a description)
- Beat = one-word label only
- Voiceover = exact speakable words (not an outline)
- Shot = concrete visual (what is in frame, camera, framing)
- On-screen text = exact words, ≤8 words, first 2s only for the
  hook; validator REJECTS empty on-screen text on any beat that
  needs it
- Captions on every beat, timed second-by-second
- Sound direction per beat
- First-frame prompt per scene: locked character + locked props +
  locked setting + this scene's action

Also show: hook options (3, ranked, with why each works), and a
generation plan (model, template, reference photo — confirm cost +
reference photo with Matt before any paid generation).

## Generation — one scene at a time (this is the fix, do not batch)

This rule is mandatory and is the point of this mode. The previous
Director run stalled after 2 first frames because generation was
treated as a batch.

1. Generate Scene 1 first frame ONLY. Stop. Show it to Matt at
   phone size. Check: same character? same setting? same props?
   If any locked item is wrong, re-roll Scene 1 only — do not
   generate the rest on a wrong frame.
2. Only after Matt approves Scene 1, generate the next scene's
   first frame. One scene, one approval, in order. Never batch.
3. Each scene's video is generated from its own approved first
   frame. Cost is confirmed per scene before generation.
4. If a generation fails or stalls, show which scene, what was
   attempted, and what it cost — do not silently skip it and move
   on. A missing scene is a missing scene, not a completed episode.

Add a visible per-scene checklist in the UI: Scene 1 frame
(pending / approved / failed), Scene 2 frame, etc., with cost per
scene. No "Generate all" button. No auto-advance past a failed or
unapproved scene.

No gate is skipped, no gate is assumed. If Matt hasn't approved a
gate, the director waits. (Full gate list is in Step 1 above.)

## First test (do not hardcode this as the only case)

The first Micro Drama Director test is the ClipSavage beans/baloney
sequel: same AI baby, same store counter, Campbell's Pork & Beans,
Bar-S Classic Bologna, Coca-Cola can, captions "PLEASE COME HOME" /
"I GOT BEANS AND BALONEY", 787k views / 47k shares. The brief form
must accept any reference video — do not hardcode this video, its
props, or its captions into the app.
