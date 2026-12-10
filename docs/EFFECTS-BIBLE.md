# Klipr Effects Bible

The living reference for every effect, scene, and motion technique
Matt sends in. Dump a link or a screenshot in the Effects training
chat — reel link or screenshot, IG or TikTok — and it gets watched
or read, broken down, demoed, and written up here with its preset
so it can be duplicated in Klipr.

- Intake log / status tracker: ~/workspace/klipr/docs/EFFECTS-PIPELINE.md
- Text-effect presets: ~/workspace/klipr/docs/TEXT-ANIMATION-SPEC.md
- Content rules (separate — Laurelle's Worth/Waste scorecard):
  ~/workspace/tattoo-portfolio/laurelle-scorecard-applied.md

## Template categories

- **Effect templates** — text and overlay effects applied to a layer.
- **Scene templates** — shot sequences and framings for filming.
- **Motion templates** — transitions and movement between shots.

## Effect templates

### Layered (E-001 — Kalyl @kalylsfilms)
Block word + script accent, script laid FLAT and overlapping the
block's lower half (never diagonal), dark outline on the script.
Motion: script slides in from the left, settles against the
block's bottom edge, slides out to the right. Alternate motion:
drop down from the top, leave to the bottom.
Fonts: The Sidestream Block Heavy + Don Graffiti.
Demo: text-animation-demo-v8.mp4, segment 1.

### Shuffle (E-001 — Kalyl @kalylsfilms)
Same word, same position/size/color — the font swaps. Hold 6
frames (0.2s) per font; the original every-frame swap was too fast.
Fonts: Block Heavy + Bebas Neue (stand-in).
Demo: text-animation-demo-v8.mp4, segment 2.

### Flicker (E-001 — Kalyl @kalylsfilms)
Text on/off every other frame + glow. Demo: "STYLE & MOVEMENT"
with a Don Graffiti "&" between the words.
Demo: text-animation-demo-v8.mp4, segment 3.

### Glitch (E-002 — Matt's addition)
Tech glitch / static, not a constant effect: the word sits clean
most of the time, then a brief random burst hits — RGB channel
split with fast jitter, a ghost copy, a torn slice, and static
noise across the frame — then it snaps back to clean. Bursts are
random and brief; the rhythm is a preset knob, not a rule (example:
burst 0.5s, gap 3s).
Demo: text-animation-demo-v8.mp4, segment 4.

### Typewriter (E-003 — Laurelle @bizwithlaurelle)
Script title reveals one character at a time (~0.15s per char)
with a trailing "_" cursor; verdict lines pop in after the title
finishes. Demo: "Let's Play" (Caveat) + "Worth your time / or /
Waste of time" (DejaVu Serif Bold).
Demo: reel-effects-demo.mp4, segment 1.

### Scoreboard (E-003 — Laurelle @bizwithlaurelle)
Two-column headers "Worth your time" / "Waste of time" (bold
serif, two lines). Each item previews centred, then lands in its
column (sans-serif, stacked, no color coding — the column is the
verdict). Demo: "Posting Trial Reels" → Worth, "Using Hashtags"
→ Waste. Whether items slide or jump is unverified — the demo
uses a jump.
Demo: reel-effects-demo.mp4, segment 2.

### Word pop (E-003 — Laurelle @bizwithlaurelle)
Single lowercase serif words pop centre-frame one at a time,
timed to speech (~0.45s each) with gaps between. Demo words:
"worth.", "Instagram", "algorithm", "Stories,", "sell", "Using."
Demo: reel-effects-demo.mp4, segment 3.

## Scene templates

### 5-shot sequence (E-004 — Adrian Per @omgadrian)
A repeatable loop for every video: start wide, get a bit closer
(medium), then context (POV — show what you're about to get
into), then details that immerse you, then to change location a
series of fast close-ups, then land in the new location with a
wide shot — and repeat.
Shots: (1) WIDE — whole location, subject small in the scene;
(2) MEDIUM — chest/waist-up, moving/tracking toward camera;
(3) POV — first-person hands-only, the activity itself;
(4) DETAIL — tight close-up; (5) fast close-ups as the transition
device (footstep clearly seen, others too fast to catch); closing
WIDE in the new location.
Tattoo-reel version: WIDE of the shop → MEDIUM on Matt
walking/working → POV of the setup (hands, machine, stencil) →
DETAIL of the linework/needle → fast close-ups to transition →
WIDE of the finished piece.
Unverified: he says "five shots" but names four types by function
— whether the fifth is the fast close-ups or the closing wide is
unclear. No lens, height, or distance given anywhere in the reel.

## Motion templates

### Match cut (E-005 — Will Vail @willrvail)Two variants of the same match — cut on a matched shape/motion.
Hard-cut variant: two different scenes, matched element stays
identical in position, size, and motion across a hard cut.
Demo: match-cut-demo-v1.mp4 — a gold circle travels left to
right; at 2s the scene flips night → sunset while the circle
stays pixel-identical, then keeps travelling. Verified frame by
frame. Built with ffmpeg, no After Effects.
Reveal variant (Will's actual tutorial): the same object — a black
Fujifilm camera — stays in the same top-down framing, same central
position and scale, while the background changes from a wooden
desk indoors to grass in a park. The change is a reveal: an
ink-blood transition used as a Luma Matte spreads the new
background over the old around the still-centred camera.
His 3-step recipe: (1) film the object at home on the desk;
(2) film it outside at a park, same top-down framing and
position; (3) in After Effects 2025, use an ink-blood transition
downloaded off YouTube as a Luma Matte mask. No tripod, distance,
lighting, camera settings, or exact Luma Matte settings given;
full breakdown on his Patreon. Origin: an Adidas ad credited to
"Maurice Kelly" (spelling unconfirmed).
Limits: no matched camera move or hand action verified; the final
result shows only ~1–2s with no clean hold; the ink clip's
YouTube source is never named.
Preset (stored for generation): Hard-cut { match: same
shape/motion/position at the cut frame, tolerance: roughly the
same size and spot — the eye forgives a few percent at a fast
cut, no pixel-perfect needed }. Reveal { matte: ink-blood style,
generated procedurally with ffmpeg (no YouTube download), reveal
duration ~0.8s tunable, anchor: centre, tolerance: the spreading
ink masks small drift — position within ~10% reads as clean }.
Generation: feed any two clips + this preset to the worker —
align by the anchor (nudge scale/position in post to line up),
then hard-cut or reveal with the matte. Manual editor: a
ghost-frame overlay (clip A's last frame faintly over clip B
while trimming) lets the user line it up by eye.

## Breakdown reels (named effects, no build steps)

### 10-effect checklist (E-006 — Will Vail @willrvail, Oct 13)
From Will's "Effect Break Down" of an @nvision.media edit
(96.3K likes, 1.2M views, pinned). A reaction, not a tutorial —
he names the effects while the edit plays beside him. No app,
settings, or build steps. These are names to work from, not
instructions.
1. Masking (hook)
2. Wipe the Frame — clean wipe opening to a wide Euro shot
3. Layer Effect — the trendy layering effect
4. Sound Wave — sound-wave graphic along the base of the frame
5. Clone Effect — same subject duplicated in frame
6. Flash Effect — quick flashes between cuts to keep pace
7. Silhouette Overlay — inverted silhouette with the video
   changing inside it
8. Lyric Pop — lyrics pop in, with another clone effect
9. Slowmo — a breather shot, with flashes to keep it interesting
10. Handheld — silhouette handheld shots for movement
Cross-refs: Silhouette has its own tutorial reel (DehH4DPRDqq);
Mask has its own (DfW61h_h91b).
Demo: willvail-effects-demo-v1.mp4 (25s, 10 segments, 2.5s each,
built Nov 13 from Matt's face photo, the money-bag tattoo, and
the tattoo clip; all 10 frames verified). These are Muse's
reconstructions of the named effects — Will's reel gives names,
not steps.

### 10-effect checklist (E-012 — Will Vail @willrvail, Nov 17)
From Will's "Viral Video Breakdown🔥" of a @sametxhunter
workshop/tools edit (51K likes, 864 comments). Same format as
E-006: reaction, not a tutorial — he names the effects while the
edit plays in an inset below him, checklist building top-right,
big word flashing centre-frame on his speech beats. No app,
settings, or build steps.
1. Flash Cut — hard flash cuts between wrench close-ups on a red pegboard
2. Detail Shot — tight close-up of the wrenches
3. Slow Shutter — motion-blurred hand/tool movement
4. Distortion Effect — wavy/liquid distortion over the workshop scene
5. Inverted Effect — inverted colours, man holding a tool
6. Object Reveal Effect — tool revealed out of a dark frame onto a blue mat
7. Object Pop Effect — wrench / caliper popping into frame on the mat
8. Transitional Blur — blurred transition between the tool shots
9. Flash Effect — white flash frames between cuts
10. POV Shot — first-person hands-on-the-bench shots
Closing: he recaps the edit's craft (sound design, facing the
camera) over wrench-rack shots. Cross-refs: Flash and POV also
in the E-006 list; Inverted shares a name with the E-008
silhouette step, different construction. Demo:
willvail-e012-demo-v1.mp4 (25s, 10 segments, 2.5s each, built
Nov 18 from the same assets as E-006; all 10 frames verified).
POV is the weak segment — reads as a handheld close-up, not
first-person; needs hands/bench footage to fix.

### Clean-plate / rotoscope jump (E-007 — Will Vail @willrvail, Nov 6)
Jump toward empty floor, land on a bed that wasn't there.
(1) Jump onto the bed. (2) Grab a frame of the bed. (3) AI-remove
the bed from that frame — a clean plate of the room. (4) Clean
plate on the bottom layer. (5) Rotoscope yourself jumping, layered
over the clean plate. (6) Cut back to the original clip the moment
before you land. Gaps: no app or AI tool named, no settings or cut
timing, rotoscope never shown — full detail on his Patreon.
Original by "CJ filmed it" (handle unverified).

## Compositing effects

### Silhouette effect (E-008 — Will Vail @willrvail, Nov 18 — replaces Oct 15 version)
Person moving center-frame becomes a solid black silhouette
with scenic clips showing through it.
(1) Video with motion, center frame. (2) Duplicate the clip.
(3) Rotoscope yourself out of the top copy. (4) Crank exposure
on the bottom layer to almost all white. (5) Make the rotoscoped
subject black. (6) Nest the two layers. (7) Blend mode Screen
on the nested clip. (8) Add clips under the nested video.
Gaps: no app named, no exposure value, "opacity to screen"
ambiguous. Effect by @nvision.media. Differs from the E-006
shape-mask demo — this is the rotoscope + Screen method.
Demo: silhouette-demo-v3.mp4 (2.5s, frames verified, Nov 14) —
rebuilt after Matt's v2 verdict ("looks like we laid black over
the video and erased some"): pure black background, clip inside
his true face outline (MediaPipe Face Mesh face oval, 36 points
in perimeter order, 1.3x, clean 2px edge), trained Layered
title. PARKED Nov 14 — Matt: v3 "still isn't hitting". SUPERSEDED
Nov 18 — the face-oval construction is not the formula; the rebuild
uses true full-body rotoscope + Screen on Matt's own clips (2 videos
incoming, one of him + one other). v4 rebuilt Nov 18 from those 2
videos (MediaPipe selfie-seg, Screen, looped ocean sunset inside,
15.9s) — Matt Nov 18: "Way better than before" — v4 APPROVED. Lessons:
darkened-photo base + soft blur reads as an eraser smudge;
person segmentation is the wrong tool (shoulders fill the
frame); FACEMESH_FACE_OVAL is connection pairs, not outline
order. v1/v2 superseded. Face-shape variant per Matt's ask; the
rotoscope + Screen construction still awaits a moving
center-frame clip of him.

