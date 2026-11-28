#!/usr/bin/env python3
"""Build klipr/db/seed-video-templates.sql from the video library.

Reads video-library/templates/manifest.json + the four template files and
emits the seed SQL for the video_templates table. The template files are
the source of truth — edit them, re-run this script, re-run the SQL.

Usage:
    python3 build-video-templates-seed.py

Output: seed-video-templates.sql next to this script. Idempotent: re-running
the SQL upserts by slug, so template edits flow through.
"""

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIB = HERE.parent.parent / "video-library"
MANIFEST = LIB / "templates" / "manifest.json"
OUT = HERE / "seed-video-templates.sql"

TABLE_SQL = """-- Klipr video-templates seed — run in the Supabase SQL editor
-- (project qexvqansnxsohgpxhhvh). Idempotent: re-running upserts by slug.
--
-- Source of truth is the video library: video-library/templates/manifest.json
-- + the template files it points at. Edit a template there, re-run
-- build-video-templates-seed.py, re-run this SQL.
--
-- video_templates is shared library content, not per-user data: every
-- authenticated user can READ it; only the SQL editor / service role writes
-- it (no INSERT/UPDATE policy for app users — templates are edited in the
-- library and re-seeded, never edited inside the app).

CREATE TABLE IF NOT EXISTS video_templates (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  slug text UNIQUE NOT NULL,
  name text NOT NULL,
  tagline text,
  best_for text,
  runtime_seconds integer NOT NULL,
  shot_count integer NOT NULL,
  aspect_ratio text NOT NULL,
  template_body text NOT NULL,
  placeholders text[] NOT NULL DEFAULT '{}',
  source_entry text,
  source_entry_cost_usd numeric(6, 2),
  render_command text,
  is_active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE video_templates ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "video_templates read" ON video_templates;
CREATE POLICY "video_templates read" ON video_templates
  FOR SELECT TO authenticated USING (is_active = true);

"""


def sql_text(value):
    """Dollar-quote a string for SQL. Bodies contain single quotes but no
    $template$ marker, so $template$ quoting is safe."""
    assert "$template$" not in value, "template body contains $template$"
    return f"$template${value}$template$"


def sql_str(value):
    return "'" + value.replace("'", "''") + "'"


def main():
    manifest = json.loads(MANIFEST.read_text())
    rows = []
    for t in manifest["templates"]:
        body = (LIB / t["template_file"]).read_text()
        placeholders = sorted(set(re.findall(r"\{\{(\w+)\}\}", body)))
        ph_array = "ARRAY[" + ", ".join(sql_str(p) for p in placeholders) + "]"
        rows.append(
            "INSERT INTO video_templates\n"
            "  (slug, name, tagline, best_for, runtime_seconds, shot_count,\n"
            "   aspect_ratio, template_body, placeholders, source_entry,\n"
            "   source_entry_cost_usd, render_command)\n"
            f"VALUES ({sql_str(t['slug'])}, {sql_str(t['name'])}, "
            f"{sql_str(t['tagline'])}, {sql_str(t['best_for'])}, "
            f"{t['runtime_seconds']}, {t['shot_count']}, "
            f"{sql_str(t['aspect_ratio'])}, {sql_text(body)}, {ph_array}, "
            f"{sql_str(t['source_entry'])}, {t['source_entry_cost_usd']}, "
            f"{sql_str(t['render_command'])})\n"
            "ON CONFLICT (slug) DO UPDATE SET\n"
            "  name = EXCLUDED.name,\n"
            "  tagline = EXCLUDED.tagline,\n"
            "  best_for = EXCLUDED.best_for,\n"
            "  runtime_seconds = EXCLUDED.runtime_seconds,\n"
            "  shot_count = EXCLUDED.shot_count,\n"
            "  aspect_ratio = EXCLUDED.aspect_ratio,\n"
            "  template_body = EXCLUDED.template_body,\n"
            "  placeholders = EXCLUDED.placeholders,\n"
            "  source_entry = EXCLUDED.source_entry,\n"
            "  source_entry_cost_usd = EXCLUDED.source_entry_cost_usd,\n"
            "  render_command = EXCLUDED.render_command,\n"
            "  updated_at = now();\n"
        )
    OUT.write_text(TABLE_SQL + "\n".join(rows))
    print(f"Wrote {OUT} ({len(rows)} templates)")


if __name__ == "__main__":
    main()
