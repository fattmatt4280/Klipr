# Lovable prompt — Klipr: video templates library (picker)

Paste this into Lovable as-is. It adds a Templates library the user picks
from — one card per motion template — with a render that fills the template
from the brand's product values. The seed SQL is already built:
`klipr/db/seed-video-templates.sql` (run it first, see "Setup" below).

## Setup (before this prompt, one time)

Run `klipr/db/seed-video-templates.sql` in the Supabase SQL editor
(project qexvqansnxsohgpxhhvh). It creates the `video_templates` table and
inserts the 4 templates (Studio Kinetic, Graphic Universe, Giant Reveal,
UGC Testimonial). Idempotent — re-running it upserts by slug, so template
edits flow through by re-running the seed. If you prefer, attach the SQL
file to this Lovable chat and ask Lovable to apply it via the Supabase
integration instead.

## What already exists (do not rebuild or break)

- Supabase integration is connected (project qexvqansnxsohgpxhhvh); saves go
  to Supabase for instant display, with a background save to the Contabo
  server. Keep that split exactly as it is.
- Manual editor with a timeline that already loads multiple images and videos.
- Asset upload already works through the existing path: send raw base64 only
  (no data-URL prefix — the server's decoder is strict), kind `photo` or
  `video_clip`, category `source_video`, plain `.mp4` filename for video.
- Completed blueprints are frozen. Editing a finished video means making a
  new version of it, never editing the frozen original.
- Auth/token handling stays as it is. Do not invent new server endpoints.
  Do not change the API base URL.

## Feature — Templates library

Add a "Templates" section in the app (a tab or a library screen — match the
existing navigation style).

**1. Template cards.** Read the active rows from the `video_templates`
table (Supabase, read-only from the app) and show one card per template:
name, tagline, runtime in seconds, shot count, aspect ratio, best-for line,
and the source entry's cost ("proven for $5.83"). Cards in this order:
Studio Kinetic, Graphic Universe, Giant Reveal, UGC Testimonial.

**2. Template detail.** Tapping a card opens the template: the shot list
parsed from the template body (each `## SHOT` section becomes one shot
block with its timecode, duration, and camera/motion text), plus the
template's header notes (the lessons from the entry it came from) shown as
plain reading text, not as prompt.

**3. Product form + render.** On the detail view, a product form with these
fields, pre-filled from the user's current brand/product if one exists,
otherwise blank: product name, product type (balm / beverage / food /
generic — this is the switch that changes the interaction lines), dominant
color, packaging, label text, world, hero person, photo subject, character
name, character description, app name, tagline, closing line, spoken line.
A "Render prompts" button substitutes every `{{PLACEHOLDER}}` in the
template body from the form, using the same type rules as the library's
`render_prompt.py`: balm = jar, applying/rubbing; beverage = bottle,
drinking; food = pack, eating; generic = product, showing. If a field is
left blank, fall back to the template's generic default, never leave a
`{{PLACEHOLDER}}` unfilled in the rendered output. Show the rendered
prompts per shot, each with its own Copy button, plus a Copy All.

**4. Use this template.** A "Use this template" button starts a new
editable draft (a new blueprint) with the template's slug stored on it
(`template_slug`), the rendered shot prompts stored on the draft for
reference, and the timeline otherwise empty for the manual build. It never
overwrites an existing draft or a finished video.

**5. Templates are read-only in the app.** No editing templates inside
Klipr. Template edits happen in the video library and are re-seeded via the
SQL file (see Setup). Do not add an edit screen.

## Out of scope for this prompt

No video generation inside the app (no OpenRouter calls, no rendering).
No changes to Auto render, Voicebox, posting, or metrics. No new server
routes. No new text effects, transitions, filters, or audio tools.

## Done when

- The Templates section lists all 4 templates from the table with the
  right name, runtime, shot count, and aspect on each card.
- Tapping a card shows its shots and its lessons.
- Filling the product form and hitting Render prompts produces per-shot
  prompts with zero `{{PLACEHOLDER}}` text left in them.
- Copy works per shot and for all shots.
- "Use this template" opens a new editable draft carrying the template
  slug, and no existing draft or finished video is touched.
- Existing uploads, timeline, Supabase display, and background server save
  all still work exactly as before.
