"""Clipping lane — POST /clip worker logic (long-form in, vertical
shorts out).

Route lives in app/server.py (Step 6, user token only, enqueue only).
This module holds the pure validation + the FFmpeg cutting that the
worker runs. Nothing here runs inline in a request handler.

v1 scope — cutting only, no moment detection:
- Input: a long-form source (asset_id or source_url) + a list of
  moments [{start, end}] chosen by the caller (the app, or Matt by
  hand). Moment DETECTION (transcript + hook/energy scoring) is the
  open design gap in spec SS1D/SS9 — it is NOT invented here. Until a
  detection path is built and verified, moments come from the app or
  from the user; this job only cuts what it is given.
- Each moment becomes one vertical 9:16 short (720x1280, centre-crop
  to cover, audio kept), saved as a normal video_clip asset the app
  can list in the library/editor — not a renders row, not a frozen
  project output. One project row per request (recipe_name "clip_cut")
  is kept for traceability, and each short gets an asset_relationships
  'version_of' row back to the source asset.
- Limits: 1-10 moments per job, each 5-90s. Source <= 100MB when it
  comes from source_url. No AI call, no spend, no new env vars.

Cutting is pure FFmpeg (same job pattern as ffmpeg_effect), so the
worker re-validates everything server-side and raises on any failure;
the worker marks the job failed and no partial shorts are left behind
(the asset inserts happen in one transaction after all cuts succeed).
"""
import hashlib
import json
import os
import subprocess
import tempfile
import time
import uuid

MAX_MOMENTS = 10
MIN_SHORT_SEC = 5.0
MAX_SHORT_SEC = 90.0
OUT_WIDTH = 720
OUT_HEIGHT = 1280
MAX_SOURCE_BYTES = 100 * 1024 * 1024


def validate_clip_request(moments):
    """Validate a /clip moments list. Returns a cleaned list of
    {start, end, duration} sorted by start. Raises ValueError on
    anything out of v1 scope. The worker re-runs this server-side;
    the route's check is not trusted."""
    if not isinstance(moments, list) or not moments:
        raise ValueError("moments must be a non-empty list")
    if len(moments) > MAX_MOMENTS:
        raise ValueError(f"at most {MAX_MOMENTS} moments per clip job, got {len(moments)}")
    cleaned = []
    for i, m in enumerate(moments):
        if not isinstance(m, dict):
            raise ValueError(f"moments[{i}] must be an object with start/end")
        try:
            start = float(m.get("start"))
            end = float(m.get("end"))
        except (TypeError, ValueError):
            raise ValueError(f"moments[{i}].start/end must be numbers")
        if start < 0:
            raise ValueError(f"moments[{i}].start must be >= 0, got {start}")
        if end <= start:
            raise ValueError(f"moments[{i}].end must be > start, got start={start} end={end}")
        dur = end - start
        if not (MIN_SHORT_SEC <= dur <= MAX_SHORT_SEC):
            raise ValueError(
                f"moments[{i}] is {dur:.1f}s, v1 shorts must be "
                f"{MIN_SHORT_SEC:.0f}-{MAX_SHORT_SEC:.0f}s")
        cleaned.append({"start": round(start, 3), "end": round(end, 3),
                        "duration": round(dur, 3)})
    cleaned.sort(key=lambda m: m["start"])
    for prev, cur in zip(cleaned, cleaned[1:]):
        if cur["start"] < prev["end"]:
            raise ValueError("moments must not overlap")
    return cleaned


def build_clip_blueprint(asset_ids):
    """Synthesized blueprint for the one-project-per-clip-request row.
    Uses only the existing BLUEPRINT_KEYS from step6.create_project;
    recipe_name marks the row as a clipping job."""
    return {
        "hook_type": "clip_cut",
        "first_frame": str(asset_ids[0]) if asset_ids else "",
        "shot_list": [{"role": "clip", "duration": MAX_SHORT_SEC} for _ in (asset_ids or [None])],
        "length": MAX_SHORT_SEC,
        "cta": "",
        "music": "",
        "recipe_name": "clip_cut",
    }


def cut_short(src, start, duration, out_path, ffmpeg="ffmpeg"):
    """Cut one vertical 9:16 short: centre-crop to cover 720x1280,
    30fps, libx264 / yuv420p, audio kept (aac), +faststart. A fresh
    re-encode with source metadata stripped (-map_metadata -1), so no
    source metadata or provenance tags carry over into the stored
    short. This is a plain cut, not an AI-generated export, so no
    AI label is applied here (spec SS3's AI label covers swapped
    exports only). Input seeking (-ss before -i) is fast on long-form
    sources; cuts land on the nearest seek point, which is fine for
    v1 — frame-exact cuts are a later refinement, not a silent
    re-encode here."""
    cmd = [ffmpeg, "-y", "-v", "error", "-ss", str(start), "-t", str(duration),
           "-i", src, "-vf",
           f"scale={OUT_WIDTH}:{OUT_HEIGHT}:force_original_aspect_ratio=increase,"
           f"crop={OUT_WIDTH}:{OUT_HEIGHT},setsar=1,fps=30",
           "-map_metadata", "-1",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
           "-movflags", "+faststart", out_path]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if res.returncode != 0 or not os.path.exists(out_path):
        raise RuntimeError(f"ffmpeg clip cut failed: {(res.stderr or '').strip()[:300]}")
    return out_path


