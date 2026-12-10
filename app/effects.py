"""Contabo FFmpeg effects — POST /effects/render worker logic (v1).

Route lives in app/server.py (Step 6, user token only, enqueue only).
This module holds the pure validation + the ffmpeg execution that the
worker runs. Nothing here runs inline in a request handler.

v1 scope — one pipeline, two effects, ffmpeg filters only:
- collage: 2-4 video clips side by side in vertical strips (E-009),
  all playing at once, 1080x1920, no audio.
- glitch: one video clip, clean most of the time, brief RGB-split +
  static-noise bursts (E-002), 1080x1920, no audio.
CPU-friendly plain filters (hstack/crop/scale, rgbashift/noise/overlay).
No ML, no new deps, no new env vars, no secrets.

OUT OF SCOPE in v1 (say so, do not attempt): silhouette / rotoscope /
mask-reveal — those need segmentation, which plain ffmpeg cannot do.
They stay demo-only / Phase 2 until a segmentation path is approved.

How an effect becomes a downloadable render (same path as photo-motion):
- The route validates ownership, then creates one fresh project per
  request via step6.create_project with a synthesized blueprint
  (recipe_name "effect:<name>"). One project per request means the
  "blueprint frozen" rule can never block a re-run — each effect render
  gets its own project row.
- The worker runs the ffmpeg adapter, stores the MP4 with
  storage.put(kind="finished_video"), and inserts the finished asset +
  renders row + asset_usage rows exactly like step6.render_project.
  renders.project_id is NOT NULL, which is why the project row exists.
- The finished MP4 downloads via the existing GET /renders/<id>/file.
  No second download system. Polling is the existing job shape:
  GET /jobs returns the job payload, and the worker merges
  {render_id, file_path, asset_id, duration_sec, effect} into it
  via queue.set_result (same as media_fetch).
"""
import hashlib
import json
import os
import subprocess
import tempfile
import time
import uuid

EFFECTS = ("collage", "glitch")
# effect -> (min assets, max assets)
EFFECT_LIMITS = {"collage": (2, 4), "glitch": (1, 1)}
DEFAULT_DURATION = {"collage": 3.0, "glitch": 5.0}
MIN_DURATION_SEC = 1.0
MAX_DURATION_SEC = 15.0
GLITCH_INTENSITIES = ("low", "medium", "high")


def validate_effect_request(effect, params, asset_ids):
    """Validate an /effects/render body. Returns cleaned params dict.

    Raises ValueError on anything out of v1 scope. The worker re-runs
    this server-side; the route's check is not trusted.
    """
    if effect not in EFFECTS:
        raise ValueError(f"unknown effect: {effect!r} (v1 supports: {', '.join(EFFECTS)})")
    if not isinstance(asset_ids, list) or not asset_ids:
        raise ValueError("asset_ids must be a non-empty list")
    lo, hi = EFFECT_LIMITS[effect]
    if not (lo <= len(asset_ids) <= hi):
        raise ValueError(f"{effect} needs {lo}-{hi} asset(s), got {len(asset_ids)}")
    if len(set(asset_ids)) != len(asset_ids):
        raise ValueError("asset_ids must not repeat an asset")
    params = params or {}
    if not isinstance(params, dict):
        raise ValueError("params must be an object")
    try:
        duration = float(params.get("duration", DEFAULT_DURATION[effect]))
    except (TypeError, ValueError):
        raise ValueError("params.duration must be a number")
    if not (MIN_DURATION_SEC <= duration <= MAX_DURATION_SEC):
        raise ValueError(f"params.duration must be {MIN_DURATION_SEC}-{MAX_DURATION_SEC}s, got {duration}")
    cleaned = {"duration": duration}
    if effect == "glitch":
        intensity = params.get("intensity", "medium")
        if intensity not in GLITCH_INTENSITIES:
            raise ValueError(f"params.intensity must be one of {', '.join(GLITCH_INTENSITIES)}, got {intensity!r}")
        try:
            burst_every = float(params.get("burst_every", 3.0))
            burst_len = float(params.get("burst_len", 0.5))
        except (TypeError, ValueError):
            raise ValueError("params.burst_every / burst_len must be numbers")
        if not (1.0 <= burst_every <= 10.0):
            raise ValueError(f"params.burst_every must be 1-10s, got {burst_every}")
        if not (0.2 <= burst_len <= 1.0):
            raise ValueError(f"params.burst_len must be 0.2-1s, got {burst_len}")
        cleaned.update({"intensity": intensity, "burst_every": burst_every, "burst_len": burst_len})
    return cleaned


def build_effect_blueprint(effect, params, asset_ids):
    """Synthesized blueprint for the one-project-per-effect-render row.

    Uses only the existing BLUEPRINT_KEYS from step6.create_project;
    recipe_name marks the row as an effect render so it is easy to
    tell apart from photo-motion projects in GET /projects.
    """
    duration = params["duration"]
    return {
        "hook_type": "effect",
        "first_frame": str(asset_ids[0]),
        "shot_list": [{"role": "clip", "duration": duration} for _ in asset_ids],
        "length": duration,
        "cta": "",
        "music": "",
        "recipe_name": f"effect:{effect}",
    }


def _probe_duration(path, ffprobe="ffprobe"):
    """Duration of a local file via ffprobe. Returns float or None."""
    try:
        res = subprocess.run([ffprobe, "-v", "error", "-show_entries",
                              "format=duration", "-of", "json", path],
                             capture_output=True, text=True, timeout=30)
    except Exception:
        return None
    if res.returncode != 0:
        return None
    try:
        return float(json.loads(res.stdout or "{}").get("format", {}).get("duration"))
    except (TypeError, ValueError):
        return None


