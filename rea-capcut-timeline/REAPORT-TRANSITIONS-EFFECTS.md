# REA Trace 003 — CapCut Web transitions + effects (+ filters)

**Date:** 2026-11-17 · **Target:** https://www.capcut.com/editor (CapCut Web, unauthenticated)
**Tool:** REA `rea-agents@6.9.0` (morluto/rea) · **For:** Klipr manual editor (Canvas)
**Verdict up front:** the library model is now fully evidenced live — every
panel opens unauthenticated and its categories + named presets are in the
accessibility tree. CapCut splits the job three ways: **transitions** live
*between* clips (a join object: preset + duration, borrowing frames from
both sides); **effects** live *on* clips as draggable timeline strips
(preset + start + duration + intensity, stackable); **filters** are a
per-clip look (preset + intensity). Klipr has none of the three yet — the
minimal model is a join object, an effect strip, and a per-clip look, all
driven by the same playhead/preview state as Traces 001/002. What was **not**
observed live is the attach itself (dragging a preset onto a join, setting
a duration, adjusting intensity) — that needs two clips in a signed-in
project, which was out of bounds. Those behaviours are built from CapCut's
own docs plus 5+ agreeing guides, labelled as such.

---

## 1. What actually ran (commands + versions)

Same working setup as Traces 001/002 (`REAPORT.md` §1,
`REAPORT-TEXT-ANIMATIONS.md` §1), reused verbatim — no rebuilding needed:

| Item | Result |
|---|---|
| Node / npm | v24.22.1 / 10.9.4 |
| REA | `rea-agents@6.9.0` via `npx` (not globally installed) |
| Chrome | Chrome for Testing 159.0.8154.6 in `~/workspace/.rea-chrome/` (stock `/opt/meta-chromium/chrome` still unusable — Hatch WebGL policy) |
| Proxy shim | `~/workspace/klipr/rea-capcut-timeline/rea-proxy-shim.js` on 127.0.0.1:18080 (unchanged; the `Connection: close` fix from Trace 001 is in the CONNECT handler) |
| REA browser env | `REA_BROWSER_NO_SANDBOX=true`; Chrome flags `--ignore-certificate-errors --use-angle=swiftshader --enable-unsafe-swiftshader --no-sandbox --headless=new --remote-debugging-port=9222` |
| `rea doctor` | Not re-run; same host as Traces 001/002 (healthy then) |

### REA calls that produced evidence (all in `evidence-transitions/`)

| Call | Result | Evidence |
|---|---|---|
| `rea list-browser-targets http://127.0.0.1:9222 --json` | OK | `list-targets-transitions.json` — `ev_665e05921ce0…`, confidence `observed`; target `17DE498A3088…`, `https://www.capcut.com/editor` |
| `rea inspect-web-page … --observation-ms 15000 --include-accessibility-text --include-json-body-shapes --include-console-text` (shell) | OK | `inspect-web-page-transitions.json` — `ev_165e0a68a93d…`, confidence `observed`; **DOM 1732, a11y 557, scripts 99, resources 119**, network 12, console 6 |
| CDP click on the **Transitions** `menuitem` (own script, `/tmp/cdp-click.mjs`) | OK | Transitions panel opened behind the sign-in modal |
| `rea inspect-web-page … --observation-ms 10000` (Transitions panel open) | OK | `inspect-web-page-transitions-panel.json` — `ev_a1479b5af553…`, confidence `observed`; **DOM 2709, a11y 1566, scripts 103**, network 0 in-window |
| CDP click on the **Effects** `menuitem` | OK | Effects panel opened; tabs **Video effects / Body effects** |
| `rea inspect-web-page … --observation-ms 10000` (Effects panel open) | OK | `inspect-web-page-effects-panel.json` — `ev_b0f0bb5d5b90…`, confidence `observed`; **DOM 4492, a11y 3040, scripts 108**, network 0 |
| CDP click on the **Body effects** `tab` | OK | Body effects categories loaded |
| `rea inspect-web-page … --observation-ms 10000` (Body effects open) | OK | `inspect-web-page-body-effects.json` — `ev_69904b6fa50b…`, confidence `observed`; **DOM 6206, a11y 2987, scripts 108** |
| CDP click on the **Filters** `menuitem` | OK | Filters panel opened |
| `rea inspect-web-page … --observation-ms 10000` (Filters panel open) | OK | `inspect-web-page-filters-panel.json` — `ev_f49893628d10…`, confidence `observed`; **DOM 7102, a11y 3982, scripts 109** |
| `rea capture-web-screenshot …` | OK | `screenshot-transitions.json` — `ev_6bf2e9cc5c41…`, 1440×700 PNG, 159,569 bytes, SHA-256 `c8bf23ca04111ebb31b89ab20ee7b2d998f40fa31cc22092b6c6a0b8c4dda874`, captured 2026-11-17T10:54:55Z; image saved as `capcut-transitions-effects-panel.png` |
| `rea analyze-javascript-application /tmp/rea-static-transitions --json` (3 fetched preload manifests, see §6) | OK | `analyze-js-transitions.json` — `ev_a5e003786c7e…`, confidence `derived`; **276 nodes, 349 edges** |
| `rea capture-browser-scenario` | **NOT attempted** | Known-unusable in this sandbox (Traces 001/002 §1: no proxy/cert options in the scenario contract) |