def execute_clip_cut(conn, storage, user_id, payload, job_id=None):
    """Worker-side execution of one clip_cut job.

    Re-validates everything server-side, resolves the source, cuts
    each moment, and stores every short as an ACTIVE video_clip asset
    (derived from an already-active source, so no quarantine step —
    same provenance shape as effects v1: source_origin NULL,
    production_method 'assembled', category 'source_video').
    All asset inserts happen in one transaction after every cut
    succeeds, so a failed job leaves no partial shorts behind.
    """
    from app import step6 as s6
    from app import swap as sw
    from app.crm import log_event
    from app.config import CONFIG

    user_id = str(user_id)
    job_id = str(job_id or uuid.uuid4())
    moments = validate_clip_request(payload.get("moments"))
    project_id = str(payload.get("project_id") or "")
    brand_id = str(payload.get("brand_id") or "")
    if not project_id:
        raise ValueError("clip_cut job missing project_id")
    if not brand_id:
        raise ValueError("clip_cut job missing brand_id")
    source_asset_id = payload.get("asset_id")
    source_url = payload.get("source_url")
    if bool(source_asset_id) == bool(source_url):
        raise ValueError("exactly one of asset_id or source_url is required")

    start_time = time.time()
    with tempfile.TemporaryDirectory() as tmp:
        if source_asset_id:
            with conn.cursor() as cur:
                s6.set_user_context(cur, user_id, False)
                cur.execute("SELECT brand_id FROM projects WHERE id=%s AND user_id=%s",
                            (project_id, user_id))
                proj = cur.fetchone()
                if not proj:
                    raise ValueError("project not found")
                if str(proj[0]) != brand_id:
                    raise ValueError("project belongs to a different brand")
                row = s6._check_asset_owner(cur, source_asset_id, user_id)
                if not row:
                    raise ValueError("source asset not found or not owned")
                if str(row[1]) != brand_id:
                    raise ValueError("source asset belongs to a different brand")
                if row[2] != "video_clip":
                    raise ValueError(f"clip_cut needs a video_clip source asset, got kind={row[2]}")
                if row[7] != "active":
                    raise ValueError(f"source asset is not active (status={row[7]})")
                storage_path = row[8]
            src_path = storage.get_path(storage_path)
            if not os.path.exists(src_path):
                raise ValueError("source asset file not found on backend storage")
        else:
            src_path = sw.download_source_url(source_url, tmp, max_bytes=MAX_SOURCE_BYTES)

        source_duration = sw.probe_duration(src_path)
        if source_duration is None:
            raise ValueError("could not probe source duration")
        for m in moments:
            if m["end"] > source_duration + 0.5:
                raise ValueError(
                    f"moment {m['start']}-{m['end']}s runs past the source "
                    f"({source_duration:.1f}s)")

        cut_files = []
        for i, m in enumerate(moments):
            out = os.path.join(tmp, f"short-{i}.mp4")
            cut_short(src_path, m["start"], m["duration"], out)
            if os.path.getsize(out) == 0:
                raise RuntimeError(f"clip cut {i} produced an empty file")
            cut_files.append(out)

        shorts = []
        stored = []
        try:
            for i, (m, cut_file) in enumerate(zip(moments, cut_files)):
                with open(cut_file, "rb") as f:
                    file_hash = hashlib.sha256(f.read()).hexdigest()
                rel_path = storage.put(user_id, brand_id, "video_clip",
                                       f"clip-{job_id}-{i}.mp4", cut_file)
                stored.append(rel_path)
                shorts.append({"start": m["start"], "end": m["end"],
                               "duration": m["duration"], "file_path": rel_path,
                               "hash_sha256": file_hash})
        except Exception:
            for rel_path in stored:
                try:
                    os.remove(storage.get_path(rel_path))
                except Exception:
                    pass
            raise

    elapsed = int(time.time() - start_time)
    try:
        with conn.cursor() as cur:
            s6.set_user_context(cur, user_id, False)
            for s in shorts:
                source_label = (f"asset {source_asset_id}" if source_asset_id
                                else f"URL {source_url}")
                cur.execute("""INSERT INTO assets (user_id, brand_id, type, storage_path, kind, category,
                               source_origin, production_method, hash_sha256, mime, status,
                               duration, description)
                               VALUES (%s,%s,'video_clip',%s,'video_clip','source_video',NULL,'assembled',%s,'video/mp4','active',%s,%s)
                               RETURNING id""",
                            (user_id, brand_id, s["file_path"], s["hash_sha256"],
                             s["duration"],
                             f"Clipped {s['start']}-{s['end']}s from {source_label} (clip job {job_id})"))
                s["asset_id"] = str(cur.fetchone()[0])
                if source_asset_id:
                    cur.execute("""INSERT INTO asset_relationships (user_id, brand_id, source_asset_id,
                                   target_asset_id, relationship_type)
                                   VALUES (%s,%s,%s,%s,'version_of')""",
                                (user_id, brand_id, s["asset_id"], source_asset_id))
        conn.commit()
    except Exception:
        conn.rollback()
        for rel_path in stored:
            try:
                os.remove(storage.get_path(rel_path))
            except Exception:
                pass
        raise
    log_event(CONFIG.crm_log_path, "clip_cut_done", user_id=user_id, job_id=job_id,
              project_id=project_id, shorts=len(shorts),
              source_asset_id=source_asset_id, elapsed_sec=elapsed)
    return {"project_id": project_id, "source_asset_id": source_asset_id,
            "source_url": source_url if not source_asset_id else None,
            "source_duration_sec": round(source_duration, 2),
            "count": len(shorts),
            "shorts": [{"asset_id": s["asset_id"], "start": s["start"],
                        "end": s["end"], "duration_sec": s["duration"],
                        "file_path": s["file_path"]} for s in shorts]}
