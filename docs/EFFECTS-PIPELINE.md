# Effects Pipeline — log for duplication

When Matt sends an effect (usually an IG reel link), it goes through
this pipeline so it can be duplicated in Klipr later. Just send the
link the same way — no format needed.

The full reference lives in the bible:
~/workspace/klipr/docs/EFFECTS-BIBLE.md — every entry written up
in full with its breakdown, demo, and preset. This file is the
intake log and status tracker; the bible is the reference.

## How it works

1. **Send** — Matt drops it in chat, either way:
   - a reel/video link (IG, TikTok, etc.), or
   - a screenshot of the effect (IG, TikTok, etc.).
   No format needed — a link, a screenshot, or both.
2. **Watch / read** — a link gets watched and broken down frame by
   frame (fonts, colors, motion, timing). A screenshot gets read
   for the static look (fonts, layout, colors, composition) — if
   there's motion in it he wants, a short screen recording or the
   link to the post fills in the movement.
3. **Log** — the effect gets an entry below, with its source.
4. **Demo** — a short demo video proves it can be recreated.
5. **Preset** — the effect's settings go into the effects library
   (~/workspace/klipr/docs/TEXT-ANIMATION-SPEC.md), one preset entry
   per effect.
6. **Build** — the preset gets built into the manual editor (and
   later the Auto worker). Status flips to `built` when it's in.

## Status values

- `logged` — watched + broken down, not demoed yet
- `demoed` — demo video exists, preset in the library
- `built` — in the manual editor (Auto later)

## Log