### What was NOT done (bounds)

No login as Matt or anyone else **in this REA trace**; no credentials used
by the trace; no media uploaded; no file downloaded from CapCut's
asset/template libraries; no Pro/paywall bypass attempted; no source-code
recovery attempted (bundles inventoried by URL/chunk name only, never
decompiled). Three preload manifests (`transition__`, `effect__`,
`filter__chunks_preload`, 28–42 KB each) were fetched by URL like any public
script and inventoried for chunk names + identifier counts only — the same
treatment as Trace 001's `checkBrowser`/`reportBlank`. The signed-in
session (Matt's own browser, project "202611170458", test "Test" text clip)
was **not** touched by this trace and nothing from it is claimed here; the
transition/effect attach behaviours in §5 are [DOC]/[GUIDE], not [LIVE].

---

## 2. What was observed (REA evidence, unauthenticated)

### 2.1 The shell + left rail — observed live

Identical to Traces 001/002: left rail Media, Templates, Elements, Audio,
Text, Captions, Transcript, **Effects, Transitions, Filters**, Brand kit;
"Welcome to CapCut" sign-in modal in the centre; empty timeline
00:00:00 / 00:00:00; 12 in-window network requests, all of them the same
`vesdk-lvapi-opt.worker` asset fetched repeatedly (a video-SDK worker —
the only network activity of the idle shell).

### 2.2 Transitions panel — observed live

Clicking the Transitions `menuitem` opens the panel **behind** the modal
(DOM 1732 → 2709, a11y 557 → 1566). Resources loaded with it:
`transition__chunks_preload.*.js` (29,258 B) + CSS, and a
`transition-tip.*.png` (81,498 B) — the onboarding tip image. Onboarding
tip text, [LIVE]: **"Drag and drop a transition between two clips on the
timeline."** (+ OK button).

**Categories (10, in DOM order):** Trending, Pumpkin Spice🍁, Classic,
Hits, B.Duck, Overlay, Light, Movement, 3D, Blur. Each category shows 10
named tiles + a "View all" link — **100 named transitions on the first
page** (tile names are real text in the accessibility tree, unlike the
text-template thumbnails in Trace 002 where names were baked into images):

| Category | Named transitions (10 each) |
|---|---|
| Trending | Color Glitch, White Flash, Stretch, Vertical Blur II, Memory 2, Split, Black Fade, Bottom Left II, CW Swirl, Vertical Blur |
| Pumpkin Spice | Terracotta, B.Duck Pumpkin, B.Duck Maple, Autumn Flare, Pumpkin Bomb, Jack O'Stickers 2, Pumpkin Murder, Pumpkin Shuffle, Autumn Wipe, Autumn Rush |
| Classic | Circle 2, Strobe, Flip II, Heart, Split, Superimpose, Blur, Open, Flip, Slide |
| Hit
...[truncated 15821 chars]| Category | Named transitions (10 each) |
|---|---|
| Trending | Color Glitch, White Flash, Stretch, Vertical Blur II, Memory 2, Split, Black Fade, Bottom Left II, CW Swirl, Vertical Blur |
| Pumpkin Spice | Terracotta, B.Duck Pumpkin, B.Duck Maple, Autumn Flare, Pumpkin Bomb, Jack O'Stickers 2, Pumpkin Murder, Pumpkin Shuffle, Autumn Wipe, Autumn Rush |
| Classic | Circle 2, Strobe, Flip II, Heart, Split, Superimpose, Blur, Open, Flip, Slide |
| Hits | Glare II, Cutout Flash, Ripped Outline, Negative Switching, Bubble Blur, Thermal Flash, Heat Rush, Fake Zoom, Heat Swipe, Stretch Left |
| B.Duck | B.Duck Dunk, B.Duck Berries, B.Duck Falling, B.Duck Snacks, B.Duck Bounce, B.Duck Maple, B.Duck Zoom, B.Duck Walk, B.Duck Race, B.Duck Pumpkin |
| Overlay | Grain Blend, Soft Drip Wipe, Smoke Shroud, Soft Blur Blend, Dissolve, Torn Edge Rise, Blink Cut, Light Bar Wipe, Dissolve II, Frame Zoom |
| Light | Blinding Flash, Neon Drip, Streak Flare, Glare, Gold Light Arc, Neon Drip Drop, Burn Flash Wipe, Glowburst, Ember Grid Wipe, Wavy Shake |
| Movement | Eagle Approach, Bear Sweep, Pinch Shrink, Bottom Right, Finger Zoom In, Undulating Warp, Branch Wipe, Top Left, Spiral Wipe, Soft Sweep |
| 3D | Fold Transition, Cursor Carousel, Grid Breakup, Accordion Wipe, Twist Strips, Box Swap, Tile Drop, Wind Up Spin, Radial Blast, Paper Burst |
| Blur | Angled Wipe, Block Overlap, Ink Bloom, Woosh, Zoom Smear, Watercolor Warp, Lateral Stretch, Mosaic, Jitter Cut, Smoke Roll |

Notes: names repeat across categories — "Split" is in Trending and
Classic; "B.Duck Pumpkin" and "B.Duck Maple" are in Pumpkin Spice and
B.Duck. Seasonal collections reuse presets; the library is a flat list
with many views, not 100 unique definitions. "Dissolve" sits in Overlay,
not Classic — do not assume a preset's category from its name.

### 2.3 Effects panel — Video effects tab — observed live

Clicking Effects opens the panel with two tabs: **Video effects** and
**Body effects**, plus a **"Search effects"** input. (DOM 2709 → 4492,
a11y 1566 → 3040 — panels stay mounted in the DOM once opened, so later
inspects contain earlier panels too; the diffing in §2.4/§2.5 accounts
for this.) Resources loaded: `effect__chunks_preload.*.js` (42,468 B).

**Video effects categories (10, in DOM order):** Trending, Black Friday,
Pumpkin Spice🍁, Classic, Hits, B.Duck, Intro & Outro, Wild Pics, Party,
Motion. **~95 named effect tiles on the first page**, in observed order
(grouped by the "View all" markers; see the mapping caveat below):

- **Trending / Black Friday region:** blur, Countdown, zoom lens, shake,
  retro, heart, glitter, dynamic, image noise, mosaic, Swing, Negative
  Graffiti, Garbled Graffiti, Monochrome Move, Chromatic Pulse, Dark
  Cinema, Dark Cinema, Money Blooms, Money Wind, Money Falling, Money
  Overlay, Dollar Rain, Money Rush
- **Pumpkin Spice region:** Desert Dust, Maple Rain, Sequin & Bokeh,
  Autumn Wind, Maple Rain, Maple Fall, Maple Burst, Maple Shimmer, Shove
  Leaves, Fallen Leaves
- **Classic region:** Swing, Blink, Six Screens, Strong Sharpen, Four
  Screens, Motion Blur, Cinema, Vertical Open, Nine Screens, Film Frame
- **Hits region:** Rolling Film, 5120 Opening, Floating Widgets, Grainy
  Crackle, Rubik Squares, Reel Burn, Trippy Nightmare, Flow Wide, Vintage
  Movement
- **B.Duck region:** B.Duck Tropical, B.Duck Likes, B.Duck Splat, B.Duck
  Pop Up, B.Duck Peeking, B.Duck Tennis, B.Duck Potion, B.Duck Soccer,
  B.Duck Jogging, B.Duck Hello
- **Intro & Outro region:** Faint Jitter, Grim Dust, 3-Shot Slam,
  Worldbuilding, Ice Shatters, Crowded Interview, Warped Jitter,
  High-Rise, Gallery Drop, Swipe-up Unlock
- **Wild Pics region:** Flex Cloning, Spin Unstack, Snapshot Impact,
  Purple Negative, Unreal, Heart Disco, Light Hearts, Shake, Color Flash,
  Shake 3
- **Party region:** Flicker, Black Flash, Flashing Frame
- **Motion region:** Swing, Box-in Swipe, Nailoong Printer, Triplet,
  Polaroid BG, CRT Flicker, Paparazzi Flash, Marker Mashup, Specific
  Focus, Freeze Time

**Mapping caveat [UNKNOWN]:** the flattened accessibility tree does not
let me assign every tile to its category with certainty. The B.Duck group
is unambiguous (names say so); the autumn group is almost certainly
Pumpkin Spice; the first 10 lowercase names (blur, Countdown, zoom lens,
shake, retro, heart, glitter, dynamic, image noise, mosaic) read like
**search hot-terms under "Search effects"**, not tiles — if so, Trending
is the 13 names that follow. Either way the inventory above is the
complete first-page list in observed order. Duplicates are in the library
itself: "Swing" appears in three groups, "Dark Cinema" twice in one
group, "Maple Rain" twice, "Shake" twice.

### 2.4 Effects panel — Body effects tab — observed live

Clicking the **Body effects** tab (role=`tab`) loads its own categories
(DOM 4492 → 6206). **Categories (10, in DOM order):** Trending, **Pro**,
Hits, Clone, Glowing lines, Stroke, Hallucination, Superpowers, Role,
Mood. **~70 unique tile names** recovered by diffing this inspect
against the Transitions/Effects inspects (the full ordered list is in
the evidence JSON; highlights below):

Clone Pull, Clone Snap, Clone Spring, Clone Sway 2, Colorama Clone 2,
Cute Outline, Departing Soul, Distorted Strip, Distorted Whirl, Divine
Clones, Dotted Outline, Electro Border 2, Eye Reflection, Face Glitch,
Fan Out, Faulty Frame, Figure Glare, Flame Outline 2, Flame Trails,
Fluorescent Kitty, Fragment Clone, Frame Scatter 2, Futuristic Lab 2,
Ghost, Heart Outline, Infinite Echoes, Laughing-crying, Light Trails,
Lightning Explosion, Love Outline, Musical Notes 2, Neon Figure,
One-way Shift, Paper Stroke, Partial Blur, Quick Cloning, Rainbow
Fluid, Rotary Cloning, Shape Trails, Shape Trails 2, Sparkly Danger,
Speed Streaks, Springy Clone, Star Trails, Stars Orbit, Stellar Aura,
Stellar Burst, Streamer Stroke, Technology 1, Tyndall Effect, Vibrant
Star Power, Violet Galaxy, Whirlpool — plus mood/role words (Angry,
Cool, Cute, Emotional, Happy, Like, Shy, Unfair) that belong to the
**Mood** and **Role** categories.

Two things to note: (1) **"Pro" is an entire category** here — a
Pro-gated collection exists inside Body effects, the only Pro marker
seen on any panel in these traces. (2) Body effects are organised by
what they do to a person (Clone, outlines, face, mood, role) — they
track the subject. That is a different engine from video effects, which
are frame-wide treatments.

### 2.5 Filters panel — observed live

Clicking Filters opens the panel (DOM 6206 → 7102, a11y 2987 → 3982).
Resources: `filter__chunks_preload.*.js` (28,246 B) + CSS.

**Categories (10, in DOM order):** Featured, Hits, Life, Landscape,
Portrait, Mono, Movies, Retro, Tools, Alternative. **~100 named filters**
on the first page (full list in the evidence JSON; highlights): 1980,
Amber Honey, Antique Exposure, April Tale, Autumn Brew, BW 1/2/3, Black
Forest, Bold Beach, Bold Pink, Clear, Clear Days, Coastal Cruise,
Coastal Dusk, Cold, Cozy Breeze, Cozy Vacation, Cream, Creamy Cyan,
Cyber Pink, Deep Blue Sky, Dunkirk, Eerie Green, Fade, Flower & Fire,
French Sun, Fuji, Gingerbread, HD Pet, Haunted Playground, Haunted
Shade, Hollywood Past, Honey Oak, Inception, Jazz, May, Mosaic Print,
Old Romantics, Pastel Pink, Peach Dusk, Pearl Glow, Phantom Green,
Picnic Whimsy, Pipe Dream, Polar Shades, Portra 400 Film, Red Tea,
Retro Summer, Robin Egg Blue, Roman Holiday, Scent, Sepia, Serene
Coast, Shade, Soft Bay, Soft Pink, Somber Picnic, Sparkling Sea, Spring
Fairy, Spring Tea, Summer Cherry, Summer Mood, Summer Soda, Summer
Splash, Sun Pop, Sun-kissed Drive, Sunlit Bronze, Sunset Glow, Tan,
Taro, Thermal Glow, Third St Sunset, Tokyo Romance, Tropical Pink, VHS
II, Vaporwave, Vibrant Yellow, Vintage Caramel, Warlock, Warm
Backlight, Warm Lantern, Warm Maple, Worn Print.

**Screenshot** (`capcut-transitions-effects-panel.png`, 1440×700) shows
the Filters panel visually and confirms the structure: Featured row
(Summer…, Pearl Glow, Sunlit Bro…, Sun Pop), Hits (Cream, Hollywood…,
Haunted P…, Burgundy), Life (Autumn, Deep Blue…, Clear Days, Honey O…),
Landscape (Shade, Portra 40…, Flower &…, Third St…), Portrait — each
tile a thumbnail image with the name underneath, truncated with "…",
and a "View all" link per category. The "Welcome to CapCut" modal
dominates the centre, as in Traces 001/002.

### 2.6 What the panels have in common — observed live

- **10 categories per panel, 10 tiles per category on the first page**
  (Transitions 100, Video effects ~95, Filters ~100, Body effects ~70
  recovered). Every category has a "View all" link — the first page is a
  shop window, not the whole library. A desktop guide claims ~3,467
  video effects in 22 categories on desktop vs the 10 categories seen
  here on web — **the web and desktop libraries differ**; do not quote
  desktop counts for the web build.
- **Seasonal collections repeat across panels** (Pumpkin Spice, B.Duck,
  Black Friday) — one library, many views.
- **No Pro lock was visible on the Transitions, Video effects, or
  Filters panels themselves** in the unauthenticated shell; the only Pro
  marker is the Body effects "Pro" category (§2.4) plus the usual Pro
  upsell banner.
- Panels are **lazy-loaded on first open** (preload manifest + toolbar
  chunks) and **stay mounted** once opened — later DOM snapshots contain
  earlier panels. Any future trace that counts DOM nodes must account
  for this accumulation.

---

## 3. Sandbox artefacts (not CapCut behaviour)

1. **The a11y tree contains every opened panel at once.** Counts grow
   (DOM 1732 → 2709 → 4492 → 6206 → 7102) because panels are never
   unmounted. The per-panel counts in §1 are deltas, not panel sizes.
   The truncated "…" names in the dumps are a second rendering of the
   same tiles (the tree lists each tile twice: full name, then truncated
   name) — counts in §2 use the first, full copy only.
2. **The 12 in-window network requests in the shell inspect** are the
   same `vesdk-lvapi-opt.worker` asset fetched 12 times — an idle-shell
   artefact, not 12 different calls.
3. **The 1440×700 screenshot** is REA's capture viewport, not CapCut's
   layout (same caveat as Trace 002).

---

## 4. Transition + effect + filter data-model sketch (for Klipr — inferred, see §5)

CapCut's model, from the live panels + [DOC]/[GUIDE] behaviour. This is
the shape to copy, not CapCut's code. It extends Trace 001 §4's
`Clip`/`Track`/`TimelineState` — a transition is a **join**, an effect
is a **strip**, a filter is a **per-clip look**:

```ts
type Transition = {
  id: string;
  leftClipId: string;    // clip before the cut
  rightClipId: string;   // clip after the cut
  presetId: string;      // library preset, e.g. 'dissolve'
  duration: number;      // seconds; default ~0.5s; max ~5s;
                         // clamped by the shorter clip's available handles
  // The join borrows frames: during `duration`, the tail of the left
  // clip and the head of the right clip overlap. Both clips need at
  // least duration/2 of unused source frames, or the transition refuses.
};
type EffectInstance = {
  id: string;
  clipId: string;        // the clip it is applied to
  kind: 'video' | 'body';
  presetId: string;      // library preset, e.g. 'color-glitch'
  start: number;         // seconds on the timeline (independent of clip start)
  duration: number;      // length of the effect strip; draggable edges
  intensity: number;     // 0–100; guides suggest default ~30–40
  params?: Record<string, number | string>; // per-preset knobs, e.g.
                         // motion blur: { blur, blend, direction, speed }
};
type FilterInstance = {
  id: string;
  clipId: string;
  presetId: string;      // e.g. 'portra-400'
  intensity: number;     // 0–100; same filter + strength on every shot
                         // for a consistent look
};
type TimelineState = {   // additions to Trace 001 §4
  transitions: Transition[];  // one per join, max (clips - 1) on a track
  effects: EffectInstance[];  // strips on a dedicated effects track
  filters: FilterInstance[];  // one per clip (a clip has at most one look)
};
```

Rules the model implies:

- A transition **is not a clip** — it has no track of its own. It hangs
  on the join between two adjacent clips on the same track, and it only
  exists while both clips are adjacent with no gap. Split a clip and the
  join (and its transition) moves with the cut; delete a clip and its
  transitions go with it.
- An effect **is a strip on its own track** (like a text clip in Trace
  002): it has its own start/duration, trims like any clip, and several
  can stack on the same video clip. Its duration is independent of the
  clip's duration — a 2s effect on a 10s clip is a burst, not a look.
- A filter **is an attribute of a clip**, not a strip: one look per clip,
  no start/duration of its own, intensity only. Changing the clip's trim
  does not change its filter.
- **Body effects are not in the v1 model.** They track the person in
  the frame (clone, outlines, face) — that needs segmentation/tracking
  Klipr's Canvas editor does not have. They are P1 at best (see §7).

---

## 5. How transitions / effects / filters work in CapCut Web

**Confidence key:** **[LIVE]** = seen live (REA unauthenticated).
**[DOC]** = CapCut's own site/docs. **[GUIDE]** = independent guides
(5+ agreeing). **[STATIC]** = REA's static analysis (chunk names +
identifiers). **[UNKNOWN]** = not observed; do not build on it.