def execute_effect_render(conn, storage, video_adapter, user_id, payload, job_id=None):
    """Worker-side execution of one ffmpeg_effect job.

    Re-validates everything server-side, runs ffmpeg via the adapter,
    stores the finished MP4 + renders row exactly like
    step6.render_project, and returns the render dict for the job
    result. Raises on any failure; the worker marks the job failed
    and no partial render row is left behind.
    """
    from app import step6 as s6

    user_id = str(user_id)
    effect = payload.get("effect")
    params = validate_effect_request(effect, payload.get("params"), payload.get("asset_ids"))
    project_id = str(payload.get("project_id") or "")
    asset_ids = [str(a) for a in payload.get("asset_ids", [])]
    if not project_id:
        raise ValueError("ffmpeg_effect job missing project_id")
    start = time.time()
    with conn.cursor() as cur:
        s6.set_user_context(cur, user_id, False)
        cur.execute("SELECT brand_id FROM projects WHERE id=%s AND user_id=%s", (project_id, user_id))
        proj = cur.fetchone()
        if not proj:
            raise ValueError("project not found")
        brand_id = str(proj[0])
        cur.execute("""SELECT pa.asset_id, pa.sequence_index, pa.slot_role,
                       a.storage_path, a.kind, a.status
                       FROM project_assets pa JOIN assets a ON a.id = pa.asset_id
                       WHERE pa.project_id=%s AND pa.user_id=%s
                       ORDER BY pa.sequence_index""",
                    (project_id, user_id))
        planned = cur.fetchall()
        if [str(r[0]) for r in planned] != asset_ids:
            raise ValueError("effect job asset_ids do not match the project")
        active = [(str(r[0]), int(r[1]), str(r[2]), r[3], r[4], r[5]) for r in planned if r[5] == "active"]
        if len(active) != len(asset_ids):
            raise ValueError(f"effect render needs all {len(asset_ids)} assets active, got {len(active)}")
        for r in active:
            if r[4] != "video_clip":
                raise ValueError(f"effects v1 only handles video_clip assets, got kind={r[4]} for asset {r[0]}")
        sources = [storage.get_path(r[3]) for r in active]
    # Duration handling, same rule as the existing render adapters:
    # never ask ffmpeg for more than the shortest source holds.
    requested = params["duration"]
    probed = [_probe_duration(s) for s in sources]
    shortest = min([d for d in probed if d is not None], default=requested)
    duration = min(requested, shortest)
    if duration < MIN_DURATION_SEC:
        raise ValueError(f"shortest source is {shortest:.2f}s, below the {MIN_DURATION_SEC}s minimum")
    # Render outside the DB transaction (ffmpeg), then write all DB rows in one transaction.
    render_id = str(uuid.uuid4())
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, f"effect-{effect}-{render_id}.mp4")
        if effect == "collage":
            video_adapter.collage(sources, out_path, duration)
        else:
            video_adapter.glitch(sources[0], out_path, duration,
                                 intensity=params["intensity"],
                                 burst_every=params["burst_every"],
                                 burst_len=params["burst_len"])
        with open(out_path, "rb") as f:
            rendered_bytes = f.read()
        rendered_hash = hashlib.sha256(rendered_bytes).hexdigest()
        rel_path = storage.put(user_id, brand_id, "finished_video",
                               f"effect-{effect}-{render_id}.mp4", out_path)
    elapsed = int(time.time() - start)
    with conn.cursor() as cur:
        s6.set_user_context(cur, user_id, False)
        cur.execute("""INSERT INTO assets (user_id, brand_id, type, storage_path, kind, category,
                       source_origin, production_method, hash_sha256, mime, status)
                       VALUES (%s,%s,'finished_video',%s,'finished_video','finished_video',NULL,'assembled',%s,'video/mp4','active')
                       RETURNING id""",
                    (user_id, brand_id, rel_path, rendered_hash))
        finished_asset_id = str(cur.fetchone()[0])
        cur.execute("""INSERT INTO renders (id, user_id, project_id, brand_id, asset_id,
                       origin_composition, aspect_ratio, file_path, time_to_render_sec)
                       VALUES (%s,%s,%s,%s,%s,%s::jsonb,'9:16',%s,%s) RETURNING id""",
                    (render_id, user_id, project_id, brand_id, finished_asset_id, json.dumps({}), rel_path, elapsed))
        for idx, r in enumerate(active):
            cur.execute("""INSERT INTO asset_usage (user_id, brand_id, project_id, render_id, asset_id,
                           usage_state, slot_role, sequence_index, occurrence_index, duration, rendered_at)
                           VALUES (%s,%s,%s,%s,%s,'rendered',%s,%s,1,%s,now())""",
                        (user_id, brand_id, project_id, render_id, r[0], r[2], r[1], duration))
        composition = s6._compute_composition(cur, render_id)
        cur.execute("UPDATE renders SET origin_composition=%s::jsonb WHERE id=%s", (json.dumps(composition), render_id))
    conn.commit()
    return {"render_id": render_id, "project_id": project_id, "effect": effect,
            "file_path": rel_path, "asset_id": finished_asset_id,
            "duration_sec": duration, "origin_composition": composition,
            "assets_rendered": len(active)}