| ID | Date | Source | Effect(s) | Status | Demo | Preset |
|----|------|--------|-----------|--------|------|--------|
| E-001 | 2026-11-08 | Kalyl @kalylsfilms — reel DfSXq5YIekC ("3 simple ways to elevate your font game") | Layered, Shuffle, Flicker | demoed | text-animation-demo-v8.mp4 (segments 1–3) | TEXT-ANIMATION-SPEC.md Templates 1–3 |
| E-002 | 2026-11-08 | Matt's addition (no reel — his own idea) | Glitch (tech/static bursts) | demoed | text-animation-demo-v8.mp4 (segment 4) | TEXT-ANIMATION-SPEC.md Template 4 |
| E-003 | 2026-11-09 | Laurelle @bizwithlaurelle — reel De9u_iRRpna ("Worth your time or Waste of time") | Typewriter, Scoreboard, Word pop | demoed | reel-effects-demo.mp4 | TEXT-ANIMATION-SPEC.md Templates 5–7 |
| E-004 | 2026-11-09 | Adrian Per @omgadrian — reel DffQ8kCJDpJ ("How to tell a better story") | 5-shot camera sequence: Wide → Medium → POV → Detail → fast close-ups → Wide (repeat) | logged | — (filming technique, no rendered demo) | Shot-sequence guide below, not a text preset |
| E-005 | 2026-11-13 | Will Vail @willrvail — reel DfV1c8mpSUi ("Match Cut Effect — Viral Effect Tutorial") | Match cut (transition matched on shape/motion/action) | demoed | match-cut-demo-v1.mp4 | Match Cut preset stored (below) |
| E-006 | 2026-11-13 | Will Vail @willrvail — reel Deb-VcJRpxp ("Effect Break Down - @nvision.media") | 10-effect checklist (Masking, Wipe the Frame, Layer Effect, Sound Wave, Clone, Flash, Silhouette Overlay, Lyric Pop, Slowmo, Handheld) | demoed | willvail-effects-demo-v1.mp4 | Demo built from Matt's assets (face photo, money-bag tattoo, tattoo clip) |
| E-007 | 2026-11-13 | Will Vail @willrvail — reel DfaKFkJB3eD ("Viral Hook Tutoiral", Nov 6, 40.2K likes) | Clean-plate / rotoscope jump: bed erased from room, jumper rotoscoped over the clean plate, original clip cut back in at landing | logged | — (no app named, no settings/timing, detail deferred to his Patreon) | — (steps named, not shown) |
| E-008 | 2026-11-18 | Will Vail @willrvail — reel DfnLpaPoNIf ("Viral Silhouette Effect 🔥", 22.9s) — REPLACES DehH4DPRDqq as the canonical source | Silhouette overlay: rotoscoped subject turned black, background blown white, Screen blend over scenic clips | formula replaced Nov 18 — demo v3 SUPERSEDED (face-oval construction), v4 rebuilt Nov 18 from Matt's 2 videos (true rotoscope + Screen) — APPROVED Nov 18 ("Way better than before") | silhouette-demo-v4.mp4 (15.9s, 1080x1920, MediaPipe selfie-seg rotoscope, Screen over looped ocean sunset, trained Layered title; frame-verified) | True 8-step rotoscope + Screen formula (below); v3's face-oval mask read as "black laid over the video, erased" — the rebuild uses full-body rotoscoping on a moving center-frame clip of him |
| E-009 | 2026-11-13 | Will Vail @willrvail — reel DeejE_0xJe0 ("Collage Effect", Oct 14, 601 likes) | Collage: several clips side by side in vertical strips, all playing at once ("moving postcards from Los Angeles") | demoed | collage-demo-v4.mp4 (7.5s, 1080x1920, natural cut: gentle push-in, smooth zoom transition, clean title card; no glitch bursts, no spin; frame-verified) | Collage preset in bible (strip count/widths/duration knobs) |
| E-010 | 2026-11-14 | Will Vail @willrvail — reel DfYJ3-0xT2Y ("Viral Glass Text Effect", Nov 5, 2.7K likes) | Glass text: huge translucent letters over footage, the scene visibly refracted/warped through the letterforms with bright edges (AE: Displacement Map + Bevel Alpha + CC Glass, text as Alpha Matte) | demoed | glass-text-demo-v4.mp4 (2.5s, 1080x1920, "TATTOO" in Sidestream Block Heavy over the high-contrast skull/rose arm clip, frosted refracted footage inside the letters + bright rim, word glides ±50px sine drift so the refraction shifts as it moves; frame-verified at both extremes) | Glass preset in bible (displacement 20/40, bevel edge 2 / light -35° / 0.40, CC Glass softness 10 / height 50 / displacement 100; Fast Box Blur radius unknown) |
| E-011 | 2026-11-14 | Kalyl @kalylsfilms — reel De7Jbq7IVCE (posted Oct 25, 2026, 4,723 likes, 321 comments) | Subject-glow Flicker: subject isolated (Magic Mask), inverted + desaturated, white Glow node over the subject only, flickering on/off over normal footage (DaVinci Resolve Studio 20) — NOT the E-001 text Flicker | demoed | flicker-demo-v1.mp4 (2.5s, 1080x1920, Matt's front photo, glow ON 3 frames / OFF 3 frames, frame-verified) | Flicker preset in bible (Glow size ~68.5 / intensity 1.0; flicker cadence 3 frames — starting number, unverified) |
| E-012 | 2026-11-18 | Will Vail @willrvail — reel Df2NAP3R7KC ("Viral Video Breakdown🔥") | 10-effect checklist (Flash Cut, Detail Shot, Slow Shutter, Distortion, Inverted, Object Reveal, Object Pop, Transitional Blur, Flash, POV Shot) | demoed | demo/willvail-e012-demo-v1.mp4 (25s, 10x2.5s, frames verified) | POV Shot reads as a tight handheld close-up, not true first-person (no hands footage in assets) |
| E-013 | 2026-11-20 | @tipsforcreators — reel DflASqBsfbG ("How to make a cinematic intro in CapCut", Nov 10, 526 likes) | Video-inside-text reveal: "NEW YORK" types out with a Cursor animation, then the text fills with moving Times Square footage, then splits open top/bottom to reveal the full footage | approved | demo/e13/text-reveal-fatt-matt-v1.mp4 (5s, "FATT MATT" per Matt, frames verified) | Matt Nov 20: "fire 🔥" — APPROVED. Text-as-mask via alphamerge; split must carry the black panels with the letters or the reveal is invisible (same footage under/inside) |
| E-014 | 2026-11-20 | Evan He @evanhe52010 (verified) — reel DerhyRARkZ2 (posted Oct 19, 2026, 2,408 likes, 6 comments) | Glowing text-wrap: pink neon text orbits a wine glass in a loop (CapCut "annular rolling"), glass cut out and layered in front so the text passes behind it and reads as wrapping the drink; Linear Mask reveals the text through the glass shape | approved | demo/e14/text-wrap-fatt-matt-v3.mp4 (5.0s, 1080x1920, "FATT MATT" pink neon rolling around the glass on a cylindrical wrap, frames verified) | Matt Nov 20: "Yaaaasssssssss ❤️❤️" — APPROVED. v1 REJECTED by Matt Nov 20: masking good but the path was wrong — text circled the stem and above the glass on a too-tall ellipse, coupe too small. v2 "a little better" per Matt Nov 20 but the text was flat — a straight strip sliding past the glass. v3: cylindrical wrap, per-letter projection (x = cx + R·sin θ, width × cos θ), one revolution per 5s at constant angular speed, loop closes exactly (mean abs diff 0.000). Tutorial video file not obtained (IG CLI post record carries no media URL) — steps from the reel-page summary + post record; demo uses Pexels cocktail footage, not the tutorial's clip |
| E-015 | 2026-11-20 | Raoul van Mullem @byrvm_contentcreation (verified) — reel DfHUFwnIjWJ (posted Oct 30, 2026, 2,325 likes, 14 comments) | Portal frame / shrinking screen: the video shrinks via a rounded-rectangle mask with keyframes into a small centered frame while the cut-out person layer stays full-size on top, so the person appears to walk into the floating portal; composited over black, title above | demoed | demo/e15/portal-frame-demo-v1.mp4 (6.0s, $0) — shrink reads, cut-out clean; person ends inside the portal, small, rather than looming in front of it | "Day 85 of recreating viral videos without AI" — CapCut only: Rectangle Mask (rounded corners) + keyframes, duplicate clip + Auto Removal (Remove BG) for the person layer. Tutorial video file not obtained (IG CLI post record carries no media URL) — steps from the reel-page summary + full caption; demo pending |
| E-016 | 2026-11-23 | GAKU @gakuyen (1.08M followers) — reel DdBVH4yzO3S ("How to Layer Sounds", posted Sep 8, 2026, 23,406 likes, 206 comments) | Fake-catch transition + 4-layer SFX stack: a bottle on a string, rotoscoped out, floats mid-air and is mime-caught; the catch is sold by four stacked sounds — Simple Riser, Synth Drop, Dramatic Whoosh, Laser Beam (pitch shifter for variations) | sound stack built | music-library/sfx/ — riser (2.0s), drop (1.0s), whoosh (1.2s), laser (0.7s), catch-stack (3.1s, all four layered, catch at 2.0s); all 48kHz stereo WAV + MP3, synthesized with ffmpeg, $0; FFT-verified (riser 290→800→1310Hz, drop 620→360→140Hz, laser 1350→360→80Hz, whoosh centroid 300→3300Hz) | Matt Nov 23: "add those synths to our stack, I'll deal with filming later" — the VISUAL (fake catch) is pending Matt filming it; the SFX stack is built and in the library. Tutorial video file not obtained (IG CLI post record carries no media URL) — steps from the reel-page summary + caption. Build: demo/e16/build_e16_sfx.py. ffmpeg gotchas: this build's `volume` filter evaluates `t` as NaN at init — time-varying gain must live inside aevalsrc expressions or use afade; `bandpass` takes `width_type=q:width=...`, not `q=...`, and its `f` takes no `t` (sweep = two fixed bands crossfading via afade) |

## Effect details

### E-005 — Will Vail: Match cut
- Source: @willrvail (Will Vail, Houston, 120K followers), reel
  DfV1c8mpSUi, posted Nov 4, 2026, 30,129 likes, 86 comments,
  ~55s, original audio. Caption: "Match Cut Effect — Viral Effect
  Tutorial". Watched in full + frame-stepped Nov 13.
- The effect: NOT a hard cut between different subjects. The same
  object — a black Fujifilm camera — stays in the same top-down
  framing, same central position and scale, while the background
  changes from a brown wooden desk indoors to green grass in a
  park. The change is a reveal, not a cut: an ink/blood transition
  used as a Luma Matte spreads the new background over the old
  around the still-centred camera.
- His 3-step recipe: (1) film the object at home on the desk;
  (2) film it outside at a park, same top-down framing and
  position; (3) in Adobe After Effects 2025, use an ink-blood
  transition downloaded off YouTube as a Luma Matte mask. That is
  all the instruction the reel gives — no tripod, distance,
  lighting, camera settings, or exact Luma Matte mode/layer order.
  The full breakdown is on his Patreon, not in the reel.
- Origin: an Adidas ad (he credits "Maurice Kelly" — spelling
  unconfirmed in the reel) with a black garment on grass, background
  fading in.
- Verified limits: no matched camera move or hand action in the
  two shots (both largely static top-down); the final result is
  shown only ~1–2s with no clean hold on the finished park frame;
  the ink/blood clip's YouTube source is never named; exact
  timings unverifiable (no timecode on web player). A commenter's
  "circle waves" claim is speculation, not his method.
- Demo (match-cut-demo-v1.mp4, 4s, 1080x1920, 30fps): a gold
  circle travels left-to-right; at 2s the scene flips night →
  sunset while the circle stays pixel-identical in position, size,
  and motion, then keeps travelling. Verified frame by frame
  across the cut. Built with ffmpeg, no After Effects anywhere in
  the chain. Note the difference from Will's version: the demo
  proves the hard-cut mechanics (same subject size/position/motion
  at the cut point), while Will's tutorial uses a Luma Matte
  reveal — two variants of the same match, both valid. The reveal
  variant gets its own demo if Matt wants it.
- Editor mechanics (hard-cut variant): pick two clips with the
  same shape/motion at the cut point; trim clip A to end on the
  match frame, trim clip B to start on the same frame (same
  subject size, position, and motion direction); hard-cut with
  ffmpeg trim + concat. Manual editor: drag both clips to the
  matching frame and hard-cut. AE only earns its keep on the
  polish around it (motion blur, speed ramps, morphs).
- Duplication angle for Klipr: same-subject / same-framing /
  background-swap is a filming recipe (shoot the object twice,
  keep it centred) plus a reveal transition in the editor;
  After Effects is his tool, not a Klipr requirement.
- Preset (stored for generation): Match Cut, two variants.
  Hard-cut: { match: same shape/motion/position at the cut frame,
  tolerance: roughly the same size and spot — the eye forgives
  a few percent at a fast cut, no pixel-perfect needed }.
  Reveal: { matte: ink-blood style, generated procedurally with
  ffmpeg (no YouTube download), reveal duration ~0.8s tunable,
  anchor: centre, tolerance: the spreading ink masks small drift
  — position within ~10% reads as clean }. Generation: feed any
  two clips + this preset to the worker — align by the anchor
  (nudge scale/position in post to line up), then hard-cut or
  reveal with the matte. Manual editor: a ghost-frame overlay
  (clip A's last frame faintly over clip B while trimming) lets
  the user line it up by eye.

### E-006 — Will Vail: 10-effect checklist (@nvision.media edit)
- Source: @willrvail, reel Deb-VcJRpxp, posted Oct 13, 2026,
  96.3K likes, 966 comments, 1.2M views, pinned. Watched without
  sign-in Nov 13 (links play without login — liking/commenting
  needs one).
- What it is: NOT a step-by-step tutorial. A reaction/breakdown —
  Will watches a music-video-style edit by @nvision.media and
  names the effects on an on-screen "EFFECTS" checklist while an
  inset of the edit plays beside him. No app, settings, keyframes,
  or build steps are named or shown. Caption asks viewers to
  comment which effect they want a tutorial for.
- The 10, in checklist order: (1) Masking (hook, no separate
  narration captured); (2) Wipe the Frame — "Clean wipe the frame
  transition, opening up to a wide angle Euro shot"; (3) Layer
  Effect — "The new trendy layering effect"; (4) Sound Wave —
  "with the sound wave effect right on the base"; (5) Clone Effect
  — same subject duplicated in frame, returned to several times;
  (6) Flash Effect — quick flashes between cuts to keep pace;
  (7) Silhouette Overlay — "A sick inverted silhouette shot with
  an overlay where you can see the videos changing in the
  background inside of that silhouette"; (8) Lyric Pop — "The
  lyrics pop in with another clone effect"; (9) Slowmo — "the slow
  mo shot to give the audience a little bit of breather with some
  flash effects"; (10) Handheld — "The more silhouette handheld
  shots, that's the movement."
- Cross-refs: Silhouette has its own tutorial reel (DehH4DPRDqq);
  Mask has its own (DfW61h_h91b). To reproduce any of the 10 from
  this reel alone, work from the names with your own editor —
  there are no build instructions here.

### E-007 — Will Vail: clean-plate / rotoscope jump ("Viral Hook Tutoiral")
- Source: @willrvail, reel DfaKFkJB3eD, posted Nov 6, 2026,
  40.2K likes, 56 comments. Watched in full with sound, 3x, no
  sign-in. (Title spelled "Tutoiral" on Instagram.)
- The trick: he jumps onto his bed, but the bed is erased from
  the room while he's in the air — he jumps toward empty floor
  and lands on a bed that wasn't there a moment before.
- Steps, as he names them: (1) jump onto the bed; (2) grab a
  frame of the bed itself; (3) bring it into AI and remove the
  object — that leaves a "clean slate" (clean plate of the room,
  bed removed); (4) put the clean slate on the bottom layer;
  (5) rotoscope yourself jumping onto the bed (cut yourself out,
  layer over the clean plate); (6) as soon as you're about to
  land, bring the original clip back in.
- Gaps (unverified, do not guess): NO app or AI tool named —
  neither the editor nor the object-removal tool; no settings,
  keyframes, masks, feathering, or cut timing; which frame to
  grab and how many frames before landing to cut are never said;
  the rotoscope is named, never shown; the landing cut itself
  was motion-blurred and couldn't be confirmed frame by frame.
  Full detail is deferred to his Patreon.
- Credit: the effect is by "CJ filmed it" (his words; exact
  handle unverified — possibly CJFilmedIt). He says he used AI
  because he "don't want to move my bed."
- On-screen: big white bubble-letter "WILL" graphic in the
  talking-head shots; auto-captions of his speech only; a small
  "sony" watermark on the demo footage. No title card or step
  graphic.

### E-008 — Will Vail: Silhouette effect
- Source: @willrvail, reel DfnLpaPoNIf ("Viral Silhouette Effect
  🔥", 22.9s, 720x1566 — file: demo/e8/silhouette-tutorial-source.mp4).
  Watched in full, frame-stepped Nov 18. REPLACES DehH4DPRDqq (Oct
  15, 13.9K likes) as the canonical source — same 8 steps, this cut
  shows the Premiere Pro UI for each step (timeline, effects
  panels, blend-mode dropdown). Effect by @nvision.media.
- What it is: a person moving center-frame becomes a solid black
  silhouette, and scenic/moving clips placed underneath show
  through it — the person is a black cut-out filled with footage
  (demo: bright landscape with a colourful sun). The background
  is blown out to near-white so the black figure is the only
  thing left, and a Screen blend makes the black transparent to
  the clips below.
- Steps (narration + on-screen checklist agree): (1) video with
  motion — "a video of you doing some kind of movement in the
  center"; (2) DUPLICATE the video; (3) ROTOSCOPE yourself out
  of the top video; (4) CRANK EXPOSURE on the bottom layer "to
  make it almost all white"; (5) MAKE YOURSELF BLACK; (6) NEST
  them; (7) OPACITY TO SCREEN — "change the opacity to the
  screen" (blend mode Screen on the nested clip); (8) ADD CLIPS
  under the nested video. Closing: "And now you got this."
- Demo: silhouette-demo-v3.mp4 (2.5s, 1080x1920, frames
  verified, Nov 14) — rebuilt after Matt's verdict on v2
  ("looks like we laid black over the video and erased some
  to reveal the image"): pure black background + clip inside
  his TRUE face outline (MediaPipe Face Mesh face oval, 36
  points in perimeter order, scaled 1.3x, clean 2px edge),
  trained Layered "SILHOUETTE / effect" title. Lessons: the
  darkened-photo base let the cap/jacket/car show through and
  the soft blurred edge read as an eraser smudge; person
  segmentation was the wrong tool (shoulders fill the frame);
  FACEMESH_FACE_OVAL is connection pairs, not outline order —
  taking p[0] scrambles the polygon. v1/v2 superseded. This is
  the face-shape variant Matt asked for, not the rotoscope +
  Screen construction — the real method still needs a moving
  center-frame clip of him. Nov 18: v3 SUPERSEDED by Matt — the
  formula is the 8 steps above (true full-body rotoscope +
  Screen), not the face-oval construction. Rebuild pending his 2
  videos (one of him + one other). v4 built Nov 18 from those 2
  videos (couple sunset selfie + ocean sunset): MediaPipe selfie
  segmentation (venv-mp10), exposure 90% toward white, Screen over
  looped scenic with 8-frame dissolve at the seams, scenic leveled
  80–210, title black block + white shadow + gold script
  (white-on-black illegible on near-white). Frame-verified
  1/4/6.6/8/11/13.1/15s. Gaps: crown soft where pale scenic sky
  meets the heads (~11–13s), the scenic's wading woman visible
  inside the silhouette (reads as a person in the waves), hair edge
  least crisp late in the clip. Matt Nov 18: "Way better than
  before" — v4 APPROVED.
- Gaps (unverified, do not guess): NO app named anywhere — the
  editor is shown but unlabelled (commenters ask "which app",
  "Can I do it in CapCut", "Who can do this in Davinci"); no
  exposure slider value — target is only "almost all white";
  "opacity to screen" is ambiguous (blend mode vs opacity
  control); final step's heading only "UNDER" was legible;
  no clean close-up of the nest operation or the clips being
  added under the nested video.
- Note: this is the REAL method behind the "Silhouette Overlay"
  name in the E-006 checklist. The E-006 demo used a shape-mask
  version (silhouette shape + clip inside) — a different
  construction that reads the same on screen.

### E-009 — Will Vail: Collage Effect
- Source: @willrvail, reel DeejE_0xJe0, posted Oct 14, 2026,
  601 likes, 417 comments, ~14s. Watched in full with sound,
  several times, no sign-in.
- What it is: several different clips shown at once, side by
  side in vertical strips inside one frame, all playing at the
  same time — a split-screen multi-clip collage, "moving
  postcards from Los Angeles." Opens with three strips (left:
  dark car-window/interior; center: silhouetted man at dusk;
  right, widest: couple on an LA street with the downtown
  skyline). Then a letterboxed title shot, "MOVING POSTCARDS
  FROM LOS ANGELES" (LOS ANGELES large red), and it ends with
  the couple's clip filling the whole frame.
- Steps: NONE. No build steps, no app, no narration at all
  (music only, no title/artist given). The only build hint is a
  static timeline screenshot — unreadable even enlarged 3x
  (stacked colored tracks, no clip/track names, durations,
  keyframes, or settings; software unlabelled, looks
  Premiere-style but unconfirmed) — plus the caption offer:
  comment "Timeline" and he sends a drag-and-drop timeline file
  to drop your own videos into. That file's contents are
  unverified (getting it requires commenting, which I did not do).
- On-screen: top "COLLAGE EFFECT" in yellow torn-paper
  lettering on a blue grid; below the preview a timeline
  screenshot; bottom "COMMENT 'TIMELINE' TO GET THE EFFECT."

### E-010 — Will Vail: Viral Glass Text Effect
- Source: @willrvail, reel DfYJ3-0xT2Y, posted Nov 5, 2026,
  2.7K likes, 17 comments, ~35-40s. Watched in full with sound,
  several times (auto-loops), no sign-in. A tutorial — but a
  compressed speed-run: 11-step checklist plus effect settings,
  showcase demo at the start and end.
- What it is: huge translucent glass-like text over footage —
  the scene behind the letters is visibly refracted, warped
  and bent through the letterforms, with bright edges. Demo
  word "CALIFORNIA" over a beach/sunset silhouette scene.
  Opening title card: "HOW TO DO THIS EFFECT… GLASS TEXT
  EFFECT". Matt: "looks kinda hard to me lol".
- Method (Adobe After Effects only), 11 steps: (1) Drop
  Footage / (2) Add Text Layer / (3) Precomp Text / (4) Name
  "Text Matte" / (5) Duplicate Clip / (6) Displacement Map /
  (7) Fast Box Blur / (8) Pick Whip / (9) Alpha Matte / (10)
  Bevel Alpha / (11) CC Glass. Layer order: original footage
  bottom, duplicated footage on top; the duplicate carries
  Displacement Map, Bevel Alpha and CC Glass, track matte =
  Alpha Matte from the "Text Matte" precomp; Fast Box Blur is
  applied to the text layer inside the precomp. Sample text in
  his comp: "HELLO" over a desert-highway/sunset clip.
- Settings (read by zooming paused stills of the small Effect
  Controls inset): Displacement Map — layer "1. Tex…"
  (truncated, inferred Text Matte), horizontal Luminance max
  20.0, vertical Luminance max 40.0, Center Map, Expand Output
  checked, Wrap Pixels Around unchecked. Bevel Alpha — edge
  thickness 2, light angle 0x -35.0°, light color white, light
  intensity 0.40. CC Glass — bump map "1. Tex…" / Source,
  property Lightness, softness 10.0, height 50.0,
  displacement 100.0; Light and Shading sections collapsed,
  no values visible.
- Gaps (unverified, do not guess): Fast Box Blur radius /
  iterations never legibly shown (inset shows the precomp
  viewer instead during that line). CC Glass Light and Shading
  values unknown. Displacement Map layer never spelled out on
  screen. No font name or size, no footage source, no comp
  size/frame rate, no keyframes, no masks, no export step.
  Pace is the top complaint ("You're talking too fast bro") —
  as a follow-along guide it is incomplete; as a checklist it
  is complete.
- Demo: glass-text-demo-v3.mp4 (2.5s, 1080x1920, frames
  verified, Nov 14) — "TATTOO" in Sidestream Block Heavy over
  the high-contrast skull/rose arm clip per Matt ("try it with
  a different more contrasted photo or video"), frosted
  refracted footage inside the letters + bright rim. v1 read
  as a white outline, not glass — the skin background is too
  flat for a small shift to show, so v2 frosted the layer
  inside the letters (blur 6 + scale 1.12 + shift -16/-12 +
  brighten 15%) and thinned the rim (stroke 2, alpha 0.35);
  v2 was still faint on the dark footage, so v3 lifts
  brightness to 1.35, blur 4, rim 0.5.
- v4 (Nov 14, per Matt: "add motion to the glass word behind
  the image"): the word glides ±50px on a sine drift, looping
  cleanly over the 2.5s — the refraction shifts as the word
  moves over different parts of the scene. Frame-verified at
  both extremes (t=0.6s right, t=1.9s left).

### E-011 — Kalyl: Subject-glow Flicker
- Source: @kalylsfilms (118K followers), reel De7Jbq7IVCE, posted Oct 25,
  2026, 4,723 likes, 321 comments, Los Angeles. Watched via page summary
  Nov 15 (no sign-in). Matt, Nov 14: "This flicker effect is fire. Let's
  train on it lock it into our db and do a demo" — after finishing the
  talking-head video first, which was done.
- What it is: a DaVinci Resolve Studio 20 tutorial, NOT a text effect.
  The subject flashes into a bright white glowing silhouette and back,
  over otherwise normal footage. Do not confuse with E-001 Flicker
  (Kalyl's font-game reel: text on/off every other frame + glow) — same
  creator, same word, different effect.
- Method (his steps, in order): (1) make a Fusion clip; (2) Fusion page,
  Shift+Spacebar, add a Magic Mask tool to isolate himself from the
  background; (3) track the mask; (4) Color page, invert the image via
  Curves and desaturate it; (5) back in Fusion, add a Glow node to the
  masked subject — Glow Size ~68.5, Glow intensity 1.0. He shows it on
  himself in several clips (one: "about to hit the gym"). Closes pitching
  his editing class ("comment CLASS") and signs off as Kalyl.
- Demo: flicker-demo-v1.mp4 (2.5s, 1080x1920, 30fps, frames verified at
  n=3 normal / n=12 glow-on) — Matt's front photo, slow push-in 1.0→1.03,
  6 frames normal first, then glow ON 3 frames / OFF 3 frames repeating.
  Glow state = subject inverted + desaturated + brightened 1.35, white
  halo (blurred mask, screen blend). Build: demo/e011/
  (build_flicker.py + preview_flicker.py, mask.png, checks/).
  Subject isolation here is OpenCV GrabCut, not Magic Mask — MediaPipe
  `solutions` is NOT available in the current ~/.venv-ml (mediapipe
  1.1.0 has no `solutions` submodule; the e8 scripts' mp.solutions calls
  fail the same way now), so GrabCut is the stand-in. A wider GrabCut
  rect was tried and rejected — it leaked the mask into the light wall /
  red door on the right; the kept rect (130,330,830,1590) holds the
  background clean. Known v1 flaws: a thin black stripe at the right
  shoulder edge where the mask ends mid-shirt, the chain reads dark in
  the glow state (bright silver inverts to dark — faithful, not a bug),
  and one small stray mask patch on the left edge. v2 only if Matt
  wants it tighter.
- Gaps (unverified, do not guess): flicker cadence is never stated —
  the 3-frame on/off is a starting number to tune; whether he keyframes
  the Glow on/off or cuts between two versions is not shown; no tracking
  settings, no Curves values beyond "invert + desaturate"; the "gym"
  example clip's exact timing is not captured.
- Preset (stored for generation): Subject Flicker { isolate: subject
  mask (Magic Mask / GrabCut), invert: curves invert + desaturate,
  glow: size ~68.5 / intensity 1.0 (scale to frame), flicker: ON 3f /
  OFF 3f at 30fps (tunable), background: untouched }.

### E-012 — Will Vail: 10-effect checklist (@sametxhunter tools edit)
- Source: @willrvail, reel Df2NAP3R7KC, posted Nov 17, 2026,
  51K likes, 864 comments, 34.5s. Caption: "Viral Video
  Breakdown🔥". Watched in full (Matt's screen recording) +
  frame-stepped Nov 18.
- What it is: same format as E-006 — a reaction/breakdown, not a
  tutorial. Will talks to camera (upper ~55% of frame) while an
  inset of a @sametxhunter workshop/tools edit plays below him
  (credited bottom-left "sametxhunter / Samet Avci"). An
  "EFFECTS" checklist builds top-right as he names each one, and
  a big heavy white word flashes centre-frame on his speech
  beats (FLASH, DETAIL, SHOT, SLOW, TRANSITION, DISTORTION,
  INVERTED, OBJECT, REVEAL, POP, BLUR, POV). No app, settings,
  keyframes, or build steps are named or shown.
- The 10, in checklist order, with the inset visual each time:
  (1) Flash Cut — hard flash cuts between wrench close-ups on a
  red pegboard; (2) Detail Shot — tight close-up of the wrenches;
  (3) Slow Shutter — motion-blurred hand/tool movement;
  (4) Distortion Effect — wavy/liquid distortion over the
  workshop scene; (5) Inverted Effect — inverted colours, man
  holding a tool in the workshop; (6) Object Reveal Effect —
  tool revealed out of a dark frame onto a blue dotted mat;
  (7) Object Pop Effect — wrench / caliper popping into frame
  on the mat; (8) Transitional Blur — blurred transition
  between the tool shots; (9) Flash Effect — white flash frames
  between cuts; (10) POV Shot — first-person hands-on-the-bench
  shots.
- Closing (~18–34s): he recaps the edit's overall craft over
  wrench-rack shots — sound design, facing the camera — with the
  same flashing-word treatment (A FLASH, FANTASTIC, EFFECT,
  FACING, EVERYTHING, SOUND, DESIGN).
- Cross-refs: Flash Effect and POV Shot also appear in the E-006
  checklist (different edit); Inverted Effect is the same name
  as the E-008 silhouette's "inverted silhouette" step, different
  construction. To reproduce any of the 10 from this reel alone,
  work from the names with your own editor — there are no build
  instructions here.
- Gaps (unverified, do not guess): the full caption is truncated
  in the recording ("Elements from sam..."); no per-effect
  timing beyond the checklist build order; the inset edit's
  original audio/music is not identified; no app named.
- Prompted version (Nov 18, Matt's ask — "generate a video using
  these tricks in a single video, thru prompting, using me"):
  demo/e12/willvail-e012-prompted-matt-25s.mp4 (25.25s, 828x1108,
  Kling v3.0-std, matt-front.jpg as first-frame on every shot,
  $4.41 total, 7 jobs). 9 of 10 tricks read — Inverted would not
  render in either attempt (retry included). Every shot opens on
  his face (first-frame anchor), jar label garbles in close-ups,
  shirt reads "INFINITE INDUSTRIAL" from the reference photo.
  Individual shots: demo/e12/e012-prompted-shot1/2/3b/4b/5.mp4.

### E-013 — @tipsforcreators: Video-inside-text reveal ("NEW YORK" intro)
- Source: @tipsforcreators (CONTENT CREATION TIPS | Photo & Video
  Editing Tutorials, 130K followers), reel DflASqBsfbG, posted Nov 10,
  2026, 526 likes, 1 comment. Caption: "How to make a cinematic intro
  in CapCut". Hashtags #capcutpioneer #1mincapcut #contentcreationtips
  #mobileediting #capcut. The tutorial video file itself was NOT
  obtainable (the IG CLI post record carries no media URL) — the steps
  below come from the reel-page summary + post record, not from
  frame-stepping the video itself.
- What it is: a cinematic text-reveal intro. The word "NEW YORK"
  types out over black, then the letters fill with moving Times Square
  night footage, then the filled text splits open — top half slides
  up, bottom half slides down — revealing the full footage underneath.
- Steps (as the reel names them): (1) black background clip ~8s;
  (2) text "NEW YORK" in a bold white font; (3) "Cursor" typing
  animation from CapCut's Animations menu; (4) export that text clip
  as a separate video; (5) back in the main project over Times Square
  night footage, add the exported text video as an overlay; (6) blend
  mode "Darken"; (7) horizontal mask applied; (8) overlay duplicated,
  second copy inverted; (9) keyframes at the end of the Dottie Cursor
  animation move one layer up and the other down, revealing the city
  video through the letters; (10) final: the text filled with the
  moving street scene, cursor blinking before the reveal completes.
- How Darken does the fill: the exported text video is white text on
  black. Darken takes the darker pixel of the two layers — white
  letters (255) let the footage through, black background (0) stays
  black. So the footage shows only inside the letters.
- Demo: text-reveal-fatt-matt-v1.mp4 (5.0s, 1080x1920, 30fps,
  frames verified Nov 20) — Matt's words "FATT MATT" (Anton) instead
  of "NEW YORK". Phase A 0–2s: types out letter by letter with a
  blinking cursor, white on black. Phase B 2–3s: full text filled
  with moving rainy Times Square footage (text as mask via
  alphamerge), cursor blinking at the end. Phase C 3–3.8s: split
  reveal — the whole Phase-B frame splits at the text midline, top
  half slides up off-frame, bottom half down off-frame, revealing
  the clean footage. Hold 3.8–5s: clean footage. Build:
  demo/e13/ (build_text_reveal.py, 150 PIL mask frames, checks/).
  Footage: the Pexels rainy Times Square clip reused from the
  capcut-cinematic v3 build (footage/clip4.mp4, 19933501).
- Key construction lesson (found by failing twice): the split must
  carry the BLACK panels with the letters. Sliding the transparent
  mask halves alone is invisible — the filled letters are the same
  footage as the base underneath, so nothing changes on screen. The
  reveal reads because the black panels slide apart with the letters
  riding on them. Two more ffmpeg gotchas hit on this build:
  (1) a filter output feeding two consumers needs an explicit
  split= — the auto-split re-fed the untrimmed 24s footage and the
  first output came out 24.1s; (2) overlay enable= desyncs the
  downstream overlay (the [blk][ft2] overlay enabling at t=3 made
  the filled layer vanish from 3.0s) — the build uses explicit
  segments + concat instead, no enable= anywhere.
- Gaps (unverified, do not guess): exact typing speed (the demo uses
  ~0.2s/char); the mask orientation (the demo splits along the
  horizontal midline of the text, top half up / bottom half down,
  matching the keyframe description); what "inverted" does to the
  second copy beyond the summary's one word; whether the cursor is
  the Dottie Cursor or the plain Cursor preset (the summary names
  both); the black clip's exact length ("about 8 seconds").

### E-014 — Evan He: Glowing text-wrap around a wine glass
- Source: @evanhe52010 (Evan He, verified, 3,296 followers), reel
  DerhyRARkZ2, posted Oct 19, 2026, 2,408 likes, 6 comments.
  Caption not captured beyond the page summary; hashtags
  #capcutpioneer #1mincapcut #capcut #tutorial #videoediting.
  Tutorial video file NOT obtained — the IG CLI post record carries
  no media URL, so the steps below come from the reel-page summary
  + post record, not from frame-stepping the reel itself.
- The effect ("glowing wine glass" text-wrap): a blue-lit cocktail
  in a wine glass on a laptop keyboard, liquor bottles behind.
  Text "GLOWING WINE GLASS" in a bold font with shadow settings;
  Animations → "annular rolling" makes the text loop in a circle
  around the glass. To make the text read as INSIDE/behind the
  glass rather than over it: duplicate the video clip, add it as
  an overlay, Custom Cut Out to isolate just the wine glass, move
  that layer in front of the text; then a Linear Mask, positioned
  so the text becomes visible through the glass shape. Final:
  pink neon text continuously orbiting the glowing drink.
- Demo (Nov 20, $0 ffmpeg + PIL): demo/e14/text-wrap-fatt-matt-v1.mp4
  (5.0s, 1080x1920, 30fps, silent). "FATT MATT" in pink neon
  (Anton, glow + dark-pink outline) orbits a green coupe glass
  from Pexels (Close-Up Video of a Cocktail, cottonbro, 8942665,
  2160x4096, seconds 5–10, glass static after the hand leaves).
  Orbit: ellipse centre (460, 830), rx 280, ry 420, one orbit per
  4s starting at the top. Glass cutout on top: green-liquid HSV
  segmentation + analytic rim/stem/base mask (GrabCut leaked into
  the white counter and bokeh — abandoned). Frame-verified:
  top fully visible; both side crossings show only the letters
  outside the bowl ("MATT" right, "FAT" left); bottom crossing
  hides one letter behind the stem. Build: demo/e14/build_e14.py,
  checks in demo/e14/checks/.
- v1 REJECTED by Matt (Nov 20): "It's circling the glass stem to above
  the glass. It's not doing the rotation as a loop. Orbiting the
  vertical of the glass. And try a bigger glass. The stem doesn't show
  the effect properly cuz the stem is so small." Masking was good
  (text did disappear under the glass) — the PATH was wrong: the tall
  ellipse (ry 420) sent the text down to the thin stem and up into
  empty air, and the coupe was too small in frame.
- v2 (Nov 20, $0, per-frame PIL composite): proper wine glass, big in
  frame — Pexels 4622857 (Artem Podrez, fizzy wine glass, 2160x3840,
  10s, static; seconds 2–7). Glass cutout from an analytic mask fitted
  to measured Canny bowl edges (rim y~235, widest x 250..834, bowl
  bottom y~1100), inset ~8px. Horizontal LED-sign ticker: flat ring
  centre (542, 660), rx 360, ry 25 — text stays in the bowl's vertical
  band (y 635..685) the whole loop. Two-layer: front-half text pasted
  ABOVE the glass cutout (visible over the liquid), back-half text
  BELOW it (hidden by the glass). Front pass linearized to a constant
  576 px/s (uniform angular speed dwells at the turns — the opposite
  of a ticker). Orbit period 2.5s, exactly 2 orbits in the 5.0s clip,
  first/last frames match. Frame-verified: full "FATT MATT" centred
  over the liquid mid-sweep; back pass fully hidden; side crossings
  cut exactly at the glass edge ("FATT M" / "MATT" slivers); pace
  measured at 0.25s steps -134/-154/-153/-135px (expect -144).
  Key lesson (found by frame-checking): a single glass cutout layered
  on top hides the text wherever it overlaps the bowl, so the front
  pass never exists — the text must be composited in two layers.
  Build: demo/e14/build_e14_v2.py, checks in demo/e14/checks-v2/.
- v2 judged by Matt (Nov 20): "a little better" — but the text was
  flat: a straight strip scrolling horizontally past the glass. His
  direction: "Imagine the scrolling led was circular around the
  glass" + "The text should roll around." The band must ROLL —
  letters turning with the ring, not sliding.
- v3 (Nov 20, $0, per-frame PIL composite): cylindrical wrap.
  "FATT MATT" rendered as individual neon letters placed on a circle
  (R 360) around the glass's vertical axis at bowl height (cy 660);
  per letter, screen x = cx + R·sin(θ), horizontal scale = cos(θ)
  (full width at the front, edge-on at the sides, flipped at the
  back), letters stay upright — the turning IS the foreshortening,
  no in-plane rotation. Constant angular speed, one full revolution
  per 5.0s clip; loop closes exactly (frame t=5.0 vs t=0 mean abs
  diff 0.000). Same glass cutout + two-layer composite as v2.
  Phrase 519px wide, subtends ~83° of the ring (end letters ±37°,
  ~25% narrower at the front). Frame-verified: front letters
  wide/upright with visibly narrower ends; side crossings show the
  text compressed and turned at the bowl edge; back pass hidden
  except a sliver peeking past the edge; pace check shows pink-pixel
  count falling 31,522 → 6,191 as the text rounds the side
  (foreshortening, measured). Build: demo/e14/build_e14_v3.py,
  checks in demo/e14/checks-v3/.
- Applied: Budder jar (Nov 20, $0, per-frame PIL composite) — the v3
  recipe on a STILL photo instead of video: demo/e14/budder-jar-wrap-v1.mp4
  (5.0s, 1080x1920, 30fps, silent). Text "Blue Dream Budder" (Matt's
  wording) in the same pink neon, rolling around Matt's jar photo
  (black 8 oz jar, blue label band, silver "Dream Tattoo Company"
  script, "#bluedreambudder", "8 oz", batch #220105). Photo scaled
  to 1080 wide over a blurred-fill background of itself (mirror-fill
  style, jar fully in frame); ring around the jar body at the label
  band (centre (540, 1060), R 480, jar half-width ~432 at band
  height). Jar mask: gray < 150, largest connected component, holes
  filled (the white lid label + silver script are bright and would
  otherwise be holes), closed + 2px soft edge. Phrase 756px wide,
  subtends ~90° of the ring. Frame-verified: front letters
  wide/upright over the label band (pink reads cleanly on the dark
  blue); side crossings compressed at the jar edges; back pass
  hidden behind the jar except a sliver; text stays in the label
  band the whole loop (never over the lid, never below the jar);
  loop closes exactly (mean abs diff 0.000). Build:
  demo/e14/build_budder_jar_wrap.py, checks in
  demo/e14/checks-budder/.
- Applied: Budder jar v2 (Nov 20, $0) — APPROVED by Matt Nov 20 ❤️.
  Matt's note on v1: "Can u wrap
  it in the same angle as the container." v1's ring was FLAT horizontal;
  the jar photo is shot from slightly above, so the label band follows
  a shallow elliptical curve. v2 puts the letters on an ELLIPTICAL ring
  that hugs the jar's own curve: centre (540, 945), R 480, RY 137
  (ratio 0.285, max tangent tilt 15.9°), letters at
  x = cx + R·sin θ, y = cy + RY·cos θ, rotated tangent to the path by
  atan2(RY·sin θ, R·cos θ). Measured from the photo: label-band bottom
  edge ellipse ratio 0.428 (least-squares fit, max resid ~5px); lid-top
  ellipse ratio ~0.21-0.25; a close phone camera sees a different ratio
  at every height, so the lid ratio alone understates the band's curve
  — RY 137 is set from the band's own middle line (front middle 1072,
  side middle 954, dip 118px on the jar surface scaled to R 480).
  Frame-verified: front letters arc down at the centre and rise toward
  the sides, tilted tangent to the path, staying in the label band;
  side crossings compressed and turned at the jar edges; back pass
  hidden; loop closes exactly (mean abs diff 0.000). Build fix found
  in verification: edge-on letters rotated ~70-90° smeared their glow
  into pink spikes past the jar edge — fixed by fading letters out as
  they turn edge-on (front full |cos θ| ≥ 0.45, gone by 0.10; back
  fades faster, full ≥ 0.60, gone by 0.35). Build:
  demo/e14/build_budder_jar_wrap_v2.py, checks in
  demo/e14/checks-budder-v2/. File: demo/e14/budder-jar-wrap-v2.mp4.
- Applied: Budder jar v3 (Nov 20, $0) — APPROVED by Matt Nov 20 ❤️.
  Matt's note on v2: "It kinda
  disappears at the edges. But the geometry is on point." Geometry
  UNCHANGED (same elliptical ring, centre (540, 945), R 480, RY 137).
  Two fixes. (1) Glow/core split: each letter is now a GLOW canvas +
  a CORE canvas (crisp text + stroke, tight crop). The glow still
  fades out as the letter turns edge-on (full |cos θ| ≥ 0.50, gone by
  0.15) but the CORE stays visible through the side crossings (full
  |cos θ| ≥ 0.15, gone only at 0.02, truly edge-on) — the text wraps
  around the jar's edge instead of dissolving before it, and the back
  pass is still hidden by the jar mask, not by fading. (2) SHEAR, not
  rotation: v2 rotated each letter by the tangent angle, which at the
  sides (70-90°) turned the letter's whole height into a long diagonal
  pink streak fanning past the jar edge. On a real wrapped label the
  letter's vertical axis stays vertical and only its baseline tilts,
  so v3 shears (baseline tilt tan φ = −sin θ·(RY/R)/|cos θ|, verticals
  stay vertical) — side letters are thin vertical slivers hugging the
  edge. Verified: side crossings show "Blue D..." / "udder" present,
  compressed and turning at the jar edges; 0 hot-pink px past x 40 /
  1040 at every check (spikes gone); front arc unchanged; back pass
  hidden except a sliver; loop closes exactly (mean abs diff 0.000).
  Build: demo/e14/build_budder_jar_wrap_v3.py, checks in
  demo/e14/checks-budder-v3/. File: demo/e14/budder-jar-wrap-v3.mp4.
- STANDING RULE (Matt, Nov 20): the ring's tilt is measured from the
  INDIVIDUAL IMAGE being wrapped — its own lid/band ellipse — never a
  fixed angle carried across images. The v2/v3 numbers (RY 137, ratio
  0.285) belong to THIS jar photo only. build_budder_jar_wrap_v3.py
  carries a "MEASURE PER IMAGE" block with the full measurement chain
  (band middle-line dip -> RY; band bottom-edge ellipse ratio; jar
  centre/half-width from the mask) plus measure_from_image(), which
  re-derives the robust quantities from the photo + mask and ASSERTS
  they match the block — running the script on a new photo without
  re-measuring fails loudly instead of silently reusing this jar's
  angle. (A full Fitzgibbon ellipse fit is ill-conditioned on this
  shallow arc — singular matrix twice — so the working ratio check is
  a narrow-range quadratic fit; RY itself is hand-measured from the
  band middle-line dip because the band top edge is not
  colour-separable from the black lid.)
- Gaps (unverified from the page summary): whether CapCut's
  annular rolling also rotates the text to stay tangent to the
  path (demo keeps the text horizontal); the exact Linear Mask
  shape/position; the font and shadow values; typing/cursor
  details (none in this trick). v2's glass is a proper wine glass
  (not the tutorial's blue-lit cocktail on a laptop), and the text
  is Matt's words.

### E-015 — Raoul van Mullem: Portal frame / shrinking screen
- Source: @byrvm_contentcreation (Raoul van Mullem, verified,
  488,378 followers), reel DfHUFwnIjWJ, posted Oct 30, 2026,
  2,325 likes, 14 comments. Caption (full, from the IG CLI post
  record): "Day 85 of recreating viral videos without AI. This
  shrinking screen effect looks complicated, but it's actually
  super easy to recreate in CapCut. Start by recording yourself
  tapping the camera a few times before running away. Inside
  CapCut, use a Rectangle Mask with rounded corners and animate
  it with keyframes to make your video shrink into the center of
  the screen. Then duplicate your clip, use Auto Removal to cut
  yourself out, and place it on top to create that cool layered
  effect. No AI. Just masks, keyframes, and a little creativity."
  Hashtags #CapCut #VideoEditing #CreativeTransitions. Tutorial
  video file NOT obtained — the IG CLI post record carries no
  media URL, so the steps below come from the reel-page summary +
  caption, not from frame-stepping the reel itself.
- The effect ("portal frame"): a creator in a forest appears to
  walk into a floating rectangular portal. The shoot: record
  yourself tapping the camera a few times, then run away
  (shot #1). In CapCut: (1) Rectangle Mask with rounded corners
  on the clip; (2) keyframes animate the mask so the video shrinks
  from full-screen into a small centered frame; (3) duplicate the
  clip, Remove BG > Auto Removal to isolate the person; (4) place
  the cut-out person layer on top, composited over a black
  background. Final: the masked video plays inside the portal
  frame with the text "a day in the FORREST" above it. The demo
  in the reel: the creator introduces it from a sandy beach
  (sunglasses, black t-shirt), titled "HOW TO MAKE THIS PORTAL
  FRAME."
- Demo: BUILT Nov 20 ($0) — `demo/e15/portal-frame-demo-v1.mp4`
  (6.0s, 1080x1920, 30fps, silent), build `demo/e15/build_e15.py`,
  checks in `demo/e15/checks/`. Stock: walking clip = Pexels
  40397014 (Luk Sauvage, man in plaid shirt walking away down an
  autumn path, 8.1s); portal world = Pexels 15365455 (Groeneveld,
  sunburst through forest, 22.9s). Chosen over the sunrise-silhouette
  walker (18089050): stronger motion, but selfie segmentation
  INVERTS on it (t=8 mask is the bright fog, person is the hole) and
  the dark silhouette vanishes on black. MY choices (not the
  tutorial's — the caption gives none): walking clip sped 1.25x;
  portal full-screen 0.0-0.8s, ease in-out shrink 0.8-3.6s to a
  final 540x960 frame centered (540, 960), corner radius 0->48px,
  hold to 6.0s; title "a day in the FOREST" (tutorial spells it
  "FORREST") in Layered house style, fades in 0.4-1.2s; person
  layer full-size on top, 1.10x brightness lift, masks = selfie seg
  + 3-frame average + open 3/close 5 + LARGEST COMPONENT ONLY +
  1px feather. Verified on frames: shrink reads, cut-out edge is
  clean (no smudge, no stray blobs), title fixed in v2 (v1's script
  cut through the middle of FOREST). Honest gap: the person ends
  INSIDE the portal, small, rather than looming full-size in front
  of it — the stock walker shrinks as he walks away, so the
  "stays full-size" staging of the tutorial doesn't fully land;
  the walk-into-the-portal read still lands.
- Gaps (unverified from the page summary): the exact shrink
  timing/keyframe count, the portal's final size/position, the
  mask corner radius, whether the person layer is scaled or
  full-size, the title font.

### Showcase — all effects in one video (Nov 14)
- File: all-effects-showcase-v1.mp4 (45.5s, 1080x1920, 30fps,
  13.3MB, frames verified at 5 timestamps). Built per Matt:
  "create a video utilizing all the edits we've learned in
  one shot." 18 segments, in order: (1) Layered title
  "EFFECTS / reel" (E-001), (2) circle-mask reveal (E-006),
  (3) Shuffle "TATTOO" (E-001), (4) Collage 3 strips (E-009),
  (5) Wipe (E-006), (6) Match cut, 3s (E-005), (7) Glass text
  drifting (E-010), (8) Glitch bursts (E-002), (9) Layer
  slide-in (E-006), (10) Sound wave (E-006), (11) Clone 3x
  (E-006), (12) Flash cuts (E-006), (13) Typewriter (E-003),
  (14) Lyric pop (E-006/E-003), (15) Slowmo (E-006),
  (16) Handheld (E-006), (17) 5-shot sequence (E-004),
  (18) Flicker "SHYFTD / ink" end card (E-001).
- Deliberately left out: Silhouette (E-008 — PARKED by Matt,
  "still isn't hitting"), clean-plate/rotoscope jump (E-007 —
  needs a clean plate + jump footage I don't have), Scoreboard
  (E-003 — a two-column verdict layout, not a motion effect).
  No audio (demo, not a post). Build: demo/e11/
  (build_showcase.py + concat.txt).

### Talking-head build v1 (Nov 14) — chef-reel recreation, NOT an E-number
- File: talking-head-v1.mp4 (10.0s, 1080x1920, 30fps, 10.3MB,
  frames verified at 0.3s, 2.0s, 3.7s, 5.7s, 6.4s, 8.0s, 9.8s).
  Source reel: Gianluca Ruggieri Facebook reel 2449702585773274
  (Nov 6, 2026) — dark moody talking head, hard cuts every 2-3s,
  kinetic word captions; NO music track in the original (the punch
  is visual). Matt's version adds a music bed + drop per his spec.
- Structure: 0-6.12s talking (dark matt-front / bright outdoor
  selfie alternating on the phrase beats, slow push-in, kinetic
  captions I'M MATT / FAXON / 25 YEARS / BEHIND THE MACHINE /
  INK THAT LASTS / A LIFETIME / COME SEE ME / SQUID INK in gold,
  Sidestream Block Heavy white + black shadow, scale-pop entry);
  6.12-10s drop (skull/rose arm clip with glitch bursts at
  cut-in + mid-drop and glass-text "SQUID INK" drifting, E-010
  recipe, music at full volume).
- Voice: script A verbatim, fatt_matt_v3 local Qwen clone
  (voice notes 40-2/41/42 combined into a 45s reference).
  First take (fatt_matt from recording 39) rejected by Matt as
  "horrible". Gaps tightened with silenceremove (7.92s -> 6.12s,
  words untouched).
- Music: track08 from the music library (Bart track), hottest
  10s (46.3-56.3s), ducked under speech, full volume for the
  drop. Pixabay + FMA both failed (Cloudflare gate / sign-in
  gate) — Matt screen-recorded 10 tracks instead; library at
  ~/workspace/klipr/music-library/ (INDEX.md).
- Build: demo/e12/ (build_talking_head.py, encode_talking_head.sh,
  frames/, voiceover-c-tight.wav, music-bed.wav). Logged here as
  a build, not an E-number.

### E-004 — Adrian Per: 5-shot camera sequence
- Source: @omgadrian (verified), posted Nov 8, 2026, 6.2K likes.
  Caption offers a free 5-day "CRAFT" challenge; title card:
  "HOW TO TELL A BETTER STORY". No lens, height, distance or gear
  named anywhere in the reel.
- The sequence (repeatable loop): start every video wide, get a bit
  closer (medium), then context (POV — show what you're about to
  get into), then details that immerse you, then to change location
  a series of fast close-ups, then land in the new location with a
  wide shot — and repeat.
- Shots in order: (1) WIDE — whole location, subject small in the
  scene; (2) MEDIUM — chest/waist-up, moving/tracking toward camera;
  (3) POV — first-person hands-only, the activity itself; (4) DETAIL
  — tight close-up (hand writing in a notebook); (5) fast close-ups
  as the transition device (footstep clearly seen, others too fast
  to catch); closing WIDE in the new location.
- Unverified: he says "five shots" but names four types by function
  — whether the fifth is the fast close-ups or the closing wide is
  unclear, so no fifth type is invented here. Total duration
  unknown (no timecode readable). The detail shot's on-screen label
  (if any) was not captured.
- Duplication artifact (tattoo-reel version of the same sequence):
  WIDE of the shop → MEDIUM on Matt walking/working → POV of the
  setup (hands, machine, stencil) → DETAIL of the linework/needle →
  fast close-ups to transition → WIDE of the finished piece. Same
  loop, same repeat.

### E-001 — Kalyl: Layered / Shuffle / Flicker
- Layered: block word + script word, script flat and overlapping
  the block's lower half, dark outline; slides in from the left,
  settles, slides out right (alt: drop from top, exit bottom).
  Fonts: Sidestream Block Heavy + Don Graffiti.
- Shuffle: same word, font swaps every 6 frames (0.2s hold).
  Fonts: Block Heavy + Bebas Neue (stand-in).
- Flicker: text on/off every other frame + glow. "STYLE & MOVEMENT"
  with a Don Graffiti "&".

### E-002 — Glitch (tech/static bursts)
- Word sits clean most of the time; brief random bursts hit — RGB
  channel split with fast jitter, ghost copy, torn slice, static
  noise across the frame — then snaps back to clean. Rhythm is a
  preset knob (example: burst 0.5s, gap 3s).

### E-003 — Laurelle: Typewriter / Scoreboard / Word pop
- Typewriter: script title types in letter by letter with a
  trailing underscore cursor; verdict lines pop in after.
- Scoreboard: two-column Worth/Waste headers; each item previews
  centred, then lands in its column.
- Word pop: single lowercase serif words pop centre frame one at a
  time, timed to speech, with gaps.
- Note: this reel was sent for its CONTENT (the Worth/Waste
  scorecard), not its effects. The scorecard itself is applied
  separately at ~/workspace/tattoo-portfolio/laurelle-scorecard-applied.md.
  The three text treatments were logged here as effects too.
