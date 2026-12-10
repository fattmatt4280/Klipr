# Micro Drama Director — sub-director spec v0.1 (draft for Matt, 2026-11-30)

A sub-director under Klipr Director. The existing Director stays as-is,
relabeled **Pain Point Director** — pain-point research first, then an ad
script. This one is different: **no pain-point research, no product, no
ad.** It is self-directed from the user's idea — Matt gives the idea in
his own words, the director expands it into a micro-drama.

Use it for: ClipSavage sequels, character continuations, micro-drama
episodes (2-4 parts), and any entertainment video where the audience
already knows the character and the joke — all starting from the user's
idea, not from research.

## 0. What it is NOT

- Not the Pain Point Director. Do not mine Google / Reddit pain points.
  Do not score themes. Do not write an ad angle. If the brief has a
  product to sell, stop — that belongs in Pain Point Director.
- Not a batch video generator. It never generates all first frames /
  all scenes in one go. That is exactly how the last run stalled after
  2 first frames.
- No script without a reference. No generation without Matt approving
  the script + the cost + the reference frame.

## 1. Intake (one brief, before any breakdown)

The director starts from the USER'S IDEA — that is the input, not
research. Matt writes / dictates the idea in his own words (one
sentence is enough, a paragraph is fine), and the director expands
it. No idea, no start.

The director never starts without these, in writing:
- The user's idea (required, in his words — e.g. "beans baby sequel,
  she came home and the beans are gone")
- Reference video (link and/or upload, optional but preferred when
  it is a sequel) — the proven original. For the first Micro Drama
  Director test: the beans/baloney AI-baby video,
  ClipSavage @clip.savage421, 787k views / 47k shares, ~8k followers
  from that one clip.
- Reference stats, if known (views / shares / comments / followers
  gained). No invented numbers — if a stat isn't known, say so.
- Character selection (required — see §1b): pick a saved character
  or create a custom one. The character bible is locked from this
  pick: who the character is, exact look, clothes, props, setting.
  Same character every episode.
- Voice selection (required — see §1b): pick the voice for this
  character. Same voice every episode unless Matt changes it.
- Asset upload / selection (required — see §1b): upload or select
  the reference still, prop / product photos, and any base clips.
  Assets are locked per episode once approved.