### Transitions — [GUIDE, unanimous] + [LIVE] (panel + tip)
- **Where:** at the cut between two adjacent clips on the same track,
  with no gap. One clip alone gives you nothing to transition from.
- **How to add (web):** hover between the two clips and click the small
  transition icon at the cut; or open the Transitions panel and drag a
  preset onto the cut. [LIVE] tip: *"Drag and drop a transition between
  two clips on the timeline."* (Desktop: drag from the tab onto the cut.
  Mobile: tap the small white square at the cut.)
- **Duration:** a slider, or drag the edges of the transition marker on
  the timeline. Standard max **5s**. Typical: **0.3–0.5s** for energetic
  edits, **0.6–1.0s** for calm/cinematic. Guides warn CapCut's defaults
  are long — they are tuned to be visible in a preset thumbnail, not
  invisible in a finished video. Judge by playing from *before* the cut.
- **Apply to all:** the same transition between every clip, from the
  transition menu. [GUIDE]
- **Refusals:** a transition borrows frames from both sides, so a very
  short clip may refuse it — the fix is to lengthen the clip, not
  shorten the transition. Existing effects, animations or locked tracks
  can also block a transition. [GUIDE + CapCut troubleshooting]
- **Preview:** tap a preset to preview it on your footage instantly;
  judge the cut with audio on.

