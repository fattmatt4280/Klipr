# REA Trace 002 — CapCut Web text animations (In / Out / Loop)

**Date:** 2026-11-17 · **Target:** https://www.capcut.com/editor (CapCut Web)
**Tool:** REA `rea-agents@6.9.0` (morluto/rea) · **For:** Klipr manual editor (Canvas)
**Verdict up front:** the model is now fully evidenced — including live, signed-in
observation. CapCut text animation is **not a motion system you author; it is a
library you select from**: every text layer gets three independent preset slots
(**In**, **Out**, **Loop**), each a named preset or None, plus **one shared
"In and out motion duration"** (default 0.5s) and an **Apply to all** checkbox.
There is no per-animation easing, delay, separate in/out duration, or
per-word/per-letter toggle; per-letter behaviour is baked into specific presets
only. Keyframes (Position / Scale / Rotation / Opacity) are the escape hatch
for custom motion. Klipr's 7 effects map onto this cleanly — 3 overlap
directly, 4 are gaps/differentiators (see §7).

---

## 1. What actually ran (commands + versions)

Same working setup as Trace 001 (`REAPORT.md` §1), reused verbatim — no
rebuilding needed:

| Item | Result |
|---|---|
| Node / npm | v24.22.1 / 10.9.4 |
| REA | `rea-agents@6.9.0` via `npx` |
| Chrome | Chrome for Testing 159.0.8154.6 in `~/workspace/.rea-chrome/` (stock `/opt/meta-chromium/chrome` still unusable — Hatch WebGL policy) |
| Proxy shim | `~/workspace/klipr/rea-capcut-timeline/rea-proxy-shim.js` on 127.0.0.1:18080 (unchanged since Trace 001; the `Connection: close` fix from Trace 001 is in the CONNECT handler) |
| REA browser env | `REA_BROWSER_NO_SANDBOX=true`; Chrome flags `--ignore-certificate-errors --use-angle=swiftshader --enable-unsafe-swiftshader --no-sandbox --headless=new --remote-debugging-port=9222` |
| `rea doctor` | Not re-run; same host as Trace 001 (healthy then) |

### REA calls that produced evidence (all in `evidence-text/`)

| Call | Result | Evidence |
|---|---|---|
| `rea list-browser-targets http://127.0.0.1:9222 --json` | OK | `list-targets-text.json` — `ev_3bfab2f2ff9c…`, confidence `observed`; target `80963532F0DD99C81DB160A7F353C76A`, `https://www.capcut.com/editor` |
| `rea inspect-web-page … --observation-ms 15000 --include-accessibility-text --include-json-body-shapes --include-console-text` (shell, before opening Text) | OK | `inspect-web-page-text.json` — `ev_e8123658eedc…`, confidence `observed`; **DOM 1732 nodes, a11y 559, scripts 99, resources 119**, network 0 in-window, console 5 |
| CDP click on the Text `menuitem` (own script, `/tmp/cdp-click-text.mjs`) | OK | Text panel opened behind the sign-in modal; panel shows **Text templates** + **Text effects** tabs. No `Add text` / `Animation` string in the unauthenticated DOM (0 hits) |
| `rea inspect-web-page … --observation-ms 10000` (Text panel open) | OK | `inspect-web-page-text-panel.json` — `ev_f55cce102134…`, confidence `observed`; **DOM 2824, a11y 1503, scripts 236, resources 300**, network 8, console 5. A11y nodes added: **Add body text**, **Next text templates**, **Title** |
| `rea capture-web-screenshot …` | OK | `screenshot-text.json` — `ev_accc9c7cc3eaa…`, 780×380 PNG, 41,102 bytes, SHA-256 `046f227db6fb4af3ea808086a6eb6b2dfd25be8e2185b685d565914babc0bf40`, captured 2026-11-17T09:58:37Z; image saved as `capcut-text-panel.png` |
| `rea analyze-web-bundle … --total-analysis-timeout-ms 600000 --detail summary --evidence_output web-bundle-text.evidence.json --view '{"kind":"web-bundle","collection":"inferences"}'` | **Timeout, partial observation retained** | `web-bundle-text.out` (36,775 B) + `web-bundle-text.evidence.json` (678,239 B) — parent `ev_13c68103943c5c…`; **234/243 scripts analysed**; inferences view first 64 of 1251 (all low-confidence endpoint candidates, none text-specific). Exit 1 (`provider_timeout` at the 600 s total deadline). See §6 |

### What was NOT done (bounds)

