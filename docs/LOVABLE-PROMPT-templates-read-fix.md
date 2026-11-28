# Lovable prompt — Klipr: fix the Templates gallery read (shows empty)

Paste this into Lovable as-is. The Templates tab exists but renders
empty even though the data is in Supabase.

## Known good state (verified, do not re-diagnose from scratch)

- Supabase project qexvqansnxsohgpxhhvh, table `video_templates`, has
  exactly 4 rows, all `is_active = true` — verified in the Supabase SQL
  editor with `SELECT slug, name FROM video_templates;`:
  studio-kinetic / Studio Kinetic, graphic-universe / Graphic Universe,
  giant-reveal / Giant Reveal, ugc-testimonial / UGC Testimonial.
- The user is logged in to the app (the account menu shows "Sign out").
- The read policy on the table allows SELECT for `anon` and
  `authenticated` where `is_active = true`, so RLS is NOT the blocker.
  Do not change the table, the policy, or the seed data.

## Diagnose first

Find the code that loads the Templates tab and check, in order:

1. It queries the `video_templates` table through the same Supabase
   client the rest of the app uses — confirm the client points at
   project qexvqansnxsohgpxhhvh, not another project.
2. The query has no filter that excludes the rows (no wrong table name,
   no wrong column name, no extra condition beyond `is_active = true`
   if any).
3. The fetch actually runs when the Templates tab opens, and its result
   and any error are surfaced — log the error to the console and show a
   visible error message in the tab instead of rendering blank.

## Fix

Make the Templates tab render one card per row from `video_templates`:
name, tagline, runtime in seconds, shot count, aspect ratio, best-for
line, and the source entry's cost ("proven for $5.83"). Cards in this
order: Studio Kinetic, Graphic Universe, Giant Reveal, UGC Testimonial.

## Out of scope

No changes to the `video_templates` table, its RLS policy, or its rows.
No changes to uploads, timeline, Supabase display, background server
save, Auto render, Voicebox, posting, or metrics. Do not rebuild the
Templates detail view, product form, render, or "Use this template"
flow — only fix the list read that feeds it.

## Done when

- Opening the Templates tab while logged in shows all 4 template cards
  with the right name, runtime, shot count, and aspect on each card.
- If the fetch fails, the tab shows an error message instead of blank.
- Existing uploads, timeline, Supabase display, and background server
  save all still work exactly as before.