### Effects — [GUIDE, unanimous] + [LIVE] (panels + tabs)
- **How to add:** tap/click an effect and CapCut adds it at the
  **playhead position**; on web, drag the effect to the desired place
  on the timeline. It appears as a **coloured strip/bar on the timeline**
  (one guide says above the clip, another says beneath — platform
  variance; the strip exists in both accounts).
- **Duration:** drag the strip's edges to set when the effect starts and
  stops within the clip. Extend it across the full video for a
  throughout look, or keep it short for a burst at a key moment.
  [GUIDE] recommends short bursts at key moments over lengthy
  application.
- **Stacking:** multiple effects can layer on the same clip.
- **Intensity:** tap the strip to adjust intensity or remove it. Guides
  suggest starting at **30–40%** and going up only if needed; subtle
  reads more professional than maximum.
- **Per-preset params [DOC]:** some effects expose their own knobs.
  Motion blur (CapCut's own page): **Blur** and **Blend** degrees,
  direction (forward / backward / both), speed (1× / 2× / 4× / 6×).
  Not every preset has knobs — most are one-tap.
- **Video vs Body [DOC + GUIDE]:** video effects are frame-wide
  treatments (glitch, VHS, blur, light leaks, motion, distortion,
  glow); body effects are applied to people in the shot (clone,
  outlines, face glitch, smoothing, slim, make-up) and track the
  subject. [LIVE] the panel splits them into two tabs.
- **Keyframes [DOC + GUIDE]:** clip properties (Position, Scale,
  Rotation, Opacity) can be keyframed; effect keyframes exist on
  desktop Pro (Trace 002 §5). Web keyframe support is
  element-dependent — [UNKNOWN] for effects on web.

### Filters — [DOC] + [GUIDE] + [LIVE] (panel + screenshot)
- **The distinction, in CapCut's own words [DOC]:** *"A filter mainly
  changes the overall visual look, such as color or mood, while an
  effect can add motion, texture, transitions, or other visible
  changes."*
- **How to add:** click a filter to preview it on the clip, drag it
  onto the clip; adjust **intensity** in the right panel. One look per
  clip.
- **Consistency [GUIDE]:** a look only reads as a look if it is the
  same everywhere — same filter + strength on every shot; the biggest
  risk is different filters on neighbouring clips pushing skin tones in
  different directions.
- **Filter vs Adjust:** filters are preset looks; Adjust is the manual
  sliders (exposure, contrast, white balance). A filter is a starting
  point, not a correction — [GUIDE] warns against using a filter to fix
  a bad shot.

### Free vs Pro — [DOC] + [GUIDE] + [LIVE]
Basic cutting, trimming, merging, splitting, basic audio editing and
**selected filters, transitions and effects are Standard (free)**
(Trace 001 §5). Some transition presets/variants can require Pro
[GUIDE]. The Body effects **"Pro" category** [LIVE] is a Pro-gated
collection. 4K / 60fps / no-watermark exports can be Pro-gated. No Pro
lock was observed on the Transitions, Video effects or Filters panels
themselves in this trace.

### What is server-side / unknown — [UNKNOWN]
- Template/thumbnail content, cloud sync, AI tools, web export
  rendering, and the effect/transition/filter definitions themselves
  (easing curves, blend math, per-preset parameters) — none observed.
- Whether the web transition marker shows a duration readout, whether
  web honours "Apply to all" for transitions, and the exact default
  transition duration on web (guides give 0.3–1.0s as *good practice*,
  not CapCut's default).
- Whether web effects expose an intensity slider in the right panel the
  way desktop/mobile do, and whether web supports effect keyframes.
- Whether a transition can span a text/audio overlay track or only the
  main video track.
- **Static architecture (from §6, [STATIC]):** panels are lazy-loaded
  via `*_chunks_preload` manifests + `*-basic` toolbar chunks; the
  preset definitions were not recovered (no decompilation).

---

## 6. REA static analysis

Two static sources, both inventory-only (no decompilation):

### 6.1 Preload manifests (fetched by URL, inventoried)
`transition__chunks_preload.*.js` (29,258 B), `effect__chunks_preload.*.js`
(42,468 B), `filter__chunks_preload.*.js` (28,246 B) — rspack chunks whose
bulk is CSS-module class maps plus panel code. Identifier counts (grep,
whole file): transition manifest — `transition` 41, `duration` 2,
`effect` 8, `filter` 3, `intensity` **0**, `opacity` 0, `keyframe` 0;
effect manifest — `effect` 183, `filter` 13, `duration` 1, `intensity`
**0**; filter manifest — `filter` 52, `duration` 5, `effect` 7,
`intensity` **0**. The filter manifest contains a segment UI with class
names `container`, `segment-wrapper`, `info`, `name`, `duration` — a
segment with a duration field, consistent with filters/effects being
applied as timeline segments. No `intensity` identifier in any manifest
is weak negative evidence only — these are the preload manifests, not
the toolbar chunks, and minification mangles names.

### 6.2 REA `analyze-javascript-application` on the three manifests
`rea analyze-javascript-application /tmp/rea-static-transitions --json`
→ `ev_a5e003786c7e…`, confidence `derived`: **276 nodes** (267 JS
modules, 3 chunks, 3 assets), **349 edges**, no contradictions. No
transition/effect-specific identifiers were recovered beyond the file
names themselves — the factories are minified, so the graph proves the
manifests parse and link, not what any preset does. REA's own
limitations apply: coverage is incomplete, static relationships do not
prove runtime execution, rspack factories were recovered from AST
literals and never executed.

### 6.3 Module inventory (from Traces 001/002 bundle captures + this trace's live resource lists)
| Chunk | Role (inferred from name + when it loads) |
|---|---|
| `async/sider-menu/transition__chunks_preload.*.js` | Transitions panel lazy-load manifest |
| `async/sider-menu/effect__chunks_preload.*.js` | Effects panel lazy-load manifest |
| `async/sider-menu/filter__chunks_preload.*.js` | Filters panel lazy-load manifest |
| `async/toolbar/transition-basic.*.js` | Transitions toolbar (from bundle inventory; not in live resource list — loads on demand) |
| `async/toolbar/effect-basic.*.js` | Effects toolbar |
| `async/toolbar/filter-basic.*.js` | Filters toolbar |
| Static identifiers (Trace 002 bundle) | `Transition`, `transitionDuration`, `filterMode`, `showEffectOn` — vocabulary corroboration only |
| Endpoint candidates (Trace 002 bundle, low confidence) | `/artist/v1/aigc_effect/batch_delete_user_aigc_item`, `/artist/v1/aigc_effect/update_user_aigc_item`, `/editor/effect/0196e5c1…` — **do not call**; bare-string candidates, not proven calls |

### 6.4 Full bundle analysis — deliberately not repeated
Traces 001 and 002 both ran `analyze-web-bundle` on the full ~243-script
set and both timed out (280s, then 600s). The inventory it produced is
already captured in those reports. A third full run would time out the
same way and add nothing — the scoped manifest analysis in §6.2 is this
trace's static evidence instead.

---

## 7. Klipr implementation spec (prioritised)

Current Klipr state (Traces 001/002 + `docs/TEXT-ANIMATION-SPEC.md`):
manual editor with a timeline that loads multiple images/videos; trim /
split / reorder / preview-sync specced (Trace 001 P0); text layers with
the In / Out / Loop three-slot animation model specced (Trace 002 P0);
seven text effects as preset entries; fonts via FontFace API. **Klipr
has no transitions, no effects, and no filters yet.** Do not rebuild any
of the above.

### P0 — Transitions + effects + filters, minimal model (draft §8; to be merged into the single combined P0 prompt)
1. **Transitions as join objects:** preset + duration on the join
   between two adjacent clips; drag a preset onto a cut (or click the
   cut icon); duration slider + edge-drag, default 0.5s, max 5s, clamped
   by available handles; Apply to all.
2. **Effects as strips:** a dedicated effects track; preset + start +
   duration (edge-drag) + intensity slider (default 40%); multiple
   stackable on one clip; tap strip to adjust/remove.
3. **Filters as per-clip looks:** preset + intensity slider; one look
   per clip; "Apply to all clips" for consistency.
4. **Preview sync:** transitions, effects and filters all render live
   in the Canvas preview at the playhead, using the same playhead state
   as Traces 001/002.
5. **Seed libraries (small, Klipr-sized — not CapCut's 100-per-panel):**
   transitions — Dissolve, Fade to Black, Slide, Wipe, Blur, Zoom,
   Color Glitch, Split (8); effects — Glitch, Flicker, Shake, Blur,
   Glow, VHS, Zoom Blur, Light Leak (8); filters — a dozen looks across
   warm / cool / mono / vintage (reuse the naming shape: Portra 400,
   VHS II, Sepia, 1980, Sunset Glow, etc. as *inspiration for Klipr's
   own names*, not copies of CapCut's assets).

### P1 — Per-preset params + keyframes (next, not this one)
Effect params where a preset earns them (Blur + Blend + direction for
motion blur; speed for shake); effect keyframes (Position / Scale /
Rotation / Opacity, Trace 002 P1) extended to effect intensity so a
burst can ramp in/out.

### P2 — Body effects (deferred, needs a tracking engine)
Clone, outlines, face effects need person segmentation/tracking that
Klipr's Canvas editor does not have. Do not fake it with a static
overlay. Revisit only if a client-side segmentation path exists.

### P3 — Later
Transition/effect search; seasonal collections; effect templates
browser; per-clip Adjust sliders (exposure/contrast/white balance) as
the correction layer under filters.

### Explicitly out of scope for the transitions/effects work
Auto-captions, text templates browser, cloud export, Auto render
changes, Voicebox, posting, metrics. No new server routes; no changes
to Auto render. Filters/effects/transitions are all client-side Canvas
work — the server render path does not need to know about them until
Auto grows a matching pass.

---

## 8. DRAFT P0 section — transitions + effects + filters (TO BE MERGED)

> **DRAFT — do not paste as-is.** Matt's call is to break down all
> remaining traces first, then use **ONE single P0 prompt** combining
> everything. This section is Trace 003's contribution to that combined
> prompt. It is written in the same shape as the Trace 001 (§8) and
> Trace 002 (§9) prompts so the merge is mechanical: keep the shared
> "WHAT ALREADY EXISTS" and "THE MODEL" blocks from the combined prompt,
> and paste sections 1–4 below into it under their own headings.

```
[Transitions + effects + filters — draft section for the combined P0 prompt]

THE MODEL (additions to the combined prompt's model — implement exactly this)
- Transition: { id, leftClipId, rightClipId, presetId, duration }.
  A transition lives on the JOIN between two adjacent clips on the same
  track, not on a track of its own. It only exists while both clips are
  adjacent with no gap. duration is seconds, default 0.5, max 5, clamped
  so neither clip gives up more frames than it has.
- EffectInstance: { id, clipId, kind: 'video', presetId, start, duration,
  intensity }. An effect is a STRIP on a dedicated effects track above
  the main track, like a text clip: its own start/duration, trims like
  any clip, several can stack on one video clip. intensity is 0–100,
  default 40.
- FilterInstance: { id, clipId, presetId, intensity }. A filter is an
  ATTRIBUTE of a clip, not a strip: one look per clip, no start/duration
  of its own, intensity only. 'body' effects are NOT in this prompt.

1 — TRANSITIONS
- The Transitions panel lists presets by category (seed with 8: Dissolve,
  Fade to Black, Slide, Wipe, Blur, Zoom, Color Glitch, Split).
- To add one: drag a preset onto the join between two adjacent clips, or
  click the small icon at the join and pick a preset. If the clips have a
  gap between them, or a clip is too short to lend frames, the join shows
  no icon and the drop is refused — with a one-line reason, not a silent fail.
- The transition shows as a small marker on the join. Clicking it opens
  a duration control (slider + number, default 0.5s, max 5s). Dragging the
  marker's edges on the timeline adjusts the duration the same way.
- An "Apply to all" checkbox copies the selected transition to every join
  on the main track.
- The preview plays the transition live when the playhead crosses the join.

2 — EFFECTS
- The Effects panel lists presets by category (seed with 8: Glitch,
  Flicker, Shake, Blur, Glow, VHS, Zoom Blur, Light Leak). No Body effects
  tab in this prompt.
- To add one: click a preset and it lands as a strip on the effects track
  at the playhead, or drag it to the place you want. The strip's edges
  drag to set when the effect starts and stops — its duration is
  independent of the clip's duration.
- Clicking a strip selects it and opens an intensity slider (0–100,
  default 40) plus Delete. Multiple strips can stack on the same clip
  and all render together in the preview.
- Effects render live in the Canvas preview at the playhead, including
  while scrubbing.

3 — FILTERS
- The Filters panel lists looks by category (seed with 12 across warm /
  cool / mono / vintage). Clicking one previews it on the selected clip;
  clicking again (or Apply) sets it as that clip's look, with an
  intensity slider (0–100, default 100? — NO: default 60, so a look
  never crushes a shot on first click).
- One look per clip. An "Apply to all clips" checkbox copies the selected
  clip's filter + intensity to every clip in the project.
- Changing a clip's trim never changes its filter. Deleting a clip
  deletes its filter with it.

4 — PREVIEW SYNC + SAVING
- Transitions, effects and filters all render in the Canvas preview from
  the same playhead state as the timeline and text animation. Scrubbing
  across a join shows the transition mid-flight; scrubbing into an effect
  strip shows it at that exact time.
- All three save with the draft (Supabase instant display, background
  server save, as today). No new server routes.

OUT OF SCOPE FOR THIS SECTION
No body effects, no per-preset params (blur/blend/direction), no effect
keyframes, no transition search, no seasonal collections, no Adjust
sliders. No changes to Auto render, Voicebox, posting, or metrics.

DONE WHEN (this section)
- I can drag Dissolve onto a join, set it to 0.5s, and see it play when
  the playhead crosses the cut. A too-short clip refuses with a reason.
- I can add a Glitch effect strip, drag its edges to a 2s burst, set
  intensity to 40, and stack a second effect on the same clip.
- I can set a filter on one clip, hit "Apply to all clips", and every
  clip matches.
- All three survive trim/split/reorder of the underlying clips, and save
  with the draft.
```

---

## 9. Evidence files

- `REAPORT-TRANSITIONS-EFFECTS.md` (this file)
- `evidence-transitions/list-targets-transitions.json` — REA `ev_665e05921ce0…` (target `17DE498A3088…`, `https://www.capcut.com/editor`)
- `evidence-transitions/inspect-web-page-transitions.json` — REA `ev_165e0a68a93d…` (shell: 1732 DOM / 557 a11y / 99 scripts / 119 resources; network 12)
- `evidence-transitions/inspect-web-page-transitions-panel.json` — REA `ev_a1479b5af553…` (Transitions open: 2709 DOM / 1566 a11y / 103 scripts)
- `evidence-transitions/inspect-web-page-effects-panel.json` — REA `ev_b0f0bb5d5b90…` (Effects open: 4492 DOM / 3040 a11y / 108 scripts)
- `evidence-transitions/inspect-web-page-body-effects.json` — REA `ev_69904b6fa50b…` (Body effects open: 6206 DOM / 2987 a11y / 108 scripts)
- `evidence-transitions/inspect-web-page-filters-panel.json` — REA `ev_f49893628d10…` (Filters open: 7102 DOM / 3982 a11y / 109 scripts)
- `evidence-transitions/screenshot-transitions.json` + `evidence-transitions/capcut-transitions-effects-panel.png` — REA `ev_6bf2e9cc5c41…`, 1440×700 PNG, 159,569 bytes
- `evidence-transitions/analyze-js-transitions.json` — REA `ev_a5e003786c7e…`, confidence `derived`; 276 nodes, 349 edges
- `evidence-transitions/transition-preload.js` (29,258 B), `effect-preload.js` (42,468 B), `filter-preload.js` (28,246 B) — fetched preload manifests, inventoried only
- `rea-proxy-shim.js` — in `~/workspace/klipr/rea-capcut-timeline/` (reused from Trace 001; reads the egress proxy from the live env, never logs credentials)

## 10. Open questions / next traces

1. **Auto-captions** — the last remaining trace; the [GUIDE] claims from
   Trace 002 (one animation for all captions, entrance only) are the
   working hypothesis until a live check. Needs a clip with speech, so
   it likely needs Matt's signed-in session + media — same constraint
   as the text trace, do not use Matt's account in the REA trace.
2. **Transition attach, live** — duration readout on the web marker,
   whether web honours "Apply to all" for transitions, and the exact
   web default duration. All [UNKNOWN] until a signed-in session with
   two clips. A five-minute live check in Matt's browser would settle
   all three at once.
3. **Effect intensity on web** — whether the right panel exposes an
   intensity slider for effects the way desktop/mobile do, and whether
   web supports effect keyframes. Same live check as (2).
4. **The combined P0 prompt** — Matt's call: merge Trace 001 §8
   (timeline), Trace 002 §9 (text slots), this report §8 (transitions /
   effects / filters), and the auto-captions trace into ONE single P0
   prompt. The three draft sections are already written in matching
   shape for a mechanical merge; the captions section is the only
   missing piece.
5. **Body effects** — deferred (see §7 P2). A client-side segmentation
   path would need to exist first; do not scope it into the combined P0.
