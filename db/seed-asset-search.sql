-- Klipr: asset search — tag backfill for base_clips
-- Run in the Supabase SQL editor (project qexvqansnxsohgpxhhvh)
-- BEFORE pasting LOVABLE-PROMPT-asset-search-pexels.md into Lovable.
-- Idempotent: ADD COLUMN IF NOT EXISTS + UPDATE by slug.
-- Only touches base_clips (created by seed-shop-base-clips.sql).
-- It does NOT alter assets: the Lovable prompt must inspect the
-- live assets table first and add tags there only if the columns
-- it needs do not already exist. Do not invent asset columns here.

alter table base_clips
  add column if not exists mood_tags text[] not null default '{}',
  add column if not exists search_keywords text[] not null default '{}';

create index if not exists base_clips_search_keywords_idx
  on base_clips using gin (search_keywords);
create index if not exists base_clips_mood_tags_idx
  on base_clips using gin (mood_tags);

update base_clips set
  mood_tags = array['outdoors','rural','satisfying','real','daylight'],
  search_keywords = array['catch and cook','fishing','carp','fish','river','outdoors','holding fish','cook','rural','countryside']
where slug = 'carp-catch';

update base_clips set
  mood_tags = array['street','playful','urban','daylight','candid'],
  search_keywords = array['street','city','walking','talking to strangers','interaction','urban','sidewalk','phone','pink phone','candid']
where slug = 'gracie-top-reel';

update base_clips set
  mood_tags = array['street','playful','urban','daylight','candid'],
  search_keywords = array['street','city','walking','photo','picture','interaction','urban','sidewalk','phone','candid']
where slug = 'gracie-street-pic';

update base_clips set
  mood_tags = array['playful','challenge','food','street','daylight'],
  search_keywords = array['food challenge','eating','hot dog','glizzy','street food','challenge','funny','food']
where slug = 'gracie-glizzy';

update base_clips set
  mood_tags = array['stage','performance','energetic','indoor','crowd'],
  search_keywords = array['stage','performance','concert','sign language','interpreter','dancing','crowd','live show','music']
where slug = 'wap-stage';

select slug, title, category, mood_tags, search_keywords
from base_clips order by views desc nulls last;