- Sequel / drama premise in one sentence (e.g. "She came home —
  now baby has to explain where the beans came from").
- Episode plan: how many parts (2-4), length per episode (9-15s,
  TikTok 9:16), and the cliffhanger for each episode except the last.
- Platform + placement (TikTok 9:16 default for ClipSavage),
  caption style (on-screen text ≤8 words, first 2s only for the hook),
  sound direction (original audio / trending sound — pick in-app so
  the platform links it, never baked in).
- Budget + cost ceiling for generation (confirm before any paid gen,
  default to $0 ffmpeg demo for tests).
- Constraints: AI label where required, no real-person likeness
  without consent, no invented claims.

If any of these is missing, the director asks for it — it does not
guess the character, the premise, or the cliffhanger.

## 1b. Character, voice, and assets (pick before the arc)

These three pickers are part of the brief — no arc, no script, no
generation without them. Reuse the existing pickers, do not build
new ones.

- **Character selection:** the SAME character picker as Character
  Swap — saved characters first, then free-text custom. Picking a
  character loads its bible (look, clothes, traits, outfit) into
  the brief and locks it for the series. A custom character must
  have a reference photo before the arc is written. Changing the
  character mid-series is a new bible + Matt's approval, not a
  silent swap.
- **Voice selection:** the SAME voice picker as Swap UGC — Voicebox
  voices (stock ElevenLabs / Qwen + Matt's customs, e.g. kratos2,
  fatt_matt). The picked voice is recorded on the episode/job and
  drives the dub step only, never the visual prompt text. No voice
  picked = no dub — keep the original audio, do not invent a voice.
  Voice-clone reference, where a clone is used, must be ONE
  continuous take, recorded with the energy the read needs.
- **Asset upload / selection:** upload a reference still / prop /
  product photo, or select from the existing assets — the asset
  library, Pixabay / Pexels search, or Import from link (same
  `fetchLinkAsset` path as the rest of the app). Uploaded assets
  persist on the project; selected assets are listed per episode
  with their source. The first-frame reference photo for Scene 1
  comes from these assets — confirm it with Matt before any paid
  generation.

## 2. Reference breakdown (the director's real job, for this mode)

Break down the ORIGINAL video first, shot by shot. Every sequel beat
must trace to something in the original — a prop, a line, a look, a
caption — or to the episode premise Matt approved. Nothing invented
that breaks continuity.

Capture, verbatim where it matters:
- Hook (first 2s, exact on-screen text + what the viewer sees)
- Setting, framing, lighting, camera (static / moving, shot size)
- Character: look, clothes, expression, movement, voice
- Props in frame, in order of prominence (e.g. Campbell's Pork &
  Beans can, Bar-S Classic Bologna pack, Coca-Cola can, store counter)
- Captions, exact text + timing (e.g. "PLEASE COME HOME" then
  "I GOT BEANS AND BALONEY")
- Sound / audio (original sound, music, voiceover — exact lines)
- Structure: beat by beat, second by second, with the joke / turn
- Why it worked (views / shares / comments if public, plus Matt's
  read: what the audience reacted to). No invented numbers.

Output: a one-page reference sheet saved to the project. The
character bible + prop list + setting from this sheet are LOCKED
for the whole series. Any episode that changes a locked item must
flag the change and get Matt's approval first.

## 3. Episode arc (before any episode script)

Write the arc first, approve it, then write episodes one at a time:
- Episode 1 (the sequel hook): same setup as the original, one clear
  flip. Ends on a question / cliffhanger.
- Middle episode(s): the complication. One new problem only — the
  beans are gone, someone ate them, baby has to explain, etc.
- Final episode: the payoff / confrontation. Resolves the flip from
  Episode 1. No new characters introduced in the final episode
  unless Matt approved them in the arc.

Each episode gets one line: premise + cliffhanger (or payoff).
Matt approves the arc before any episode script is written.

## 4. Script (real script, not a prompt — one episode at a time)

Every episode script is written for a human to read aloud, in the
character's voice (punchy, entertaining, never formal). Same
field-by-field contract as Pain Point Director, enforced by the
same validator:

- Hook = exact spoken line, ~7 words max (not a description of a hook)
- Beat = one-word label only (e.g. Hook / Setup / Flip / Cliffhanger)
- Voiceover = exact speakable words (not an outline, not "baby says
  something funny about beans")
- Shot = concrete visual (what is in frame, camera, framing)
- On-screen text = exact words, ≤8 words, first 2s only for the hook;
  validator REJECTS empty on-screen text on any beat that needs it
  (the Pain Point Director gap where Problem beat shipped empty)
- Captions on every beat, timed second-by-second
- Sound direction per beat
- First-frame prompt per scene: locked character + locked props +
  locked setting + this scene's action — written so the same first
  frame can be re-used as the reference for the next scene

Every episode ships with:
- Full script, timed second-by-second, with on-screen text and shot list
- Hook options (3, ranked, with why each works)
- Generation plan (model, template, character + voice + assets
  picked in §1b, reference photo — confirm cost + reference photo
  with Matt before any paid generation)

## 5. Generation (one scene at a time — this is the fix)

This is the rule that fixes the "only 2 first frames" failure:

1. Generate **Scene 1 first frame only**. Stop. Show it to Matt at
   phone size. Check: same baby? same counter? same beans / bologna /
   Coke? same clothes? If any locked item is wrong, re-roll Scene 1
   only — do not generate the rest on a wrong frame.
2. Only after Matt approves Scene 1, generate the next scene's first
   frame. One scene, one approval, in order. Never batch.
3. Each scene's video is generated from its own approved first frame.
   Cost is confirmed per scene before generation, never as a blind
   whole-episode total.
4. If a generation fails or stalls, say which scene, what was
   attempted, and what it cost — do not silently skip it and move on.
   A missing scene is a missing scene, not a completed episode.

## 6. Approval gates (hard stops)

0. Idea + character + voice + assets picked → breakdown / arc.
   No arc without all three picked.
1. Reference breakdown + character bible approved → arc written.
2. Arc approved → Episode 1 script written.
3. Episode script + cost + reference photo approved → Scene 1
   first frame generated.
4. Scene 1 frame reviewed at phone size → next scene, one at a time.
5. Episode render reviewed frame-by-frame at phone size → publish
   decision by Matt only.

No gate is skipped, no gate is assumed. If Matt hasn't approved a
gate, the director waits.

## 7. Where it lives — sub-director under Director

- Existing Director tab is relabeled **Pain Point Director** in the
  app. Nothing else about it changes — same Brief → Research →
  Script flow, same scorecard, same gates.
- New tab / mode next to it: **Micro Drama Director**. Idea → Reference
  breakdown (if a reference is given) → Arc → Script (one episode
  at a time) → Generation (one scene at a time).
- Both save to the existing project record, same as Pain Point
  Director. No new table unless no project record exists — then say
  so first.
- Both hand off to Manual / Auto editor through the exact existing
  path. Do not build a second editor.

Lovable prompt: `~/workspace/klipr/docs/LOVABLE-PROMPT-klipr-director-micro-drama.md`
Pain Point Director spec (unchanged except the label):
`~/workspace/klipr/docs/VIDEO-DIRECTOR.md`
