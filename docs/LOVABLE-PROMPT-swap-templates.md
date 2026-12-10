# Lovable prompt — swap_templates table + seed (Templates split, spec §2)

Paste this into Lovable. It creates the `swap_templates` table the
Templates page already reads (guarded — the page shows an empty Swap
section until this lands) and seeds one template per lane from the
test plan (spec §7).

> **Do NOT hand-edit `supabase/migrations/` for this — paste the prompt
> below into Lovable and let it create the migration.**

---

Create a new table `swap_templates` for saved swap recipes — one row is a
saved recipe for one lane, created when a user keeps a swap and chooses
"Save as template" (never authored by hand). This is a NEW table, NOT a
column on `video_templates`: a general template is a shot-prompt template
(`template_body` with `## SHOT` sections); a swap template is a saved
recipe and does not fit that shape.

## DDL

```sql
create table if not exists swap_templates (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid(),
  lane text not null check (lane in ('ugc', 'product', 'viral', 'clipping')),
  base_clip_slug text references base_clips (slug),
  edit_prompt_template text not null,
  character_slot text,
  product_slot text,
  thumbnail text,
  is_active boolean not null default true,
  created_at timestamptz not null default now()
);

create index if not exists idx_swap_templates_lane on swap_templates (lane, created_at desc);
```

Notes on the columns:

- `lane` — which lane the recipe belongs to. Clipping IS a lane here:
  the spec originally excluded it, but the build brief seeds one template
  per lane including Clipping, so the check constraint includes it.
- `base_clip_slug` — FK to `base_clips(slug)`. NULL for Clipping rows:
  a clipping recipe's input is a long-form source, not a base clip.
- `edit_prompt_template` — the recipe's prompt. For UGC / Product Swap /
  Viral it is the FLUX edit prompt with `{{CHARACTER}}` /
  `{{CHARACTER_DESCRIPTION}}` / `{{PRODUCT}}` placeholders (see the seed
  rows). For Clipping it holds the moment criteria + short format instead
  of a FLUX prompt (see the seed row).
- `character_slot` — saved character id or free-text character name
  (UGC / Viral). NULL for Product Swap.
- `product_slot` — product name / description (UGC / Product Swap only).
  NULL for Viral / Clipping.
- `thumbnail` — optional thumbnail URL. NULL is fine.

## RLS — anon SELECT (like base_clips), per-account writes (like user_templates)

The app reads Supabase as anon (token login, not Supabase Auth), so
SELECT must be open to anon + authenticated — an authenticated-only
policy shows an empty list (same lesson as `video_templates` and
`base_clips`). Writes are per-account: only the owner may insert /
update / delete their own rows.

```sql
alter table swap_templates enable row level security;

drop policy if exists "swap_templates_select_all" on swap_templates;
create policy "swap_templates_select_all" on swap_templates
  for select to anon, authenticated using (true);

drop policy if exists "swap_templates_own_writes" on swap_templates;
create policy "swap_templates_own_writes" on swap_templates
  for all to authenticated
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

grant select, insert, update, delete on swap_templates to authenticated;
grant select on swap_templates to anon;
grant all on swap_templates to service_role;
```

## Seed — one template per lane (test plan, spec §7)

Re-runnable: each row inserts only if that lane has no row yet.

```sql
insert into swap_templates (lane, base_clip_slug, edit_prompt_template, character_slot, product_slot)
select 'ugc', 'gracie-top-reel',
  'Replace the person in this video, whole-body, with {{CHARACTER}}: {{CHARACTER_DESCRIPTION}}. Replace body, clothes, and proportions, not just the face. Keep the product in their hands exactly — the pink phone — unchanged. Keep everything else exactly the same — framing, motion, timing, gestures, lighting, background, and audio. No text on screen.',
  'Fatt Matt', null
where not exists (select 1 from swap_templates where lane = 'ugc');

insert into swap_templates (lane, base_clip_slug, edit_prompt_template, character_slot, product_slot)
select 'product', 'carp-catch',
  'Replace ONLY the product the person is holding with {{PRODUCT}}: Blue Dream Budder, jar packaging, dominant color blue, label reading "Blue Dream Budder". Keep the person, their motion, gestures, timing, framing, lighting, background, and audio exactly the same. Do not change the person''s face, body, or clothes. No text on screen except the product label itself.',
  null, 'Blue Dream Budder'
where not exists (select 1 from swap_templates where lane = 'product');

insert into swap_templates (lane, base_clip_slug, edit_prompt_template, character_slot, product_slot)
select 'viral', 'wap-stage',
  'Replace the person in this video, whole-body, with {{CHARACTER}}: {{CHARACTER_DESCRIPTION}}. Replace body, clothes, and proportions, not just the face. Keep everything else exactly the same — framing, motion, timing, gestures, lighting, background, and audio. No text on screen.',
  'Fatt Matt', null
where not exists (select 1 from swap_templates where lane = 'viral');

insert into swap_templates (lane, base_clip_slug, edit_prompt_template, character_slot, product_slot)
select 'clipping', null,
  'Moment criteria: hook in the first seconds, emotional peaks, punchy lines, topic shifts. Short format: vertical 9:16, 30-60s each, up to 10 shorts per long-form source. Each short lands in the library as a normal clip.',
  null, null
where not exists (select 1 from swap_templates where lane = 'clipping');

select lane, base_clip_slug, character_slot, product_slot from swap_templates order by lane;
```

## Do NOT change anything else

- Do NOT rename the `video_templates` row `ugc-testimonial` or its slug.
  The display name "UGC Testimonial (generated)" is already handled in
  app code (`src/lib/video-templates.ts`); the DB row stays as-is.
- Do NOT add a column to `video_templates` for swap templates.
- Do NOT touch `base_clips`, `src/routes/templates.tsx`,
  `src/components/swap-job.tsx`, or any lane route — the app code for
  this split is already built in git on branch `feature/swap-templates`
  and only needs this table to light up.
- The seed assumes `base_clips` is already seeded (5 clips from
  `db/seed-shop-base-clips.sql`). If that seed was never run, the FK
  inserts above will fail — run the base-clips seed first, then this one.

## Verify after pasting

1. The verification `select` at the end returns 4 rows (one per lane).
2. In the app, the Templates page Swap / Viral / Clipping sections each
   show their saved template instead of the "No saved … templates yet"
   hint. Before this lands those sections show the hint and nothing
   errors — that is the intended pre-publish state.