No login as Matt or anyone else **in this REA trace**; no credentials used by
the trace; no media uploaded; no file downloaded from CapCut's
asset/template libraries; no Pro/paywall bypass attempted; no source-code
recovery attempted (bundles inventoried by URL/chunk name only, never
decompiled). The signed-in observation in §2.2 was done separately by Matt
himself in a live browser (he typed his own credentials; no agent typed a
password) and is reported here as handed to this trace — this trace did not
touch that session, and did not block on it.

---

## 2. What was observed

### 2.1 The unauthenticated shell + Text panel — observed live (REA)

Screenshot (`capcut-text-panel.png`) + a11y trees agree:

- Left rail (unchanged from Trace 001): Media, Templates, Elements, Audio,
  **Text**, Captions, Transcript, Effects, Transitions, Filters, Brand kit.
- Clicking the **Text** `menuitem` (CDP, no login) opens the Text panel
  **behind** the "Welcome to CapCut" sign-in modal: tabs **Text templates**
  and **Text effects**; a11y adds **Add body text**, **Next text templates**,
  **Title**. The panel is real and mounted — DOM 1732 → 2824, a11y 559 →
  1503, scripts 99 → 236, resources 119 → 300.
- Opening the panel lazy-loads the text toolbar chunks (see §6) and fires
  one template-metadata request: `starling16-normal-us-ttp2.capcutapi.us/check_and_get_text/…`
  (observed in performance entries, not called by this trace).
- **Zero hits** for `Animation`, `Typewriter`, `Fade`, `Bounce`, `Loop`,
  `Preset` in the unauthenticated DOM. The Animation controls do not exist
  until a text clip exists and is selected — consistent with §2.2, where
  Animation is a right-inspector tab on a selected text clip.
