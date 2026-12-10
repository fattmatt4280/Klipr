-- TikTok Upload/draft (Shop Flow v1) — 2026-11-30.
-- Apply to the LIVE database BEFORE deploying the code bundle:
-- the new server code INSERTs ads_only/flip on every external_posts
-- row and SELECTs tiktok_connections, so deploying the code first
-- would 500 every post log. Idempotent: safe to run twice.
-- Supabase SQL editor (Dashboard -> SQL Editor -> New query) or
-- psql from the VPS: psql "$KLIPR_DATABASE_URL" -f 20261130_tiktok_draft.sql
-- Verify after: SELECT column_name FROM information_schema.columns
--   WHERE table_name='external_posts' AND column_name IN ('ads_only','flip');
--   SELECT count(*) FROM tiktok_connections;  -- 0 rows is fine (no one connected yet)
-- And from the Supabase client (anon key) the tokens must be invisible:
--   SELECT * FROM tiktok_connections;  -- must return 0 rows / permission denied,
--   never a token. RLS is enabled with owner_or_admin, and the client
--   never sets app.current_user_id, so it cannot satisfy the policy.

-- 1. Columns the draft worker stores on the external_posts row.
ALTER TABLE external_posts
  ADD COLUMN IF NOT EXISTS ads_only boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS flip boolean NOT NULL DEFAULT false;

-- 2. TikTok OAuth connections, one row per user, VPS only.
CREATE TABLE IF NOT EXISTS tiktok_connections (
  user_id uuid PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  open_id text,
  display_name text,
  access_token text,
  refresh_token text,
  access_expires_at timestamptz,
  refresh_expires_at timestamptz,
  scope text,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

-- 3. RLS: same owner_or_admin policy as the other tables. The
-- Supabase / Lovable client can never satisfy it (it never sets
-- app.current_user_id), so tokens are unreadable from the browser.
ALTER TABLE tiktok_connections ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS owner_or_admin ON tiktok_connections;
CREATE POLICY owner_or_admin ON tiktok_connections
  USING (app_is_admin() OR user_id = app_user_id())
  WITH CHECK (app_is_admin() OR user_id = app_user_id());
