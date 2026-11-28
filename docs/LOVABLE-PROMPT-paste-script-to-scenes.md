# Lovable prompt — Klipr Studio: paste a timeline script, get timed scenes

Paste this into Lovable as-is. This adds ONE feature to the
existing Studio campaign concept page: a "Paste script" box that
turns a written timeline script into the concept's timed scenes.
It does NOT rebuild the editor, Studio, Director, or any server
endpoint.

## The problem it solves

Right now a Studio concept has a Script text box and scenes you
edit one by one, and Director hands off a script as a storyboard.
There is no way to paste a whole timeline script — `0-2s hook…
2-5s problem…` — and have Klipr split it into timed scenes.
Matt writes scripts that way, so add the paste path.

## Step 0 — inspect first, do not guess (mandatory)

Before writing any code, inspect what actually exists and report
it in your reply:
- The Studio campaign concept page (`src/routes/studio.campaigns.$id.tsx`)
  — where the Script textarea and the scenes list live, how a
  scene is edited (`setScene`), how it is saved (`updateConcept`),
  and how "Assemble & edit video" works (`scenesToProject`).
- The scene / concept shapes (`src/lib/studio-model.ts` —
  `sceneSchema` / `conceptSchema`, `normalizeScenes`,
  `scenesToProject`). Paste-script MUST produce scenes that fit
  those exact shapes, with the same field names, and MUST reuse
  `normalizeScenes` and `scenesToProject`. Do not invent a new
  scene shape, a new table, or a new handoff path.
- How the app already calls AI today (the same path Director /
  concept generation uses). The AI parse fallback (below) MUST
  reuse that exact path. Do NOT invent a new AI provider, key,
  or endpoint.
- How the manual editor receives a project today. Do not change
  it.

If any of the above does not exist in the live code, say so and
stop — do not guess a scene shape, a save path, or a parse API.

## What already exists (do not rebuild or break)

- Studio campaigns / concepts, Supabase storage, Director
  handoff (approved script → Studio concept), Manual editor
  timeline (trim / split / drag reorder / playhead sync),
  Import from link, asset search, Pixabay. Do not change any
  of them.
- Scene rules that already exist: each scene clamped to 1-15s,
  total matched to the concept length (`normalizeScenes`). Keep
  them exactly as they are.
- Auth / token handling stays as it is. No new Contabo server
  endpoints, no new Supabase tables, no new AI provider or key.

## Feature — "Paste script" on the concept page

Add a "Paste script" button / section on the Studio campaign
concept page, next to the Script box and the scenes list.

### 1. The paste box

A large textarea with a short format guide shown above it, and
an example the user can tap to load:

```
0-2s | VO: Wut up, I'm Fatt Matt. | TEXT: FATT MATT
2-5s | VO: This is the piece that took three sessions. | TEXT: 3 SESSIONS
5-9s | VO: Here's the healed result. | TEXT: HEALED
```

Rules for the box:
- One scene per line (blank lines ignored).
- A line may start with a timestamp range, in any of these
  forms: `0-2s`, `0:00-0:02`, `[0-2s]`, `0s-2s`. If no
  timestamp is given, split the concept's remaining duration
  evenly across the untimestamped lines.
- `VO:` / `Voiceover:` = the spoken line for that scene.
  If no `VO:` label, the plain text on the line IS the voiceover.
- `TEXT:` / `On-screen:` = on-screen text for that scene
  (≤6 words — if longer, keep it but flag it in the preview
  as "too long for on-screen, trim?").
- `VISUAL:` / `SHOT:` = what the viewer sees, if given.
  If no visual is given, leave `visual` as the voiceover
  text (shortened) and `image_prompt` empty — do not invent
  a visual.
- Lines starting with `#` are notes, not scenes — ignore them.

### 2. Parse (deterministic first, AI only as fallback)

- First, parse with plain code (regex / string split), not AI.
  The format above must parse without any AI call.
- If a pasted script does NOT match the format (no timestamps,
  no `VO:`/`TEXT:` labels, just paragraphs), offer one button:
  "Parse with AI". That uses the existing AI path (Step 0) with
  this instruction: split the script into scenes, keep the
  voiceover verbatim (do not rewrite it), pull on-screen text
  only from text the user marked or quoted, never invent a
  claim, a stat, or a line the user did not write, and return
  scenes in the exact `sceneSchema` shape. If the AI path is
  unavailable, say so and do not fake a parse.
- Never invent voiceover, on-screen text, claims, or visuals.
  If a field is missing, leave it empty and show it as missing
  in the preview.

### 3. Preview before applying (mandatory)

Do NOT apply the parse straight to the concept. Show a preview
table first, one row per scene:
- Time range, duration, voiceover, on-screen text, visual
- Any problem flagged on that row (missing timestamp, on-screen
  text too long, duration over 15s, total not matching the
  concept length)
- Each row editable in the preview (duration, voiceover,
  on-screen text, visual)

Show the total duration and how it compares to the concept
length. Run the preview through `normalizeScenes` and show the
adjusted durations, so what the user sees is what Assemble
will get.

Then two buttons:
- "Replace scenes with these" — replaces the concept's scenes
  (confirm first if scenes already exist, with the count shown).
- "Append to scenes" — adds them after the existing scenes.
- "Cancel" — discards the preview, changes nothing.

After applying, save through the existing `updateConcept` path
and return the user to the scenes list, with the new scenes
visible and editable as normal.

### 4. Then the existing flow, unchanged

From there, everything works as it does today: edit any scene,
then "Assemble & edit video" turns the scenes into an editor
project (`scenesToProject`, one clip per scene, on-screen text
timed to its scene). Director scripts can also be pasted here
— the Director handoff itself does not change.

## Out of scope for this prompt

- No changes to the Manual editor timeline, Auto render,
  Voicebox, posting, metrics, templates, asset search, Pixabay,
  Import from link, or Director (except that Director scripts
  can be pasted into this box).
- No auto-generation, no auto-publish, no rendering from the
  paste box itself. No new Contabo endpoints, no new Supabase
  tables, no new AI provider or key.
- No new text effects, transitions, or audio tools. No token
  or auth changes.
- No rewriting the user's voiceover. The parser keeps their
  words verbatim — AI parse only splits and labels, never
  rewrites.

## Done when

- A "Paste script" section exists on the Studio concept page,
  with the format guide + loadable example.
- Pasting the example (and the same format with `0:00-0:02`
  and `[0-2s]` timestamps) produces 3 timed scenes in the
  preview, with voiceover, on-screen text, and durations
  correct, and the total shown against the concept length.
- Pasting plain paragraphs with no timestamps offers "Parse
  with AI" through the existing AI path, and the result keeps
  the voiceover verbatim.
- Preview is editable, flags missing / too-long fields, and
  "Replace" (with confirm) and "Append" both save through the
  existing path and show the new scenes in the list.
- "Assemble & edit video" on the pasted scenes produces an
  editor project with one clip per scene and on-screen text
  timed to its scene, exactly as it does for generated concepts.
- All existing tests pass, with new tests for the parser
  (timestamp forms, VO/TEXT/VISUAL labels, untimestamped
  even split, notes ignored, on-screen too-long flag, total
  vs concept length) and for replace vs append.
- Existing Studio, Director handoff, editor, uploads,
  Import from link, and reference analysis all still work
  exactly as before.