- Fonts loaded with the panel: `AlbertSansLatin.woff2` (+ ext) from the
  CapCut CDN. The screenshot viewport is 780×380 (REA's capture viewport);
  the modal dominates the centre, the Text panel is visible at the left
  with Template tab + Basic + Trending.

### 2.2 Signed-in editor — observed live (Matt's own browser session, reported in)

Project "202611170458", test clip "Test" left in place, nothing
exported/published/deleted. **This is [LIVE] evidence, same weight as the
REA observations above.**

- **Text panel, 2 tabs:** **Templates** (20 categories: Trending, Pumpkin
  Spice, Classic, Hits, B.Duck, Nailoong, Free Fire, Icons, Title, Retro,
  Advertisement, Social media, Vlog, Tag, Chapter, Daily, Travel, Autumn,
  Life, Makeup) and **Effects** (9 categories). Both start with **Basic:
  "Add heading" and "Add body text"**.
- **Test clip:** orange clip on its own **dedicated text track** above the
  empty main media track, starts 00:00, **~3s default**, timeline total
  00:03:00. Preview shows large white "Test" centred. Text clips are
  independent clips on a dedicated text track; the timeline label **is the
  text content**; draggable trim handles at both ends; playhead reads
  00:00:00 | 00:03:00.
- **Basic inspector** (selected text clip): text field, Font Default,
  Size 20, Bold / Italic / Underline, alignment, font color, line spacing,
  Style **Fill / Stroke / Background / Shadow** with color swatches, **Glow
  toggle off**, Opacity 100%, Transform Scale 100% / Position X0 / Y0 /
  Rotate 0°, **"Apply to all"**.
- **Right inspector tabs:** Presets, Basic, Text to speech, AI avatars,
  **Animation**.
- **Animation panel, 3 tabs, NO Pro lock on any:** **In = 54 named + None,
  Out = 36 named + None, Loop = 68 named + None.**
  - Key **In** names: Zoom In, Slide Right, **Type 1, Type 3**, Pink
    Distortion, **Glitch Align, Glitch Assemble, Prism Glitch, Neon Glitch,
    Glitch Settle, Glitch Roll, Glitch Resolve, Glitch Waves, Letter Close,
    Letter Merge, Text Assembly, Text Build In**.
  - Key **Out** names: Slide Right/Left, Green/Blue Backspace, Dissolve,
    Blow Away, **Flicker Vanish**, Neon Delete, Cursor Erase/Delete.
  - Key **Loop** names: Pulse, Wave, Wobble, Tremble, **Color Glitch**,
    Dance, Jiggle, Jitter, **Font Cycle, Font Shock, Typography Loop, Text
    Jump Loop, 3D Text Flip**.
- **Timing controls: NO per-animation easing, delay, or separate in/out
  duration, and NO per-word/per-letter toggle.** Per-letter behaviour is
  built into specific animations only (Type 1 and Type 3 type letter by
  letter; Letter Close, Letter Merge, Text Assembly also letter-based).
  The **only** timing control is a single shared **"In and out motion
  duration"** field (number + slider, **default 0.5s**) applying to **both**
  In and Out, plus an "Apply to all" checkbox.
- **Playback verification:** Type 1 applied to "Test", duration temporarily
  set to 2.0s — at **00:01:03 the preview showed only "Te"**, confirming
  letter-by-letter typewriter. Duration restored to 0.5s default; clip left
  with Type 1 applied.
- **No Pro gate appeared anywhere in this trace.**

---

## 3. Sandbox artefacts (not CapCut behaviour)

1. **The 780×380 screenshot** is REA's capture viewport, not CapCut's
   layout — the editor is responsive; do not read anything into the narrow
   frame.
2. **The 6-node DOM stall and the WebGL2 gate** from Trace 001 §3 did not
   recur (shim fix + SwiftShader flags carried over); the shell mounted
   first time this trace.

---

## 4. Text-clip data-model sketch (for Klipr — inferred, see §5)

CapCut's model, from the signed-in observation + Trace 001's clip model.
This is the shape to copy, not CapCut's code:

```ts
type TextClip = {
  id: string;            // timeline clip instance (NOT the asset)
  trackId: string;       // dedicated text track (overlay track, free placement)
  start: number;         // seconds on the timeline
  duration: number;      // visible length; default ~3s; trim handles both ends
  content: string;       // the timeline label IS the content
  style: {
    font: string;        // "Default" unless changed
    size: number;        // 20 in the observed default
    bold: boolean; italic: boolean; underline: boolean;
    align: 'left' | 'center' | 'right';
    color: string; lineSpacing: number;
    fill?: Color; stroke?: Color; background?: Color; shadow?: Color;
    glow: boolean;       // toggle, off by default
    opacity: number;     // 0–100
  };
  transform: { scale: number; x: number; y: number; rotate: number };
  animation: {
    in: string | null;   // preset id, or None
    out: string | null;  // preset id, or None
    loop: string | null; // preset id, or None
    inOutDuration: number; // ONE shared duration for In and Out, default 0.5s
  };
  // Keyframes (escape hatch, §5): per-property lists of { t, value, easing }
  keyframes?: { position: KF[]; scale: KF[]; rotation: KF[]; opacity: KF[] };
};
```

Rules the model implies (all [LIVE] unless noted):

- A text layer is an **independent clip** on a **dedicated text track**,
  not an attribute of a video clip. It has its own start/duration and
  trims like any clip (Trace 001 §4 ops apply unchanged).
- **Style first, animate second:** font/size/color live under Basic;
  animation is a separate tab that only appears once the clip is selected.
- **One shared duration** for In and Out — not two sliders. Loop runs for
  the layer's full duration and has no duration of its own.
- **Per-letter is a property of the preset, not a toggle.** If the preset
  is letter-based (Type 1/3, Letter Close/Merge, Text Assembly), it types
  letter by letter; otherwise the whole block animates at once.
- **Apply to all** is a batch switch on both the Basic panel and the
  Animation panel — the same style/animation can be pushed to every text
  clip at once.

---

## 5. How animated text works in CapCut Web

**Confidence key:** **[LIVE]** = seen live (REA unauthenticated, or the
signed-in session reported in §2.2). **[DOC]** = CapCut's own site/docs.
**[GUIDE]** = independent guides (5+ agreeing). **[STATIC]** = REA's static
bundle analysis (chunk names + identifiers). **[UNKNOWN]** = not observed;
do not build on it.

### The three slots — [LIVE] + [DOC] + [GUIDE, unanimous]
Every text layer gets three independent animation slots. CapCut's own
resource pages: keep the text selected, open the **Animation** tab, apply
"In," "Out," or "Loop" effects. Guides agree on the split and on the fact
that they **stack**: one In + one Out + one Loop on the same layer at the
same time. Counts are [LIVE]: **In 54 + None, Out 36 + None, Loop 68 +
None** — 158 named presets total, none Pro-locked in this trace.
- **In** governs the entrance. The text is not on screen, then it is.
  (Typewriter, fade-in, flip-up, scale-up, glitch family.)
- **Out** governs the exit. Same idea in reverse. (Fade Out, Slide Right,
  Blow Away, Flicker Vanish, Cursor Erase.)
- **Loop** runs for the entire life of the layer. (Pulse, Wave, Wobble,
  Breathe, Font Cycle, Color Glitch.) A loop on a full sentence gets
  tiring to read — [GUIDE] recommends one looping headline per video max.

### Duration — [LIVE] + [GUIDE]
One shared **"In and out motion duration"** number + slider, **default
0.5s**, applying to both In and Out. [GUIDE] calls the duration slider
"the single control most people never touch, and the one that separates a
title that lands from a title that feels twitchy" — presets ship tuned for
short-form defaults (fast); stretch to breathe, compress to snap. The
layer's own duration (how long the words stay on screen) is a separate
decision from the animation duration (how much of that time is spent
entering/leaving) — [DOC] warns a long entrance can leave too little time
to read a four-second label.

### Presets are whole-block; per-letter is baked in — [LIVE] + [GUIDE]
The preset animates the **whole text layer**. [GUIDE] is explicit: "What
CapCut does not expose is per-character or per-element authoring inside
the preset itself." The exception is presets whose *definition* is
letter-based — [LIVE] Type 1 and Type 3 type letter by letter (verified:
"Te" at 1.03s of a 2.0s Type 1), as do Letter Close, Letter Merge and
Text Assembly. There is **no toggle** to make an arbitrary preset
per-letter. Workaround when a preset isn't letter-based: split the word
into separate one-letter text clips, or separate text layers per word and
offset them on the timeline ([GUIDE] kinetic-typography recipe).

### Keyframes — the escape hatch — [DOC] + [GUIDE]
CapCut's official keyframe guide lists **Position, Scale, Rotation and
Opacity** as properties that can change over time (plus effect keyframes
on PC). Diamond icon beside each property in the right panel; move the
playhead, change the value, CapCut interpolates. [DOC] names **Ease In
and Ease Out** options to smooth transitions; [GUIDE] adds right-click →
Curve/Easing presets (Ease In, Ease Out, Ease In-Out, custom Bezier on
desktop Pro) and warns mobile interpolates **linearly** by default, which
reads robotic. Keyframes act on the **whole text block**, never on
individual characters. [GUIDE] notes some template elements, grouped
clips and special assets do **not** support keyframes, and on some builds
the Animation tab is missing on template text — use a default text layer
instead. Web keyframe support is element-dependent ([GUIDE]: CapCut's
keyframe page lists Position/Scale/Rotation/Shape/Opacity/Color as
possible parameters, but the selected element may expose only some).

### Text templates vs Animation — [LIVE] + [DOC] + [GUIDE]
Two different jobs, and searching for one lands you in the other:
- **Text templates** (Text panel → Templates, 20 categories [LIVE]):
  ready-made animated titles with pre-applied fonts, colors **and**
  animations. Pick one, replace the placeholder words. [DOC]: "adding an
  animated text template to the timeline, swapping in your words, and
  adjusting its duration, position, size and appearance."
- **Animation** (selected text clip → Animation tab): the In/Out/Loop
  preset library applied to your own text. Style first (Basic tab), then
  animate — changing the font after tuning timing means retuning timing.
- **Text effects** (Text panel → Effects, 9 categories [LIVE]) are the
  frozen look — font, size, color, 3D treatment — "Nothing here moves"
  ([GUIDE]).

### Auto captions — [GUIDE]
One animation applied to **all** captions at once ("Apply to all main
captions"); you **cannot** assign different animations to individual
caption blocks; entrance effects only, no exit animations; some presets
override font/color settings. Manual text layers are the only route to
per-layer animation.

### Preview sync — [LIVE] + [GUIDE]
The preview shows the frame under the playhead and updates in real time
as you scrub or edit — same rule as Trace 001 §5. The animation is
judged on the actual sentence at normal speed: "preview several presets
on the actual sentence" and "play from before the layer appears until
after it disappears" ([GUIDE]). The Type 1 verification in §2.2 was done
exactly this way.

### Free vs Pro (text animation) — [LIVE] + [GUIDE]
The Animation panel and the full preset library observed here are
**Standard (free)** — no Pro lock on any of the 158 presets in this
trace. [GUIDE] notes some templates/effects sit behind the paid tier and
that what is gated changes over time; check before planning around a
specific template.

### What is server-side / unknown — [UNKNOWN]
- Template/thumbnail content (fetched from `starling…capcutapi.us` on
  panel open), cloud sync, AI tools (Text to speech, AI avatars tabs
  were present but not opened), and web export rendering.
- The preset definitions themselves (easing curves, per-letter stagger
  timings, glitch burst parameters) — none observed; the counts and names
  are [LIVE], the internals are not.
- Whether the web Animation panel exposes keyframe diamonds the way
  desktop does, and whether web honours the same easing presets.
- **Static architecture (from §6, [STATIC]):** text code is split into
  sider-menu preload manifests (`text`, `text-edit`) and toolbar panels
  (`text-basic`, `text-secondary`, `text-template`, `text-tracking`) plus
  `effect-basic` and `timeline/ai-font-loading`. The animation presets
  themselves were not recovered (no decompilation).

---

## 6. REA bundle analysis (attempt — timed out, partial observation retained)

`rea analyze-web-bundle http://127.0.0.1:9222 80963532F0DD99C81DB160A7F353C76A
--allowed-origins https://www.capcut.com
--allowed-origins https://sf16-web-tos-buz.capcutcdn-us.com
--observation-ms 5000 --command-timeout-ms 60000
--total-analysis-timeout-ms 600000 --detail summary
--evidence_output web-bundle-text.evidence.json
--view '{"kind":"web-bundle","collection":"inferences"}' --json`

Hit the 600 s total deadline (`provider_timeout`, exit 1) — same wall as
Trace 001, even with the doubled budget. What it captured before cancelling
is real evidence (parent `ev_13c68103943c5c…`, partial view
`ev_48c3f6944924…`, completeness `partial`):

- **243 scripts observed, 234 analysed.** 9 scripts timed out / unknown
  (explicit unknowns in the evidence).
- **Inferences view, first 64 of 1251 examined** — all low-confidence
  endpoint candidates (`/space_check_copy`, `/copy`, `/query_process`,
  `/get_share_info`, …); none text-specific in the first page. REA's own
  limitation applies: bare-string HTTP-method calls are unreliable, and
  URL-shaped strings do not prove a network call. **Do not call any of
  these.**
- **Text chunks confirmed present among the captured source artifacts**
  (by name in the evidence bundle — inventory only, no decompilation):
  `text-basic`, `text-secondary`, `text-template`, `text-tracking`,
  `ai-font-loading`. Their sizes are not recorded in the bundle record
  (artifacts carry SHA-256 + bytes only, no URLs).
- **Module inventory (from Trace 001's bundle + this run's live resource
  list):**

  | Chunk | Role (inferred from name + when it loads) |
  |---|---|
  | `async/sider-menu/text__chunks_preload.*.js` | Text panel lazy-load manifest |
  | `async/sider-menu/text-edit__chunks_preload.*.js` | Text-edit panel lazy-load manifest |
  | `async/toolbar/text-basic.*.js` | Basic text toolbar (font/size/color/style) — loaded when the Text panel opens |
  | `async/toolbar/text-secondary.*.js` | Secondary text toolbar — loaded with the panel |
  | `async/toolbar/text-template.*.js` | Text templates browser — loaded with the panel |
  | `async/toolbar/text-tracking.*.js` | Text tracking (motion tracking for text) — loaded with the panel |
  | `async/toolbar/effect-basic.*.js` | Effects toolbar |
  | `async/timeline/ai-font-loading.*.js` (5,527 B) | Font loading for the timeline |
  | `async/sider-menu/effect__chunks_preload.*.js` | Effects panel manifest |
  | `async/sider-menu/caption__chunks_preload.*.js` | Captions panel manifest |

  The animation-preset definitions were **not** recovered — they live
  inside these chunks (most plausibly `text-basic` / `text-secondary`),
  and this trace does not decompile. The live counts/names in §2.2 are
  the evidence for the preset library, not the bundle.
- **Lesson (repeated from Trace 001):** `analyze-web-bundle` on a
  ~243-script app does not finish in 600 s. Future traces should scope
  by loading only the needed panel first (as done here — the text chunks
  were in the capture because the Text panel was open), and should treat
  the inferences view as endpoint inventory, not as the route to preset
  definitions.

---

## 7. Mapping to Klipr's 7 effects (overlap / gap / new idea)

Klipr's effects (spec: `docs/TEXT-ANIMATION-SPEC.md`, bible:
`docs/EFFECTS-BIBLE.md`): Layered / Shuffle / Flicker / Glitch /
Typewriter / Scoreboard / Word pop. Fonts: The Sidestream Block Heavy +
Don Graffiti. Manual editor (Canvas) is the lane.

| Klipr effect | CapCut equivalent | Verdict |
|---|---|---|
| **Layered** — block word + script accent, flat overlapping lower half, script slides in left / out right | No single preset. CapCut users stack two text layers manually and slide one. | **GAP / differentiator.** Klipr's preset-ized version (two fonts, one preset, one motion) is something CapCut makes you build by hand. Keep it — and give it an In slot (slide) in the new model. |
| **Shuffle** — same word, font swaps every 6 frames (0.2s) | **Loop: Font Cycle, Font Shock** [LIVE] — CapCut cycles fonts as a Loop preset. | **DIRECT OVERLAP.** CapCut already ships this shape. Klipr's 6-frame hold is a specific tuning of Font Cycle. Map Shuffle → Loop slot; keep the 0.2s hold as the default. |
| **Flicker** — text on/off every other frame + glow | **Flicker** preset (In/Loop per guides) + Out **Flicker Vanish** [LIVE]. Glow is a **separate Style toggle** in CapCut, not part of the preset. | **OVERLAP on mechanism, gap on packaging.** CapCut's flicker is whole-block; Klipr bundles flicker + glow + the layered "&" into one preset. Map Flicker → Loop slot, keep Glow as a style toggle (mirrors CapCut's own split). |
| **Glitch** — clean most of the time, random brief bursts: RGB split ±22px + jitter + ghost + torn slice + static | **Whole Glitch family** [LIVE]: In — Glitch Align, Glitch Assemble, Prism Glitch, Neon Glitch, Glitch Settle, Glitch Roll, Glitch Resolve, Glitch Waves; Loop — Color Glitch. | **OVERLAP on look, GAP on rhythm.** CapCut's glitches are continuous one-shot animations; none is a *burst rhythm* (clean ~3s, burst ~0.5s, random). Klipr's burst knob is the differentiator. Map Glitch → In slot, keep the burst/gap knobs. |
| **Typewriter** — 1 char per ~0.15s + "_" cursor, verdict lines pop after | **Type 1 / Type 3** [LIVE] — letter-by-letter, **verified live** ("Te" at 1.03s of a 2.0s Type 1). | **DIRECT OVERLAP.** CapCut ships the reveal. Klipr's additions are the **"_" cursor** and the **verdict-lines pop** after the title — neither is a CapCut preset. Map Typewriter → In slot, keep cursor + verdict as the Klipr layer on top. |
| **Scoreboard** — two-column Worth/Waste headers, item previews centred then lands in its column | **No CapCut equivalent.** It is a layout + sequence, not an animation preset. Closest: two text layers + Pop per item, done manually. | **GAP / differentiator.** Nothing in CapCut's 158 presets does this. Keep as a Klipr-only composition; in the new model it is a multi-layer preset (headers + item layers, each with an In pop). |
| **Word pop** — one lowercase serif word per ~0.45s beat, gaps with no word | **No per-word preset.** Closest: separate layers + Pop/Slide per layer, or auto-captions word-by-word (one animation for all, entrance only). | **GAP / differentiator.** CapCut makes you hand-build per-word timing with separate layers; Klipr's word-timed preset automates it. Map Word pop → In slot applied per word-layer (the model already supports this — one preset per layer). |

