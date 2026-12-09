-- Klipr: asset search — tag backfill for base_clips
-- Run in the Supabase SQL editor (project qexvqansnxsohgpxhhvh)
-- BEFORE pasting LOVABLE-PROMPT-asset-search-pexels.md into Lovable.
-- Idempotent: ADD COLUMN IF NOT EXISTS + UPDATE by slug.
-- Only touches base_clips (created by seed-shop-base-clips.sql).
-- It does NOT alter assets: the Lovable prompt must inspect the
-- live assets table first and add tags there only if the columns
-- it needs do not already exist. Do not invent asset columns here.
-- REMOVED 2026-11-30 per Matt: the 5 tag UPDATEs for the proven
-- clips (carp-catch, gracie-top-reel, gracie-street-pic, gracie-glizzy,
-- wap-stage) were scrapped with the clips themselves. The column adds
-- + indexes stay; nothing in the app reads search_keywords/mood_tags.

alter table base_clips
  add column if not exists mood_tags text[] not null default '{}',
  add column if not exists search_keywords text[] not null default '{}';

create index if not exists base_clips_search_keywords_idx
  on base_clips using gin (search_keywords);
create index if not exists base_clips_mood_tags_idx
  on base_clips using gin (mood_tags);

select slug, title, category, mood_tags, search_keywords
from base_clips order by views desc nulls last;
