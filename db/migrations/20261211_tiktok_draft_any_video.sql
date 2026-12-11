-- Non-swap TikTok inbox drafts (source asset / video_url) — 2026-12-11.
-- Apply to the LIVE database BEFORE deploying the code that sends those
-- drafts. swap_ugc keeps the original external_posts INSERT (it still
-- supplies render_id and cta_keyword and does not mention asset_id), so
-- a kept-swap draft works before and after this migration. The new
-- sources insert a NULL render_id, an optional NULL cta_keyword, and
-- asset_id, which fail until these columns allow it.
-- Idempotent: safe to run twice.
-- psql "$KLIPR_DATABASE_URL" -f db/migrations/20261211_tiktok_draft_any_video.sql

ALTER TABLE external_posts ALTER COLUMN render_id DROP NOT NULL;
ALTER TABLE external_posts ALTER COLUMN cta_keyword DROP NOT NULL;

ALTER TABLE external_posts
  ADD COLUMN IF NOT EXISTS asset_id uuid REFERENCES assets(id) ON DELETE RESTRICT;