**Net:** CapCut's library is wider (158 presets) but shallower — one preset,
one block, one duration. Klipr's 7 are narrower but deeper (compositions,
burst rhythm, cursors, verdicts, word timing). The structural gap is not
any single effect — it is the **slot model**: Klipr's effects are fixed
single presets, CapCut's are composable In + Out + Loop on every layer.
That is the P0.

---

## 8. Klipr implementation spec (prioritised)

Current Klipr state (from Trace 001 §7 + `docs/TEXT-ANIMATION-SPEC.md`):
manual editor with a timeline that already loads multiple images/videos;
seven text-effect presets specced (Layered / Shuffle / Flicker / Glitch /
Typewriter / Scoreboard / Word pop) as preset entries in the editor's
effects library; fonts loaded via FontFace API. Auto render is photos +
zoom only, no text yet. Do not rebuild any of that.

### P0 — Three-slot animation model for text layers (the Lovable prompt below; do this first)
1. **Every text layer gets three animation slots:** `animation.in`,
   `animation.out`, `animation.loop` — each a preset id or None. The
   existing 7 effects become preset entries that plug into slots:
   Typewriter → In; Shuffle → Loop; Flicker → Loop; Glitch → In;
   Layered (slide) → In; Word pop → In (per word-layer); Scoreboard
   items → In (pop).
