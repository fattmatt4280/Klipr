-- Klipr voice collection seed — run once in the Supabase SQL editor
-- (project qexvqansnxsohgpxhhvh). Idempotent: re-running inserts nothing new.
--
-- Source of truth for the voice list is the Voicebox server manifest
-- (stock_voices/manifest.json on the VPS) + Matt's live clone fatt_matt.
-- The `voices` table has no name/description columns: display metadata
-- (name, description, gender, style) lives in voices-catalog.json next to
-- this file and/or comes from the Voicebox GET /voices manifest at runtime.
-- voicebox_model_id is the Voicebox voice NAME passed to POST /speak.
-- sample_clip_ref is the stock reference WAV on the Voicebox server.
--
-- Owner: Matt's operator user (matt_operator).

INSERT INTO voices (user_id, voicebox_model_id, sample_clip_ref)
SELECT 'bc104804-a385-4543-b4e8-27bd9079e570', v.voicebox_model_id, v.sample_clip_ref
FROM (VALUES
  -- Stock male narrators (ElevenLabs premade reference clips)
  ('adam',    'adam.wav'),    -- Deep American male narrator, middle-aged
  ('antoni',  'antoni.wav'),  -- Well-rounded young American male narrator
  ('arnold',  'arnold.wav'),  -- Crisp American male narrator, middle-aged
  ('josh',    'josh.wav'),    -- Deep young American male narrator
  ('sam',     'sam.wav'),     -- Raspy young American male narrator
  ('daniel',  'daniel.wav'),  -- Authoritative British male, middle-aged (news/broadcast)
  -- Stock female narrators (bella is the Voicebox server default)
  ('bella',   'bella.wav'),   -- Soft young American female (news/narration) — DEFAULT
  ('domi',    'domi.wav'),    -- Strong young American female narrator
  ('elli',    'elli.wav'),    -- Expressive young American female
  ('rachel',  'rachel.wav'),  -- Calm young American female narrator
  ('dorothy', 'dorothy.wav'), -- Pleasant young British female narrator
  -- Custom Kratos voices (cloned from user video)
  ('kratos',  'kratos.wav'),  -- Kratos man voice, kid segments excluded
  ('kratos2', 'kratos2.wav'), -- Kratos v2: Demucs-isolated vocals
  -- Matt's own cloned voice (live clone, Nov 8 — verify file name on VPS)
  ('fatt_matt', 'fatt_matt.wav') -- Matt's voice, keep as fallback; redo is fatt_matt_v2
) AS v(voicebox_model_id, sample_clip_ref)
WHERE NOT EXISTS (
  SELECT 1 FROM voices w
  WHERE w.user_id = 'bc104804-a385-4543-b4e8-27bd9079e570'
    AND w.voicebox_model_id = v.voicebox_model_id
);

-- Verify:
-- SELECT voicebox_model_id, sample_clip_ref, created_at FROM voices
--  WHERE user_id = 'bc104804-a385-4543-b4e8-27bd9079e570' ORDER BY voicebox_model_id;
-- Expect 14 rows.
