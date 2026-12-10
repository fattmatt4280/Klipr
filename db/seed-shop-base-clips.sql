-- Klipr: TikTok Shop Swap — proven-clip library seed
-- Run in the Supabase SQL editor BEFORE pasting
-- LOVABLE-PROMPT-tiktok-shop-swap.md into Lovable.
-- Creates base_clips and loads the 5 starting clips.
-- REMOVED 2026-11-30 per Matt: the 5 proven-clip rows (Gracie /
-- carp / WAP) were scrapped — they do nothing and don't need to
-- placeholder anything in the app anymore. The INSERT is gone; the
-- table creation + RLS stay (harmless, and the table may still be
-- referenced). Live rows are deleted by
-- supabase/migrations/20261130201555_remove-proven-clips.sql in the
-- frontend repo, or by hand:
--   delete from base_clips where slug in
--     ('carp-catch','gracie-top-reel','gracie-street-pic','gracie-glizzy','wap-stage');
-- The app reads Supabase as anon (token login, not Supabase Auth),
-- so SELECT is open to anon + authenticated — an authenticated-only
-- policy shows an empty library (same lesson as video_templates).

create table if not exists base_clips (
  id uuid primary key default gen_random_uuid(),
  slug text unique not null,
  title text not null,
  source_handle text,
  source_url text,
  views bigint,
  duration_seconds numeric not null,
  width int,
  height int,
  category text,
  product_on_screen text,
  product_note text,
  storage_url text,
  created_at timestamptz not null default now()
);

alter table base_clips enable row level security;

drop policy if exists "base_clips_select_all" on base_clips;
create policy "base_clips_select_all" on base_clips
  for select to anon, authenticated using (true);

select slug, title, views, duration_seconds, category from base_clips order by views desc nulls last;