2. **One shared "In and out motion duration"** (number + slider, default
   0.5s) applying to both In and Out. Loop runs for the layer's full
   duration and has no duration of its own.
3. **Animation panel appears only when a text clip is selected**, with
   three tabs (In / Out / Loop) and a None option in each. With nothing
   selected, the panel is hidden — same rule as CapCut.
4. **Apply to all** checkbox: pushes the selected layer's animation (and
   style) to every text clip in the project.
5. **Preview sync:** the animation plays in the Canvas preview as the
   playhead scrubs/plays, using the same playhead state as the timeline
   (Trace 001 P0). A long In must visibly eat into the layer's readable
   time — show the In/Out spans on the text clip in the timeline.

### P1 — Keyframe escape hatch (next prompt, not this one)
Position / Scale / Rotation / Opacity keyframes on a text layer (diamond
per property, playhead-driven), with Ease In / Ease Out / Ease In-Out
easing. Whole-block only; no per-character keyframes. This is CapCut's
second system and the only route to custom paths Klipr's presets can't do.

### P2 — Per-letter presets (after P1)
Typewriter's letter-by-letter reveal is already in the spec; generalise
it as a preset property (`unit: 'block' | 'letter' | 'word'`) so future
presets can declare letter/word behaviour instead of Klipr hard-coding it
per effect. Do **not** add a per-letter toggle to arbitrary presets —
CapCut doesn't have one, and it would be a support trap.