### Collage effect (E-009 — Will Vail @willrvail, Oct 14)
Several clips side by side in vertical strips, all playing at
once — "moving postcards from Los Angeles." Opens 3 strips
(car interior / silhouetted man at dusk / couple on an LA
street), then a letterboxed title shot, ends on the couple's
clip full-frame. No steps, no app, no narration in the reel —
build is his drag-and-drop "Timeline" file (comment "Timeline"
to get it; contents unverified). Timeline screenshot in the
reel is unreadable (no names, durations, or settings).
Demo: collage-demo-v4.mp4 (7.5s, frames verified) — the natural
cut per Matt ("like it's something did in ig or TikTok editor"):
three tattoo clips in strips, Layered "COLLAGE / effect" title,
Typewriter "three clips - one frame", gentle push-in, smooth
zoom transition into a clean "TATTOO POSTCARDS" title card, one
clip full-frame. No glitch bursts, no spin (v3 superseded).
Demo: collage-demo-v1.mp4 (2.7s, 1080x1920, 30fps) — three of
Matt's tattoo clips (IMG_1929, IMG_2450, IMG_4855 first 2.7s)
centre-cropped to 360x1920 strips and hstacked, all playing at
once; mid-frame verified. Built with ffmpeg, no audio.
Preset (stored for generation): Collage { strips: 2-4,
strip_width: 1080/strips, duration per strip: source trim
(default 2.5-3s), crop: centre, order: left-to-right as given,
optional title card / full-frame closer from Will's structure
not in v1 demo }.

