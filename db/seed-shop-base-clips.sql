-- Klipr: TikTok Shop Swap — proven-clip library seed
-- Run in the Supabase SQL editor BEFORE pasting
-- LOVABLE-PROMPT-tiktok-shop-swap.md into Lovable.
-- Creates base_clips and loads the 5 starting clips.
-- The app reads Supabase as anon (token login, not Supabase Auth),
-- so SELECT is open to anon + authenticated — an authenticated-only
-- policy shows an empty library (same lesson as video_templates).
-- storage_url starts NULL for all 5: the clip files live on the VM
-- (klipr/character-swap/test/) and get uploaded once through the app,
-- which sets storage_url. Views are NULL where unrecorded — fill in
-- when verified, never invent.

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

insert into base_clips
  (slug, title, source_handle, source_url, views, duration_seconds, width, height, category, product_on_screen, product_note)
values
  ('carp-catch',
   'Maria Rossaless carp catch-and-cook',
   'Maria Rossaless',
   'https://www.facebook.com/reel/998141029858825/',
   2100000, 20.4, 720, 1280,
   'catch-and-cook',
   'the fish she holds',
   'Swap keeps the catch in her hands. Seam-fixed + phone-graded swap already proven on this clip.'),
  ('gracie-top-reel',
   'Gracie Bestie street interaction (top reel)',
   'gracie.bestie_',
   'https://www.instagram.com/gracie.bestie_/reel/DfvxziquAM6/',
   6700000, 16.9, 720, 1566,
   'street-interaction',
   'the pink phone',
   'Highest-view base clip. Man-only swap proven; dual swap partial (chunk B on disk, chunk A needs a fresh re-submit).'),
  ('gracie-street-pic',
   'Gracie Bestie "better pic" street clip',
   'gracie.bestie_',
   null,
   null, 18.0, 720, 1566,
   'street-interaction',
   'the pink phone',
   'Full 18s swap proven (girl #1). Views unrecorded — fill in when verified.'),
  ('gracie-glizzy',
   'Gracie Bestie Flaming Glizzy challenge',
   'gracie.bestie_',
   null,
   null, 17.5, 720, 1566,
   'challenge',
   'the food',
   'Full swap proven (girl #2). Views unrecorded — fill in when verified.'),
  ('wap-stage',
   'WAP sign-language interpreter on stage',
   'velmabutginger',
   'https://www.instagram.com/reel/DfdE65qs7BF/',
   null, 12.2, 720, 1566,
   'stage-performance',
   null,
   'NO product on screen — the app must show the Shop warning for this clip. Alina swaps proven (dress, outfit, curvy).')
on conflict (slug) do update set
  title = excluded.title,
  source_handle = excluded.source_handle,
  source_url = excluded.source_url,
  views = excluded.views,
  duration_seconds = excluded.duration_seconds,
  width = excluded.width,
  height = excluded.height,
  category = excluded.category,
  product_on_screen = excluded.product_on_screen,
  product_note = excluded.product_note;

select slug, title, views, duration_seconds, category from base_clips order by views desc nulls last;