### P3 — Later
Text templates browser (CapCut's 20 categories are a content library,
not a code problem — needs template assets, not editor work); auto-caption
animation (one animation for all captions, entrance only); Glitch burst
rhythm knobs exposed in the preset UI (burst 0.5s / gap 3s as editable
defaults, not hardcoded).

### Explicitly out of scope for the text-animation work
Transitions, filters, auto-captions, templates, cloud export, Auto
render text — those are separate REA traces / prompts. No new server
routes; no changes to Auto render, Voicebox, posting, or metrics.

---

## 9. Ready-to-paste Lovable prompt — P0 three-slot animation model (highest-value gap)

> Paste this into Lovable as-is. It covers exactly one thing: giving every
> text layer in the manual editor CapCut's In / Out / Loop animation model,
> with Klipr's 7 effects plugged into it. Nothing else.

```
Klipr manual editor — P0: three-slot text animation (In / Out / Loop).

WHAT ALREADY EXISTS (do not rebuild or break)
- Manual editor with a timeline that already loads multiple images and videos.
- Text layers exist as independent clips on their own track. Each text clip
  has content (its timeline label), font, size, bold/italic/underline,
  alignment, color, line spacing, and transform (scale / position / rotation).
- Seven text effects already specced as preset entries in the effects
  library: Layered, Shuffle, Flicker, Glitch, Typewriter, Scoreboard,
  Word pop. Fonts load via the FontFace API (The Sidestream Block Heavy +
  Don Graffiti).
- Saves go to Supabase for instant display, with a background save to the
  Contabo server. Keep that split exactly as it is.
- Completed blueprints are frozen. Editing a finished video means making a
  new version of it, never editing the frozen original.
- Auth/token handling stays as it is. Do not invent new server endpoints.
  Do not change the API base URL.

THE MODEL (single source of truth — implement exactly this)
- Every text clip gets: animation: { in: string | null, out: string | null,
  loop: string | null, inOutDuration: number }.
- in / out / loop are preset ids, or null for None. inOutDuration is ONE
  shared duration (seconds, default 0.5) that applies to BOTH the In and
  the Out animation. Loop runs for the text clip's full duration and has
  no duration of its own.
- Map the existing 7 effects into slots — do not invent new effects:
  Typewriter -> In. Shuffle -> Loop. Flicker -> Loop. Glitch -> In.
  Layered (script slide) -> In. Word pop -> In, applied per word-layer.
  Scoreboard items -> In (pop), headers stay static.
- Keep each effect's existing behaviour (timings, glow, cursor, burst
  rhythm) exactly as specced. This prompt only changes HOW effects are
  chosen and combined, not what they look like.

1 — ANIMATION PANEL (only when a text clip is selected)
- With no text clip selected, there is no Animation panel.
- With a text clip selected, show an Animation panel with three tabs:
  In, Out, Loop. Each tab lists its presets plus None at the top.
- Picking a preset in one tab never clears the other two tabs. A layer
  can have an In, an Out and a Loop all at once.
- Under the tabs, one shared control: "In and out motion duration"
  (number field + slider, default 0.5s). It drives both In and Out.
- An "Apply to all" checkbox: when checked, the selected clip's animation
  (all three slots + duration) is copied to every text clip in the project.

2 — PREVIEW SYNC
- The animation plays in the Canvas preview as the playhead scrubs or
  plays, using the same playhead state as the timeline.
- Scrubbing into the middle of a text clip shows the animation state at
  that exact time (e.g. mid-Typewriter shows only the letters typed so far).
- On the timeline, shade the In span at the start of the text clip and
  the Out span at its end, so a long entrance visibly eats into the
  readable time.

3 — PRESET BEHAVIOUR (unchanged, just slotted)
- Typewriter (In): reveals one character at a time (~0.15s per char)
  with a trailing "_" cursor.
- Shuffle (Loop): same word, font swaps every 6 frames (0.2s hold),
  position/size/color fixed.
- Flicker (Loop): opacity 100/0 alternating per frame + glow.
- Glitch (In): word sits clean, then brief random bursts — RGB split
  with fast jitter + ghost + torn slice + static noise — then clean again.
- Layered (In): script accent slides in from the left, settles against
  the block word's bottom edge, slides out to the right.
- Word pop (In, per word-layer): one word pops centre-frame per beat
  (~0.45s), gaps with no word.
- Scoreboard (In, per item-layer): item previews centred, then pops into
  its column.

OUT OF SCOPE FOR THIS PROMPT
No keyframes, no easing controls, no per-letter toggle, no text
templates browser, no captions animation, no filters, no transitions.
No changes to Auto render, Voicebox, posting, or metrics. No new server
routes.

DONE WHEN
- I can select a text clip, pick Typewriter in In and Flicker in Loop,
  and see both play together in the preview.
- I can set the shared duration to 2.0s, scrub to 1s into the clip, and
  see Typewriter only part-way through the word.
- I can set In to None and keep the Loop, and vice versa.
- "Apply to all" copies the animation to every text clip in the project.
- Trimming, splitting and reordering a text clip keep its animation
  attached, and everything saves with the draft (Supabase instant display,
  background server save, as today).
```