### Glass Text effect (E-010 — Will Vail @willrvail, Nov 5)
Huge translucent glass-like letters over footage — the scene
behind them is visibly refracted, warped and bent through the
letterforms, with bright edges. Demo word "CALIFORNIA" over a
beach/sunset silhouette scene. After Effects only, 11 steps:
drop footage, add text layer, precomp text, name "Text Matte",
duplicate clip, Displacement Map, Fast Box Blur, pick whip,
Alpha Matte, Bevel Alpha, CC Glass. Duplicate layer on top
carries Displacement Map + Bevel Alpha + CC Glass, track matte
= Alpha Matte from the Text Matte precomp; Fast Box Blur lives
inside the precomp on the text layer.
Settings (from zoomed stills): Displacement Map — horizontal
Luminance max 20.0, vertical Luminance max 40.0, Center Map,
Expand Output checked. Bevel Alpha — edge thickness 2, light
angle 0x -35.0°, white, intensity 0.40. CC Glass — bump map
Text Matte / Source, property Lightness, softness 10.0,
height 50.0, displacement 100.0. Gaps: Fast Box Blur radius
never shown; CC Glass Light/Shading collapsed; no font, size,
or comp dimensions. Pace is the top complaint — speed-run,
not a follow-along.
Demo: glass-text-demo-v4.mp4 (2.5s, frames verified, Nov 14) —
"TATTOO" in Sidestream Block Heavy over the high-contrast
skull/rose arm clip per Matt, frosted refracted footage inside
the letters + bright rim. v1 read as a white outline — flat
skin needs the frosted layer (blur 6 + scale 1.12 + shift
-16/-12 + brighten 15%) for the glass to show; v3 lifts
brightness to 1.35, blur 4, rim 0.5 so the letters pop on dark
footage. v4 adds a ±50px sine drift so the word glides and the
refraction shifts as it moves.
Preset (stored for generation): Glass Text { text: large bold
word, matte: blurred text (Fast Box Blur radius unknown),
displacement: H 20 / V 40 (luminance), bevel: edge 2 / light
-35° / 0.40, CC Glass: softness 10 / height 50 / displacement
100 }.

