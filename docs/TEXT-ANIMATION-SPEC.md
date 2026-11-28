# Animated Text Overlays — Template Spec (Manual first, Auto after)

Reference: Kalyl @kalylsfilms, "3 simple ways to elevate your font game!"
https://www.instagram.com/reel/DfSXq5YIekC/ (~40s, voiceover, hard cuts)
Palette: pale gold block type + red-orange brush script accent.
Status: spec only — no build until Matt says go.

## Template 1 — Layered
Two fonts stacked on one header. Big ultra-bold condensed sans (gold),
second font a loose brush script (red-orange), laid FLAT, OVERLAPPING
the bottom half of the block word — not just sitting underneath it.
Script carries a dark outline so it reads clean against the block.
Reel reference had it slanted across the middle; Matt's version is flat
and overlapping the block's lower half.
Motion (2026-11-08): the script slides in from the left, settles tucked
against the bottom edge of the block word, then slides out to the
right. Alternate motion: drop down from the top, leave to the bottom.
Examples from the reel: "MORE" + "ENGAGING"; "IMPACT" + "ROCKTOWN"
with a red underline swoosh.
- Manual: two text elements, script flat below the block, dark outline,
  slide-in/out animation.
- Auto: two text_overlays, different fonts, offset/rotation.

## Template 2 — Shuffle
Same word, same position, size and colour — the font changes every
frame. Hard jittering font-swap, no movement, fade or colour change.
Reel demo: the word "FRAME" in gold, centred, swapping between a tall
narrow condensed heavy sans and a wide heavy squarish grotesque.
Exact number of fonts in the shuffle unverified. Demo pace (Matt,
2026-11-08): each font holds 6 frames (0.2s) per swap — slowed from
the original every-frame swap.
- Manual: keyframe the font per frame (or per 1–2 frames).
- Auto: per-frame font assignment — needs worker support beyond the
  current text_overlays schema (font is per-overlay today).

## Template 3 — Flicker
Text flickers on and off — visible every other frame — plus a glow.
Reel demo: "STYLE & MOVEMENT" (two lines, gold block sans) with a large
red brush-script "&" layered between them. Kalyl's DaVinci method:
Text+, hide every other frame, then Fusion Glow. Flicker frame rate
unverified.
- Manual: opacity 100/0 alternating per frame + glow/shadow.
- Auto: opacity keyframes on the text overlay + glow filter — needs
  worker support (animation + glow are not in the current schema).

## Template 4 — Glitch (Matt's addition, 2026-11-08)
Tech glitch / static, not a constant effect: the word sits clean
most of the time, then a brief random burst hits — RGB channel
split with fast jitter, a ghost copy, a torn slice, and static
noise across the frame — then it snaps back to clean. Bursts are
random and brief; the rhythm is a preset knob, not a rule (Matt's
example: glitch ~0.5s, clean ~3s). Demo: short hit at 0.35s, main
burst 1.2–1.7s, clean otherwise.
- Manual: three text layers (red, cyan, gold) + ghost/slice layers
  and a noise pass, all keyed to burst windows.
- Auto: same layers driven by burst windows — needs the
  text-animation worker upgrade.

## Template 5 — Typewriter (bizwithlaurelle reel, 2026-11-09)
Script title types itself in letter by letter with a trailing underscore
cursor, then the verdict lines appear. Reel demo: "Let's Play" in
white flowing script (Caveat in the demo), then "Worth your time" /
"or" / "Waste of time" in bold white serif.
- Manual: reveal one character at a time (~0.15s per char) with a
  cursor; verdict lines pop in after the title completes.
- Auto: per-character reveal keyframes — needs the text-animation
  worker upgrade.

## Template 6 — Scoreboard (bizwithlaurelle reel, 2026-11-09)
Two-column scoreboard at the top: left header "Worth your time",
right header "Waste of time", bold serif, stacked over two lines.
Each item first appears as a centred preview label, then lands in
its column in smaller sans-serif, stacking in order. No colour
coding — the column is the verdict. Demo items: "Posting Trial
Reels" → Worth, "Using Hashtags" → Waste. Whether the item slides
or jumps into its column is unverified — demo uses a jump.
- Manual: two header text elements + a list per column; preview
  element moves/appears into the column on verdict.
- Auto: list state in the render job — needs worker support.

## Template 7 — Word pop (bizwithlaurelle reel, 2026-11-09)
Single spoken words pop in and out one at a time, centre frame,
lowercase serif, timed to the speech, with gaps where nothing
shows. Not a full subtitle line. Demo words: "worth.", "Instagram",
"algorithm", "Stories,", "sell", "Using" (~0.45s each).
- Manual: one word element per beat, opacity keyed to the word's
  time window.
- Auto: word-timed opacity keyframes — needs the text-animation
  worker upgrade.

## Effect library — manual editor presets
Each effect is one preset entry in the editor's effects library. Tap a
preset, it applies to the selected text layer. A preset is just its
settings — no new code per effect, just one entry each:

- Layered: { fonts: [block, script], colors: [gold, red-orange],
  layout: script flat, overlapping the block's lower half,
  outline: dark, motion: slide in left, hold, slide out right
  (alt: drop top, exit bottom) }
- Shuffle: { fonts: [block, alt], word, position, size, color fixed,
  swap: font changes every 6 frames (0.2s hold) }
- Flicker: { text lines + "&", opacity: 100/0 alternating per frame,
  glow: on }
- Glitch: { font: block, colors: [gold, red, cyan], rhythm: clean
  most of the time, random brief bursts (example: burst 0.5s, gap
  3s — knobs, not rules), burst: rgbSplit ±22px with fast jitter +
  ghost + torn slice + static noise }
- Typewriter: { font: script, reveal: 1 char per 0.15s, cursor: "_",
  verdict lines: bold serif, pop in after the title }
- Scoreboard: { headers: [Worth your time, Waste of time], bold serif
  two-line, items: sans-serif, preview centred then land in column }
- Word pop: { font: serif lowercase, one word per ~0.45s beat,
  centre frame, gaps with no word }

Fonts enter the library by uploading the TTF/OTF file into the app —
the editor loads it with the FontFace API, and it becomes a font
choice inside every preset. New fonts don't need a new preset.

## Fonts
Matt supplies TTF files he likes — import them for use in both.
- Manual: load via @font-face / FontFace API in the editor.
- Auto: worker loads the font file at render time (drawtext fontfile).
Only use fonts licensed for commercial use (Google Fonts is the safe
default). The reel's fonts aren't Kalyl's — similar free fonts are fine.

Fonts in use (demo): block = The Sidestream Block Heavy
(~/workspace/klipr/demo-fonts/TheSidestream-BlockHeavy.ttf); script
accent = Don Graffiti (~/workspace/klipr/demo-fonts/DonGraffiti.otf —
bold bubbly, reads clean, has a proper '&'). Alternate on file: Hoax
Vandal (~/workspace/klipr/demo-fonts/HoaxVandal.ttf — wildstyle
monoline, wilder and less readable, overflows at 200pt). Stand-ins
still in the demo: shuffle's second font (Bebas Neue). The thin
Sidestream Regular is retired from the demo.

## Build order
1. Manual: seven templates (Layered / Shuffle / Flicker / Glitch /
   Typewriter / Scoreboard / Word pop) in the editor, as the effects
   library (preset entries, see above).
2. Auto: text-animation worker upgrade — layered fonts + flicker first,
   per-frame font swap (shuffle) after. Same class of work as the
   Fluffer motion upgrade.