---

## 10. Evidence files

- `REAPORT-TEXT-ANIMATIONS.md` (this file)
- `evidence-text/list-targets-text.json` — REA `ev_3bfab2f2ff9c…` (target `80963532…`, `https://www.capcut.com/editor`)
- `evidence-text/inspect-web-page-text.json` — REA `ev_e8123658eedc…` (shell: 1732 DOM / 559 a11y / 99 scripts / 119 resources)
- `evidence-text/inspect-web-page-text-panel.json` — REA `ev_f55cce102134…` (Text panel open: 2824 DOM / 1503 a11y / 236 scripts / 300 resources; network 8)
- `evidence-text/screenshot-text.json` + `evidence-text/capcut-text-panel.png` — REA `ev_accc9c7cc3eaa…`, 780×380 PNG, 41,102 bytes
- `evidence-text/web-bundle-text.out` — REA timeout envelope + partial inferences view (`ev_48c3f6944924…`, 64 of 1251 examined)
- `evidence-text/web-bundle-text.evidence.json` — REA parent `ev_13c68103943c5c…`, 678,239 bytes; 234/243 scripts analysed
- `evidence-text/web-bundle-text.err` — empty (no stderr from the bundle run)
- `rea-proxy-shim.js` — in `~/workspace/klipr/rea-capcut-timeline/` (reused from Trace 001; reads the egress proxy from the live env, never logs credentials)

## 11. Open questions / next traces

1. **Transitions & effects** — next REA trace; same constraint as this
   one (needs a signed-in session with a clip, so likely Matt driving the
   browser or a test account; do not use Matt's account).
2. **Auto-captions** — same constraint as (1); the [GUIDE] claims (one
   animation for all, entrance only) are the working hypothesis until a
   live check.
3. **Keyframe diamonds on web** — [UNKNOWN]: whether CapCut Web exposes
   the diamond-per-property keyframe UI and easing curves the way desktop
   does. A signed-in follow-up could settle it in one look.
4. **Preset internals** — easing curves, per-letter stagger timings,
   glitch burst parameters were not observed and are not in this spec;
   Klipr keeps its own tuned numbers (0.15s/char Typewriter, 6-frame
   Shuffle hold, 0.5s/3s Glitch rhythm) until a live check says otherwise.
5. **REA `analyze-web-bundle` in this sandbox** — does not finish on a
   ~243-script app in 600 s; the inferences view is endpoint inventory,
   not preset definitions. The CDP path (`inspect-web-page`,
   `capture-web-screenshot`) plus a signed-in browser session is the route
   that actually answers feature questions — this trace is the proof.