### Subject-glow Flicker (E-011 — Kalyl @kalylsfilms, Oct 25)
Subject flashes into a bright white glowing silhouette and back over
normal footage — DaVinci Resolve Studio 20: Magic Mask isolates the
subject, Curves invert + desaturate, Glow node on the masked subject
only (Size ~68.5, intensity 1.0). NOT the E-001 text Flicker.
Demo: flicker-demo-v1.mp4 (2.5s, frames verified) — Matt's front photo,
glow ON 3 frames / OFF 3 frames; GrabCut stands in for Magic Mask here
(MediaPipe solutions unavailable in the current venv). Flicker cadence
is a starting number, unverified in the reel.
Preset (stored for generation): Subject Flicker { isolate: subject mask,
invert: curves invert + desaturate, glow: size ~68.5 / intensity 1.0,
flicker: ON 3f / OFF 3f at 30fps (tunable), background: untouched }.

### Video-inside-text reveal (E-013 — @tipsforcreators, Nov 10)
Word types out with a Cursor animation over black, then the letters
fill with moving footage, then the filled text splits open top/bottom
to reveal the full footage. CapCut recipe: black background clip ~8s,
bold white text, Cursor typing animation, export the text clip, add it
as an overlay over the footage with blend mode Darken (white letters
let the footage through, black stays black), horizontal mask, duplicate
the overlay, invert the second copy, keyframe one layer up and the
other down at the end of the cursor animation.
Demo: text-reveal-fatt-matt-v1.mp4 (5s, frames verified) — "FATT
MATT" (Anton) over rainy Times Square footage: 0–2s typing with
blinking cursor, 2–3s footage-filled text on black, 3–3.8s split
reveal, 3.8–5s clean footage hold. Build: demo/e13/
(build_text_reveal.py — PIL mask frames + alphamerge).
Key rule: the split must carry the BLACK panels with the letters —
sliding the transparent mask halves alone is invisible, because the
filled letters are the same footage as the base underneath.
Preset (stored for generation): Text Reveal { text: bold word,
typing: ~0.2s/char + blinking cursor, fill: footage through text
mask (alphamerge / Darken), split: whole frame at text midline,
halves slide off-frame over ~0.8s (ease-out), hold: clean footage
~1s }. Gaps: exact typing speed, mask orientation, and the inverted
copy's role are unverified (source is the reel-page summary — the
tutorial video file was not obtainable).

