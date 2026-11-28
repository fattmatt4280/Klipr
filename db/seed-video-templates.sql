-- Klipr video-templates seed — run in the Supabase SQL editor
-- (project qexvqansnxsohgpxhhvh). Idempotent: re-running upserts by slug.
--
-- Source of truth is the video library: video-library/templates/manifest.json
-- + the template files it points at. Edit a template there, re-run
-- build-video-templates-seed.py, re-run this SQL.
--
-- video_templates is shared library content, not per-user data: every
-- authenticated user can READ it; only the SQL editor / service role writes
-- it (no INSERT/UPDATE policy for app users — templates are edited in the
-- library and re-seeded, never edited inside the app).

CREATE TABLE IF NOT EXISTS video_templates (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  slug text UNIQUE NOT NULL,
  name text NOT NULL,
  tagline text,
  best_for text,
  runtime_seconds integer NOT NULL,
  shot_count integer NOT NULL,
  aspect_ratio text NOT NULL,
  template_body text NOT NULL,
  placeholders text[] NOT NULL DEFAULT '{}',
  source_entry text,
  source_entry_cost_usd numeric(6, 2),
  render_command text,
  is_active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE video_templates ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "video_templates read" ON video_templates;
CREATE POLICY "video_templates read" ON video_templates
  FOR SELECT TO authenticated USING (is_active = true);

INSERT INTO video_templates
  (slug, name, tagline, best_for, runtime_seconds, shot_count,
   aspect_ratio, template_body, placeholders, source_entry,
   source_entry_cost_usd, render_command)
VALUES ('studio-kinetic', 'Studio Kinetic', 'Y2K studio commercial — crash zooms, whip pans, hero finale', 'A straight product commercial where the product is the star', 25, 5, '16:9', $template$# MASTER PROMPT TEMPLATE — 25s Seedance 2.5 product commercial (5 shots)
# One template, any product. Render with: python3 render_prompt.py --product <slug>
# Values come from products/<slug>.json. product_type picks the interaction
# row in render_prompt.py — change the type and every shot readjusts
# (balm: rubbing on skin, holding the jar; beverage: drinking, holding the
# bottle). Full explanation in README.md.

## SHOT 1 (00:00-00:04, 4s) — TEST FIRST
High-energy 8k photorealistic commercial on an infinite {{DOMINANT_COLOR}} studio background with cinematic high-contrast lighting. Five diverse fashion models (3 women, 2 men) in Y2K streetwear — denim and white baggy clothing — strike a wide group pose holding the exact {{PACKAGING}} {{PRODUCT_NAME}} {{CONTAINER}} from the reference images, its {{LABEL}} clearly legible. Giant floating 3D kinetic typography fills the space. The camera crash-zooms rapidly to the central model's face, then instantly whip-pans right to a low-angle tracking shot of a model framed inside a 3D text ring, {{S1_ACTION}}. Hyper-kinetic pacing, seamless motion. The product {{CONTAINER}} must match the reference images exactly — {{PACKAGING}} {{CONTAINER}}, {{LABEL}}.

NEGATIVE: {{NEGATIVE_EXTRA}}, deformed hands, extra fingers, blurry text, garbled letters, wrong logo, wrong packaging, distorted faces

## SHOT 2 (00:04-00:09, 5s)
High-energy 8k photorealistic commercial, infinite {{DOMINANT_COLOR}} studio background, cinematic high-contrast lighting. Whip pan to four diverse fashion models in Y2K streetwear cheering on a white curved sofa, each holding the exact {{PACKAGING}} {{PRODUCT_NAME}} {{CONTAINER}} from the reference images. Quick zoom-out transitions to a clockwise rotating high-angle god's-eye view over a model standing on a floor graphic, {{S2_ACTION}}. Giant floating 3D kinetic typography. Hyper-kinetic pacing, seamless transitions. The {{CONTAINER}} must match the reference images exactly.

## SHOT 3 (00:09-00:14, 5s)
High-energy 8k photorealistic commercial, infinite {{DOMINANT_COLOR}} studio background, cinematic high-contrast lighting. Sharp pan to a model inside a cylindrical 3D text ring, holding the exact {{PACKAGING}} {{PRODUCT_NAME}} {{CONTAINER}} from the reference images. Fast push-in to an extreme facial close-up, then elastic pull-out back to the white curved sofa, followed by rapid intercalated crash zooms of diverse models in Y2K streetwear {{S3_ACTION}}. Giant floating 3D kinetic typography. The {{CONTAINER}} must match the reference images exactly.

## SHOT 4 (00:14-00:20, 6s)
High-energy 8k photorealistic commercial, infinite {{DOMINANT_COLOR}} studio background, cinematic high-contrast lighting. Fast orbit shot around two diverse fashion models in Y2K streetwear playfully tossing the exact {{PACKAGING}} {{PRODUCT_NAME}} {{CONTAINER}} from the reference images back and forth. The camera slows for a mid-air matrix-style catch of the {{CONTAINER}}, then instantly snaps back to hyper-kinetic real-time speed. Giant floating 3D kinetic typography. The {{CONTAINER}} must match the reference images exactly — {{PACKAGING}} {{CONTAINER}}, {{LABEL}}.

## SHOT 5 (00:20-00:25, 5s)
High-energy 8k photorealistic commercial, infinite {{DOMINANT_COLOR}} studio background, cinematic high-contrast lighting. Aggressive camera pull-out to a full-body wide shot. Five diverse fashion models in Y2K streetwear strike a synchronized, energetic pose holding the exact {{PACKAGING}} {{PRODUCT_NAME}} {{CONTAINER}} from the reference images. Final clean cut to a static, minimalist hero shot of the exact {{CONTAINER}} under crisp studio spotlighting against the {{DOMINANT_COLOR}} background, label fully legible: {{LABEL}}.
$template$, ARRAY['CONTAINER', 'DOMINANT_COLOR', 'LABEL', 'NEGATIVE_EXTRA', 'PACKAGING', 'PRODUCT_NAME', 'S1_ACTION', 'S2_ACTION', 'S3_ACTION'], '001-blue-dream-budder-commercial', 5.83, 'python3 render_prompt.py --product <slug>')
ON CONFLICT (slug) DO UPDATE SET
  name = EXCLUDED.name,
  tagline = EXCLUDED.tagline,
  best_for = EXCLUDED.best_for,
  runtime_seconds = EXCLUDED.runtime_seconds,
  shot_count = EXCLUDED.shot_count,
  aspect_ratio = EXCLUDED.aspect_ratio,
  template_body = EXCLUDED.template_body,
  placeholders = EXCLUDED.placeholders,
  source_entry = EXCLUDED.source_entry,
  source_entry_cost_usd = EXCLUDED.source_entry_cost_usd,
  render_command = EXCLUDED.render_command,
  updated_at = now();

INSERT INTO video_templates
  (slug, name, tagline, best_for, runtime_seconds, shot_count,
   aspect_ratio, template_body, placeholders, source_entry,
   source_entry_cost_usd, render_command)
VALUES ('graphic-universe', 'Graphic Universe', 'Your product''s world becomes a universe — fisheye scale, match cuts, illustrated finale', 'A product with a strong visual world (a shop, a gym, a kitchen)', 25, 5, '16:9', $template$# TEMPLATE — Graphic Universe (25s, 5 shots, 16:9, Seedance 2.5)
# Render with: python3 render_prompt.py --product <slug> --template templates/graphic-universe.md
# Source: entry 003 "Tattoo Universe" (2026-11-16, $5.83) — adapted from an
# OpenArt NYC drink prompt. The MOTION and CAMERA are the template; the
# product, the world, and the graphic language come from the product file.
#
# What it is: the product's world becomes a universe. Fisheye scale, a
# monumental product, macro texture, real-vs-illustrated match cuts, then
# the graphic worlds merge into a flat illustrated finale.
# Best for: a product with a strong visual world (a shop, a gym, a kitchen)
# and a label worth reading on camera.
#
# Placeholders (filled by render_prompt.py from products/<slug>.json):
#   DOMINANT_COLOR, PACKAGING, PRODUCT_NAME, CONTAINER, LABEL — product file
#   WORLD — the product's world, e.g. "the tattoo shop" (default: generic)
#   MATCH_CUT — set by product_type in render_prompt.py (balm/beverage/food)
#   INTERACT — how the product is used, set by product_type
#
# Refs to attach per shot: the product refs (2 clean product shots).
# Shot 1 first, check the frames, then the rest, then stitch.
#
# Lessons baked in (from entry 003):
# - The flat-illustration finale is aspirational: the model kept the jar
#   photorealistic 3D instead of going flat. The frame still works — don't
#   re-roll on this alone.
# - Small label stickers render garbled. Keep the label big and legible.
# - The jar rendered taller than the real 2 oz jar; branding stayed exact.

## SHOT 1 (00:00-00:05, 5s) — HOOK + PRODUCT AS SOURCE — TEST FIRST
Bold fisheye worm's-eye view inside an exaggerated {{WORLD}}, ultra-wide lens, walls curving inward, the {{PACKAGING}} {{PRODUCT_NAME}} {{CONTAINER}} monumental in the frame. Handheld vlog energy with premium commercial stability. A person moves through {{WORLD}} naturally, small against the space and the {{CONTAINER}}. Premium TVC lighting, strong contrast, glossy reflections, cinematic {{DOMINANT_COLOR}} color grading, subtle {{DOMINANT_COLOR}} graphic fragments around the {{CONTAINER}}. The camera pushes in fast to a macro close-up of the {{CONTAINER}} — glossy texture, the lid twisting, {{LABEL}} on the {{PACKAGING}} {{CONTAINER}}, shallow depth of field. Extreme macro slow motion as {{MATCH_CUT}}, then a sudden cut to energetic movement. The {{CONTAINER}} must match the reference images exactly.

NEGATIVE: {{NEGATIVE_EXTRA}}, condensation, deformed hands, extra fingers, blurry text, garbled letters, wrong logo, wrong packaging, distorted faces

## SHOT 2 (00:05-00:10, 5s) — ABSTRACT MONTAGE + COLLISIONS
Fisheye handheld POV, fast cuts through life in {{WORLD}}: the product in use, a person showing the result, the environment in the background. Left side of frame: the real thing; right side: the same thing as a flat 2D illustration, graphic match cuts between the real and the illustrated version. A drop becomes a graphic splash, a sheet becomes a sticker, a wall becomes comic artwork, a stencil becomes a living illustration. Fast rhythmic editing, each moment like a visual meme or collectible frame. The {{PACKAGING}} {{PRODUCT_NAME}} {{CONTAINER}} appears in the rhythm, held and shown. The {{CONTAINER}} must match the reference images exactly.

NEGATIVE: {{NEGATIVE_EXTRA}}, condensation, deformed hands, extra fingers, blurry text, garbled letters, wrong logo, wrong packaging, distorted faces

## SHOT 3 (00:10-00:15, 5s) — GRAPHIC LIFE + HIGH-ENERGY MONTAGE
Orbit camera around the scene, sudden reframing and fast reveals. 2D designs emerge from surfaces and skin as doodle animation and sticker graphics integrated into reality. Rapid editorial cuts, whip transitions, speed ramps: a person leaning in, a turn to show the result, the {{PACKAGING}} {{PRODUCT_NAME}} {{CONTAINER}} tossed hand to hand. Styles rotate through comic graphics, Y2K icons, neon doodles, hand-drawn art, playful stickers, animated typography. Each shot a different creative universe. The {{CONTAINER}} must match the reference images exactly.

NEGATIVE: {{NEGATIVE_EXTRA}}, condensation, deformed hands, extra fingers, blurry text, garbled letters, wrong logo, wrong packaging, distorted faces

## SHOT 4 (00:15-00:19, 4s) — SCALE + GAME UNIVERSE
Ultra-wide overhead shots and fisheye perspectives, large cinematic camera movement — {{WORLD}} becomes a giant canvas, humans tiny within it, walls covered in giant posters, oversized stickers, painted surfaces, {{DOMINANT_COLOR}} brand symbols. Dynamic wide-angle movement, exaggerated perspective, fast gaming-trailer rhythm: pixel-inspired objects, collectible icons, arcade UI graphics reading {{GAME_UI}}, toy-like objects inside the real space. The {{PACKAGING}} {{PRODUCT_NAME}} {{CONTAINER}} anchors the scene. The {{CONTAINER}} must match the reference images exactly.

NEGATIVE: {{NEGATIVE_EXTRA}}, condensation, deformed hands, extra fingers, blurry text, garbled letters, wrong logo, wrong packaging, distorted faces

## SHOT 5 (00:19-00:25, 6s) — MERGE + RETURN TO PRODUCT + FINALE
Overhead reveal and fast montage as the doodle world, comic world, Y2K world, game world, and poster world merge across {{WORLD}}, graphic energy moving toward the hero result. Slow cinematic push-in, 50mm anamorphic feeling, dramatic pause — the {{PACKAGING}} {{PRODUCT_NAME}} {{CONTAINER}} is the emotional center, all graphic elements returning to it, the real {{CONTAINER}} transforming into a completely flat illustrated artwork. Final epic 24mm anamorphic wide shot, slow pull-back, long hold: giant flat 2D {{CONTAINER}} artwork beside the hero result and a graphic skyline, like a massive hand-drawn poster. Never a realistic 3D product in the final frame. Subtle animated {{DOMINANT_COLOR}} graphics continue moving. The {{CONTAINER}} must match the reference images exactly — {{PACKAGING}} {{CONTAINER}}, {{LABEL}}.

NEGATIVE: {{NEGATIVE_EXTRA}}, condensation, deformed hands, extra fingers, blurry text, garbled letters, wrong logo, wrong packaging, distorted faces, realistic 3D product in the final frame
$template$, ARRAY['CONTAINER', 'DOMINANT_COLOR', 'GAME_UI', 'LABEL', 'MATCH_CUT', 'NEGATIVE_EXTRA', 'PACKAGING', 'PRODUCT_NAME', 'WORLD'], '003-blue-dream-budder-tattoo-universe', 5.83, 'python3 render_prompt.py --product <slug> --template templates/graphic-universe.md')
ON CONFLICT (slug) DO UPDATE SET
  name = EXCLUDED.name,
  tagline = EXCLUDED.tagline,
  best_for = EXCLUDED.best_for,
  runtime_seconds = EXCLUDED.runtime_seconds,
  shot_count = EXCLUDED.shot_count,
  aspect_ratio = EXCLUDED.aspect_ratio,
  template_body = EXCLUDED.template_body,
  placeholders = EXCLUDED.placeholders,
  source_entry = EXCLUDED.source_entry,
  source_entry_cost_usd = EXCLUDED.source_entry_cost_usd,
  render_command = EXCLUDED.render_command,
  updated_at = now();

INSERT INTO video_templates
  (slug, name, tagline, best_for, runtime_seconds, shot_count,
   aspect_ratio, template_body, placeholders, source_entry,
   source_entry_cost_usd, render_command)
VALUES ('giant-reveal', 'Giant Reveal', 'A giant character erupts into the real world', 'A product with a mascot/character, or any spot where a giant reveal makes the joke', 15, 3, '16:9', $template$# TEMPLATE — Giant Reveal (15s, 3 shots, 16:9, Seedance 2.5)
# Render with: python3 render_prompt.py --product <slug> --template templates/giant-reveal.md
# Source: entry 004 "Budder Buddy x Blue Dream Budder — Your Tattoo's New
# Best Friend" (2026-11-16, $5.83) — adapted from an OpenArt Burger King
# edit. The MOTION and CAMERA are the template; the character, the product,
# and the world come from the product file.
#
# What it is: a documentary hook, then a giant character erupts into the
# real world, then an energy moment and a hero composition. The joke is the
# scale — a cartoon character at building size in a photorealistic street.
# Best for: a product with a mascot/character, or any product where a giant
# reveal makes the spot.
#
# Placeholders (filled by render_prompt.py from products/<slug>.json):
#   WORLD — the setting, e.g. "outside the tattoo studio" (default: generic)
#   HERO_PERSON — who the camera follows, e.g. "a confident female tattoo
#     artist in a black fitted studio shirt, a fresh tattoo on her forearm"
#   PHOTO_SUBJECT — what the phone shows in shot 1, e.g. "her own tattooed
#     forearm, the fresh tattoo centered in the frame"
#   CHARACTER — the character's name, e.g. "the Budder Buddy mascot"
#   CHARACTER_DESCRIPTION — the identity lock (colors, features, clothing)
#   PACKAGING, PRODUCT_NAME, CONTAINER, LABEL, DOMINANT_COLOR — product file
#   APP_NAME — the app on the phone in shot 3 (default: product name)
#   CLOSING_LINE — the spoken line at the end (default: the UGC spoken line)
#   TAGLINE — end-card tagline, e.g. "GOOD TATTOOS DESERVE A GOOD BUDDY."
#
# Refs to attach:
#   Shot 1: NONE. Text only. (See lesson below — a UI ref bakes the wrong
#     image into the phone screen.)
#   Shot 2: the character ref + 2 product refs.
#   Shot 3: the character ref + 1 product ref + 1 app UI ref (welcome screen).
#
# Lessons baked in (from entry 004):
# - PHONE SCREEN: the phone must show a LIVE view of {{PHOTO_SUBJECT}}.
#   Never attach a screenshot of the app's camera/ghost function as a ref —
#   the ghost overlay in the screenshot bakes someone else's photo into the
#   phone screen. The app's own UI is barely visible on a camera screen
#   anyway; the live view is what reads.
# - GLOVE/COLOR LOCK: state a character's colors in the prompt AND the
#   negative ("blue glove" in the negative when the gloves are black). The
#   model will otherwise paint the character's color onto everything it
#   touches — shot 1's fist came out blue until this was fixed.
# - CHARACTER DRIFT: the character's face drifts slightly between separately
#   generated shots even with the ref attached (horn size, eye shape). It
#   stays recognizably the same character — accept it, don't chase perfect.
# - SPOKEN LINE: the closing line is a coin flip for clean delivery. Budget
#   for a re-roll or a mute + voiceover if it matters.
# - Failed generations cost $0. If a job fails on a filter, resubmit as-is.

## SHOT 1 (00:00-00:05, 5s) — HOOK + INTERRUPTION — TEST FIRST
Handheld documentary-style commercial, 35mm lens, natural afternoon sunlight outside {{WORLD}}, parking lot and concrete pavement in the background. {{HERO_PERSON}} sits outside, casually documenting with her iPhone. Macro close-up of the phone in her hands: the phone screen shows a LIVE camera view of {{PHOTO_SUBJECT}} — no ghost overlay, no other hand on the screen, just what she is photographing. She taps to photograph it, a crisp camera shutter sound. Immediately the ground rumbles, low impact sound, subtle camera shake. Extreme close-up of concrete cracking rapidly beneath her feet. Whip pan right toward the disturbance, exposure shift, autofocus hunting. A massive hand in a BLACK glove punches up through the concrete, the glove is black leather, not blue, asphalt fragments and dust exploding toward camera. {{HERO_PERSON}} looks up from her phone.

NEGATIVE: garbled text, deformed hands, extra fingers, ghost overlay, another person's hand, blue glove, blue hand, {{NEGATIVE_EXTRA}}, plastic CGI environment

## SHOT 2 (00:05-00:10, 5s) — CHARACTER REVEAL + PRODUCT CONNECTION
Wide 24mm low-angle shot close to ground level outside {{WORLD}}. {{CHARACTER}} from the reference image erupts dramatically through the broken pavement — {{CHARACTER_DESCRIPTION}}. One hand grips the broken concrete as he pulls his enormous body out of the ground, emerging into sunlight, debris falling around him. Camera tilts up to reveal his full enormous stature, rapid handheld backward movement for scale. Whip pan left to {{HERO_PERSON}}, rack focus from the character to her calm face — she looks at him, then casually back at her iPhone. He notices {{PHOTO_SUBJECT}}, then the {{PACKAGING}} {{PRODUCT_NAME}} {{CONTAINER}} sitting nearby. His expression becomes an enormous excited grin. Macro close-up as his black-gloved hand picks up the exact {{CONTAINER}} from the reference images — {{PACKAGING}} {{CONTAINER}}, {{LABEL}}. Subtle {{DOMINANT_COLOR}} particles appear around the product, sunlight reflecting off the packaging. Character and {{CONTAINER}} must match the reference images exactly.

NEGATIVE: garbled text, deformed hands, extra fingers, wrong character design, wrong {{CONTAINER}}, wrong label, blue or purple gloves, {{NEGATIVE_EXTRA}}, plastic CGI environment

## SHOT 3 (00:10-00:15, 5s) — ENERGY MOMENT + HERO ENDING
Controlled circular handheld movement around {{HERO_PERSON}} and {{CHARACTER}} outside {{WORLD}}. {{CHARACTER}} raises the {{PRODUCT_NAME}} {{CONTAINER}} and a brilliant {{DOMINANT_COLOR}} energy pulse forms around him — luminous {{DOMINANT_COLOR}} particles multiply, flowing ribbons of {{DOMINANT_COLOR}} light orbit the character, the person, and the product, the energy expanding outward in a spectacular circular wave, debris lifting momentarily from the ground, realistic atmospheric particles, lens breathing and micro focus shifts. The energy peaks with a powerful bass impact and camera micro-jolt, then dissipates. Peaceful hero composition: foreground the {{PRODUCT_NAME}} {{CONTAINER}} tack sharp, middle ground {{HERO_PERSON}} holding her iPhone with the {{APP_NAME}} app visible, background {{CHARACTER}} smiling proudly holding the {{CONTAINER}}. Beautiful natural sunlight, soft {{DOMINANT_COLOR}} atmospheric glow, shallow depth of field, slow cinematic push-in toward the product. {{HERO_PERSON}} looks toward camera and says: "{{CLOSING_LINE}}" Sound drops to near silence. Character and {{CONTAINER}} must match the reference images exactly.

TAGLINE: {{TAGLINE}}

NEGATIVE: garbled text, illegible app interface, deformed hands, extra fingers, wrong character design, wrong {{CONTAINER}}, wrong label, blue or purple gloves, {{NEGATIVE_EXTRA}}, plastic CGI environment
$template$, ARRAY['APP_NAME', 'CHARACTER', 'CHARACTER_DESCRIPTION', 'CLOSING_LINE', 'CONTAINER', 'DOMINANT_COLOR', 'HERO_PERSON', 'LABEL', 'NEGATIVE_EXTRA', 'PACKAGING', 'PHOTO_SUBJECT', 'PRODUCT_NAME', 'TAGLINE', 'WORLD'], '004-budder-buddy-best-friend', 5.83, 'python3 render_prompt.py --product <slug> --template templates/giant-reveal.md')
ON CONFLICT (slug) DO UPDATE SET
  name = EXCLUDED.name,
  tagline = EXCLUDED.tagline,
  best_for = EXCLUDED.best_for,
  runtime_seconds = EXCLUDED.runtime_seconds,
  shot_count = EXCLUDED.shot_count,
  aspect_ratio = EXCLUDED.aspect_ratio,
  template_body = EXCLUDED.template_body,
  placeholders = EXCLUDED.placeholders,
  source_entry = EXCLUDED.source_entry,
  source_entry_cost_usd = EXCLUDED.source_entry_cost_usd,
  render_command = EXCLUDED.render_command,
  updated_at = now();

INSERT INTO video_templates
  (slug, name, tagline, best_for, runtime_seconds, shot_count,
   aspect_ratio, template_body, placeholders, source_entry,
   source_entry_cost_usd, render_command)
VALUES ('ugc-testimonial', 'UGC Testimonial', 'iPhone testimonial — product, apply, proof', 'Authentic-feeling social proof', 8, 1, '9:16', $template$# UGC TEMPLATE — authentic iPhone testimonial (vertical 9:16)
# Render with: python3 render_prompt.py --product <slug> --template ugc/template.md
# Same product file as the commercial template; product_type picks the
# interaction row in render_prompt.py (balm: apply + show the tattoo;
# beverage: open + sip). The spoken line comes from the product file's
# ugc_spoken_line — change the line there, not here.
#
# Why this template exists: the raw UGC prompt was dry — the person only
# showed her tattoo and never touched the product. This version opens on
# the product, applies it, then shows the tattoo, and ends holding the
# container up to camera. Product first, proof second.

Authentic UGC video, shot on iPhone, handheld with slight natural drift, soft window light, plants blurred in the background. A woman in a black sleeveless top, talking to camera with warm confident energy, promoting {{PRODUCT_NAME}}. She {{UGC_OPEN}}, then {{UGC_APPLY}}. She says, warm and confident: "{{SPOKEN_LINE}}" Then {{UGC_SHOW}}, and holds the {{CONTAINER}} up to camera at the end. Real skin texture, natural grain, candid influencer feel, no polish. Vertical 9:16.
$template$, ARRAY['CONTAINER', 'PRODUCT_NAME', 'SPOKEN_LINE', 'UGC_APPLY', 'UGC_OPEN', 'UGC_SHOW'], '002-blue-dream-budder-ugc', 1.86, 'python3 render_prompt.py --product <slug> --template ugc/template.md')
ON CONFLICT (slug) DO UPDATE SET
  name = EXCLUDED.name,
  tagline = EXCLUDED.tagline,
  best_for = EXCLUDED.best_for,
  runtime_seconds = EXCLUDED.runtime_seconds,
  shot_count = EXCLUDED.shot_count,
  aspect_ratio = EXCLUDED.aspect_ratio,
  template_body = EXCLUDED.template_body,
  placeholders = EXCLUDED.placeholders,
  source_entry = EXCLUDED.source_entry,
  source_entry_cost_usd = EXCLUDED.source_entry_cost_usd,
  render_command = EXCLUDED.render_command,
  updated_at = now();

INSERT INTO video_templates
  (slug, name, tagline, best_for, runtime_seconds, shot_count,
   aspect_ratio, template_body, placeholders, source_entry,
   source_entry_cost_usd, render_command)
VALUES ('chaotic-cooking', 'Chaotic Cooking', 'Japanese fantasy castle, girl chef, mahjong to udon — live-action, no music', 'A whimsical, high-action cooking spot — fantasy / food content, or a Seedance 2.0 character-lock test', 15, 3, '16:9', $template$# TEMPLATE — Chaotic Cooking (15s, 3 scenes, 16:9, Seedance 2.0)
# Render with: python3 render_prompt.py --product <slug> --template templates/chaotic-cooking.md
# Source: user-supplied prompt (2026-11-26), Matt's own prompt, not adapted
# from an OpenArt edit. Not yet rendered — no cost yet.
#
# What it is: a swappable cooking template. The story, the castle, and
# the camera moves are fixed; the DISH and the CHARACTER swap via the
# product file, like the other templates.
#
# Placeholders (filled by render_prompt.py; defaults below reproduce
# Matt's original prompt verbatim):
#   DISH — the finished dish, e.g. "udon noodles" (default)
#   DISH_DOUGH — the raw dough, e.g. "udon dough" (default)
#   CHARACTER_LOCK — the full character lock (default: the girl chef
#     below). A product file overrides it with a top-level
#     "character_lock" string; same for "dish" and "dish_dough".
#   The castle / fantasy characters / mahjong opening stay fixed — they
#   are the template's world, not the swap.
# Best for: a whimsical, high-action cooking spot — fantasy / food content,
# or a test of Seedance 2.0's live-action character lock and motion.
# To swap the dish: copy a product file, set product_type "food" and
# "dish": "spicy ramen" (and "dish_dough": "ramen dough"), render as usual.
#
# NOTE: Scene 3 was TRUNCATED in the source Matt pasted — it ends mid-
# sentence ("The girl throws the finished udon noodles across the kitchen.
# The camera"). Do NOT invent the ending. Send the rest of Scene 3 and
# this file gets finished; until then, render Scenes 1-2 only, or treat
# Scene 3 as unfinished.
#
# Refs to attach:
#   Shot/Scene 1: character ref (the girl, outfit locked below).
#   Shot/Scene 2: character ref.
#   Shot/Scene 3: character ref.
#   No product refs — there is no product in this prompt.

Create a 15-second ultra-realistic cinematic high-action cooking video in 16:9 horizontal format, designed for Seedance 2.0. The video should feel like a professionally filmed live-action Japanese fantasy movie. The world is whimsical and surreal, but every character, object, texture, and movement must look physically real. Use realistic skin texture, natural hair movement, detailed fabric, practical steam, flying flour, boiling broth, wet noodle texture, fire, ceramic bowls, wood, and stone. The overall color palette is warm and cinematic with a subtle pink tint, soft golden lantern light, deep red wood, warm shadows, and occasional cool light entering through castle windows. No background music. Use only natural environmental sound, cooking sounds, footsteps, character noises, and very short dialogue.

## MAIN CHARACTER LOCK
{{CHARACTER_LOCK}}

## SCENE 1 — MAHJONG CASTLE OPENING
Begin inside a huge ancient Japanese-inspired castle chamber with dark carved wood, hanging lanterns, drifting steam, red pillars, candlelight, and subtle pink highlights. A large mahjong table sits in the center of the room. The girl sits at the table with several strange but photorealistic fantasy characters:
— a giant round baby-like castle spirit wearing a silk bib
— a tall humanoid frog wearing a formal Japanese robe
— a small talking fox wearing a pink scarf
— several masked castle attendants
— elderly chefs watching from the background
Start with an extreme close-up of the girl's fingers slowly sliding across the mahjong tiles. The sound of the tiles clicking is sharp and clear. She suddenly picks up one tile, looks directly at the camera, smirks, and softly says: "Dinner." She throws the mahjong tile directly toward the lens. Track the spinning tile in extreme close-up. As it almost hits the camera, perform a fast whip-pan followed by a complete 360-degree rotation around the mahjong table. The characters react during the spin. The frog gasps and says: "Oh no." The fox squeaks: "Again?" Use the spinning mahjong tile as a seamless visual transition into the next room.

## SCENE 2 — RAW NOODLE PERFORMANCE
The camera bursts through wooden sliding doors into a huge castle kitchen filled with steam, chefs, giant cooking pots, hanging copper pans, baskets of vegetables, pink flower petals, flour, fire, and moving background characters. Begin with the girl visible far in the background, already stretching a long piece of raw {{DISH_DOUGH}} between both hands. The camera rushes toward her at high speed, moving low between kitchen tables, chefs, bowls, and boiling pots. She throws the raw noodle dough high into the air. The camera follows the noodles upward and performs a fast 360-degree orbit around the girl and the flying dough. She catches the noodles behind her back, spins, stretches them, folds them, slaps them hard against the flour-covered table, and throws them again. The noodle-making performance should feel like an exaggerated martial arts routine combined with professional hand-pulled noodle making. She moves quickly and confidently. She jumps over a low kitchen bench while holding the noodles, lands smoothly, pulls the dough into long strands, and spins again. A cloud of flour explodes around her. Briefly slow the motion as the flour fills the air, showing realistic particles, hair movement, detailed skin, and fabric texture. The camera continues circling from behind her toward the front. As the camera reaches her face, she looks directly into the lens and gives a playful wink while continuing to stretch the noodles. The talking fox runs across the counter carrying a large piece of ginger and yells: "Too fast!" The giant baby spirit claps loudly, causing nearby bowls and spoons to shake. The humanoid frog attempts to copy her noodle movement, gets tangled in the dough, and makes a short embarrassed croaking sound. Keep all fantasy characters original, live-action, and photorealistic. They may feel inspired by whimsical Japanese spirit-world cinema, but they must not directly recreate any copyrighted character.

## SCENE 3 — CHAOTIC COOKING MONTAGE
[TRUNCATED IN SOURCE — Matt's paste ended here. Send the rest of Scene 3 to finish this template.]
The girl throws the finished {{DISH}} across the kitchen. The camera

NEGATIVE: garbled text, deformed hands, extra fingers, wrong character design, wrong outfit, cartoon / CGI look, plastic skin, background music, copyrighted character
$template$, ARRAY['CHARACTER_LOCK', 'DISH', 'DISH_DOUGH'], 'user-supplied prompt 2026-11-26', 0, 'python3 render_prompt.py --product <slug> --template templates/chaotic-cooking.md')
ON CONFLICT (slug) DO UPDATE SET
  name = EXCLUDED.name,
  tagline = EXCLUDED.tagline,
  best_for = EXCLUDED.best_for,
  runtime_seconds = EXCLUDED.runtime_seconds,
  shot_count = EXCLUDED.shot_count,
  aspect_ratio = EXCLUDED.aspect_ratio,
  template_body = EXCLUDED.template_body,
  placeholders = EXCLUDED.placeholders,
  source_entry = EXCLUDED.source_entry,
  source_entry_cost_usd = EXCLUDED.source_entry_cost_usd,
  render_command = EXCLUDED.render_command,
  updated_at = now();