### Glowing text-wrap (E-014 — Evan He @evanhe52010, Oct 19)
Pink neon text orbits an object in a loop and reads as wrapping
around it: the object is cut out and layered IN FRONT of the text,
so the text passes behind it at the side crossings and shows
through the object's shape (CapCut: "annular rolling" animation +
Custom Cut Out + Linear Mask). v1 REJECTED by Matt (Nov 20): the
masking worked but the path was wrong — a tall ellipse sent the text
down to the thin stem and above the glass, and the coupe was too
small. v2 "a little better" but REJECTED too: the text was a flat
straight strip sliding past the glass — no turn to it. v3 is the
keeper build, APPROVED by Matt Nov 20 ("Yaaaasssssssss ❤️❤️"):
a cylindrical wrap — the band ROLLS around the glass.
"FATT MATT" as individual neon letters on a circle (R 360) around
the glass axis at bowl height; per letter x = cx + R·sin(θ), width ×
cos(θ), so letters are wide and upright at the front, narrow and
turn as they round the sides, hidden at the back. One revolution per
5.0s at constant angular speed; loop closes exactly. Demo:
text-wrap-fatt-matt-v3.mp4 (5.0s, frames verified) — front letters
wide with visibly narrower ends, side crossings compressed at the
bowl edge, back pass hidden except a sliver. Recipe (per-frame PIL
composite): per-letter neon PNGs (Anton, glow + dark-pink outline);
phrase ~520px wide subtending ~83° of the ring; centre (542, 660),
R 360 at 1080x1920; front-half letters ABOVE the glass cutout,
back-half BELOW it. Cutout: analytic mask fitted to measured bowl
edges (Canny), inset ~8px. Key rules: (1) a single cutout on top
hides the text everywhere it overlaps the glass, so the front pass
needs its own layer ABOVE the cutout; (2) the roll reads through
the foreshortening — letters that only translate without narrowing
still read as flat sliding.
- Applied: Budder jar (Nov 20, $0) — the v3 recipe on a still photo:
  budder-jar-wrap-v1.mp4 (5.0s, 1080x1920). "Blue Dream Budder" in
  pink neon rolls around Matt's jar photo (blue label band, silver
  script, batch #220105) — photo on a blurred-fill background of
  itself, ring at the label band (centre (540, 1060), R 480). Jar
  mask by threshold + largest component with holes filled (lid label
  and silver script are bright). Pink reads cleanly on the dark
  blue label. Build: demo/e14/build_budder_jar_wrap.py.
- Budder jar v2 (Nov 20, $0) — APPROVED by Matt Nov 20 ❤️. Matt:
  "wrap it in the same angle as
  the container." The ring is now ELLIPTICAL, following the jar's
  perspective curve: centre (540, 945), R 480, RY 137 (ratio 0.285),
  letters on x = cx + R·sin θ, y = cy + RY·cos θ, rotated tangent to
  the path (max tilt 15.9°). RY measured from the band's own middle
  line, not the lid alone — the lid-top ratio (~0.22) understates the
  band's curve because a close camera sees a different ratio at every
  height (band bottom edge measures 0.428). Rule learned: edge-on
  letters must FADE OUT as they turn (|cos θ| → 0), or their rotated
  glow smears into pink spikes past the object's edge — front fades
  full ≥ 0.45 / gone by 0.10, back fades faster (full ≥ 0.60 / gone
  by 0.35). File: budder-jar-wrap-v2.mp4; build:
  demo/e14/build_budder_jar_wrap_v2.py.
- Budder jar v3 (Nov 20, $0) — APPROVED by Matt Nov 20 ❤️. Matt on
  v2: "It kinda disappears at
  the edges. But the geometry is on point." Geometry UNCHANGED. Two
  fixes: (1) GLOW/CORE SPLIT — the glow still fades out edge-on (full
  |cos θ| ≥ 0.50, gone by 0.15) but the core stays visible through the
  side crossings (full ≥ 0.15, gone only at 0.02), so the text wraps
  the edge instead of dissolving before it; the back pass is hidden by
  the jar mask, not by fading. (2) SHEAR, NOT ROTATION — v2's tangent
  rotation turned the letter's height into a diagonal pink streak at
  the sides; on a real wrap the vertical axis stays vertical and only
  the baseline tilts (tan φ = −sin θ·(RY/R)/|cos θ|), so side letters
  are thin vertical slivers hugging the edge. Verified: letters
  present at both side crossings, 0 hot-pink px past the frame edges,
  front arc unchanged, loop closes exactly. Corrected rules: fade the
  GLOW only, keep the core; shear the letters, never rotate them.
  File: budder-jar-wrap-v3.mp4; build:
  demo/e14/build_budder_jar_wrap_v3.py.
- STANDING RULE (Matt, Nov 20): the ring's tilt is measured from the
  INDIVIDUAL IMAGE being wrapped — its own lid/band ellipse — never a
  fixed angle carried across images. The v2/v3 numbers (RY 137, ratio
  0.285) belong to this jar photo only. build_budder_jar_wrap_v3.py
  has a "MEASURE PER IMAGE" block with the full chain plus
  measure_from_image(), which re-derives centre/half-width/ratio from
  the photo + mask and asserts they match the block — a new photo
  without re-measuring fails loudly instead of reusing this jar's
  angle.

### Portal frame / shrinking screen (E-015 — Raoul van Mullem @byrvm_contentcreation, Oct 30)
A video shrinks into a floating rounded-rectangle portal while the
person walks into it: film yourself tapping the camera then running
away; in CapCut, a Rectangle Mask with rounded corners keyframes the
clip from full-screen down to a small centered frame; duplicate the
clip, Auto Removal cuts the person out, and the cut-out layer sits on
top over a black background — so the person stays full-size while the
world shrinks into the portal behind them. Title above the frame
("a day in the FORREST" in the tutorial). No AI — masks, keyframes,
and a cut-out layer. Demo built Nov 20 ($0):
`demo/e15/portal-frame-demo-v1.mp4` (6.0s) — walking clip Pexels
40397014 (plaid shirt, autumn path), portal world Pexels 15365455
(sunburst forest); portal full-screen 0.0-0.8s, ease in-out shrink
to a 540x960 centered frame by 3.6s, radius 48px; person layer
full-size on top over black (selfie seg + largest component, 1.10x
lift). Verdict: shrink reads, cut-out clean, but the person ends
small INSIDE the portal rather than looming in front of it — the
stock walker shrinks as he walks away.

### Fake-catch transition + 4-layer SFX stack (E-016 — GAKU @gakuyen, Sep 8)
A bottle hangs on a string, rotoscoped out, floats mid-air, and the
creator mimes catching it — the catch is sold by four stacked sounds:
a Simple Riser building through the float, then a Synth Drop, a
Dramatic Whoosh, and a Laser Beam all hitting at the catch moment
(pitch shifter for variations). The four layers are synthesized in
`music-library/sfx/` (48kHz stereo, WAV + MP3, $0, build
`demo/e16/build_e16_sfx.py`): riser 2.0s (sine chirp 200→1400Hz +
rising noise, RMS climbs 0.21→0.37), drop 1.0s (chirp 700→55Hz + 55Hz
sub thump + impact tick, limiter-capped at −0.9 dB), whoosh 1.2s
(bandpassed noise sweeping 300→3100Hz, swell envelope), laser 0.7s
(exp-decaying zap 2400→~80Hz + 2nd harmonic). `catch-stack.wav`
(3.1s) layers all four with the catch at 2.0s. FFT-verified. The
VISUAL is pending Matt filming the fake catch himself.

### Showcase reel — all effects in one video (Nov 14)
all-effects-showcase-v1.mp4 (45.5s, 1080x1920, frames
verified) — 18 segments running every learned effect back to
back: Layered title, circle-mask reveal, Shuffle, Collage,
Wipe, Match cut, Glass text (drifting), Glitch bursts, Layer
slide-in, Sound wave, Clone, Flash cuts, Typewriter, Lyric
pop, Slowmo, Handheld, 5-shot sequence, Flicker end card.
Left out on purpose: Silhouette (parked), rotoscope jump
(needs clean-plate footage), Scoreboard (layout, not motion).
No audio. Build: demo/e11/.
