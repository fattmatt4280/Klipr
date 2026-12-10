"""Server-side merge: put a voiceover audio track onto a video.

The editor currently joins voice and video inside the browser. This
module gives Lovable a server merge step instead, at POST /merge:
the editor uploads the voiceover once as an audio asset (POST /assets,
kind="audio"), then POST /merge names the video (a finished render or
a video asset) and the audio asset. The merge runs in the worker, never
in the request handler — same enqueue-only rule as /swap, /clip and
/effects/render — and the result is a new finished_video asset + render
row, downloadable via GET /renders/<render_id>/file.

Semantics are the dub's semantics: the new audio REPLACES the video's
original audio (it is not mixed over it), the video stream is copied
without re-encoding, and the source video is never touched — the
original-audio video stays intact, the merged video is a second,
additional finished_video asset. The merge runs through the dub's
mux_dub() — there is exactly one ffmpeg mux path in the codebase.

The one step the dub does not need: the audio is arbitrary (a recorded
voiceover, not a dub track built to the video's length), so it is
fitted to the video duration first — longer audio is trimmed, shorter
audio is padded with silence — the same apad/atrim rule the dub track
builder uses. A merge never fails the source: a bad audio file or a
failed ffmpeg step fails the merge job only.

Limits (swap parity): video <= 120s, audio file <= 100MB. Formats are
whatever ffmpeg can read (mp4/mov video; mp3/wav/m4a/aac/ogg audio) —
probed, not extension-checked. Free: $0, local ffmpeg only.
"""
import hashlib
import json
import os
import tempfile
import uuid

from app import dub

MAX_VIDEO_SEC = 120.0  # same cap as swap source clips
MAX_AUDIO_BYTES = 100 * 1024 * 1024  # same cap as swap source files
MERGE_MODES = ("replace",)


class MergeError(RuntimeError):
    """An expected merge failure (bad request or failed stage)."""


def _uuid_str(value):
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, AttributeError, TypeError):
        return None


def validate_merge_request(body):
    """Validate a POST /merge body. Returns a cleaned dict:
    {"video_render_id"|"video_asset_id", "audio_asset_id", "mode"}.
    Raises ValueError on anything malformed. Ownership and existence
    are checked by the handler/worker, not here."""
    if not isinstance(body, dict):
        raise ValueError("request body must be a JSON object")
    video_render_id = _uuid_str(body.get("video_render_id"))
    video_asset_id = _uuid_str(body.get("video_asset_id"))
    if bool(video_render_id) == bool(video_asset_id):
        raise ValueError("exactly one of video_render_id or "
                         "video_asset_id is required")
    audio_asset_id = _uuid_str(body.get("audio_asset_id"))
    if not audio_asset_id:
        raise ValueError("audio_asset_id is required")
    mode = body.get("mode", "replace")
    if mode not in MERGE_MODES:
        raise ValueError("mode must be 'replace'")
    cleaned = {"audio_asset_id": audio_asset_id, "mode": mode}
    if video_render_id:
        cleaned["video_render_id"] = video_render_id
    else:
        cleaned["video_asset_id"] = video_asset_id
    return cleaned


def build_merge_blueprint():
    """Synthesized blueprint for the one-project-per-merge row, for the
    asset-sourced path (a render-sourced merge reuses the source
    render's project instead, dub-style). Duration is unknown at
    enqueue time — the worker probes it — so length is 0; the render
    row and the job result carry the real duration_sec."""
    return {
        "hook_type": "merge",
        "first_frame": "",
        "shot_list": [{"role": "clip", "duration": 0}],
        "length": 0,
        "cta": "",
        "music": "",
        "recipe_name": "merge",
    }


def fit_audio_to_duration(audio_path, duration, out_path, ffmpeg="ffmpeg"):
    """Fit an audio file to exactly `duration` seconds: longer audio
    is trimmed, shorter audio is padded with silence (apad then
    atrim — the same rule build_dub_track uses). Output is a mono
    16-bit WAV, ready for mux_dub. -vn: the audio may arrive as a
    video file (e.g. an mp4 voiceover) — only its audio stream is
    wanted. Raises MergeError on failure."""
    duration = float(duration)
    if duration <= 0:
        raise MergeError("video duration must be > 0")
    cmd = [ffmpeg, "-y", "-v", "error", "-i", audio_path, "-vn",
           "-af", f"apad,atrim=0:{duration:.3f}",
           "-c:a", "pcm_s16le", out_path]
    res = dub._run(cmd, timeout=300)
    if res.returncode != 0 or not os.path.exists(out_path):
        raise MergeError(f"audio fit failed: {(res.stderr or '').strip()[:300]}")
    return out_path


def execute_merge(conn, storage, user_id, payload, job_id=None):
    """Worker-side execution of one merge job. Re-validates everything
    server-side, fits the audio to the video duration, muxes through
    dub.mux_dub, and stores the merged MP4 + render row exactly like
    the dub does. Returns the render dict for the job result. Raises
    on any failure; the worker marks the job failed and no partial
    render row is left behind (DB writes happen once, after ffmpeg)."""
    from app import step6 as s6

    user_id = str(user_id)
    cleaned = validate_merge_request(payload)
    project_id = str(payload.get("project_id") or "")
    if not project_id:
        raise MergeError("merge job missing project_id")
    brand_id = str(payload.get("brand_id") or "")
    if not brand_id:
        raise MergeError("merge job missing brand_id")
    audio_asset_id = cleaned["audio_asset_id"]

    with conn.cursor() as cur:
        s6.set_user_context(cur, user_id, False)
        # Resolve the video: a finished render (its project/brand are
        # reused, dub-style) or a video asset.
        video_path_rel = None
        video_asset_id = None
        aspect_ratio = "9:16"
        if cleaned.get("video_render_id"):
            cur.execute("""SELECT project_id, brand_id, asset_id,
                           aspect_ratio, file_path FROM renders
                           WHERE id=%s AND user_id=%s""",
                        (cleaned["video_render_id"], user_id))
            row = cur.fetchone()
            if not row:
                raise MergeError("video render not found for this user")
            project_id, brand_id = str(row[0]), str(row[1])
            video_asset_id = str(row[2]) if row[2] else None
            aspect_ratio = row[3] or "9:16"
            video_path_rel = row[4]
            if not video_path_rel:
                raise MergeError("video render has no file to merge")
        else:
            row = s6._check_asset_owner(cur, cleaned["video_asset_id"], user_id)
            if not row:
                raise MergeError("video asset not found or not owned")
            if row[2] not in ("video_clip", "finished_video"):
                raise MergeError(f"merge needs a video_clip or "
                                 f"finished_video source asset, got kind={row[2]}")
            if row[7] != "active":
                raise MergeError(f"video asset is not active (status={row[7]})")
            video_asset_id = str(row[0])
            video_path_rel = row[8]
        # Resolve the audio: an 'audio' asset, active (upload via
        # POST /assets lands quarantined — activate it first).
        row = s6._check_asset_owner(cur, audio_asset_id, user_id)
        if not row:
            raise MergeError("audio asset not found or not owned")
        if row[2] != "audio":
            raise MergeError(f"merge needs an audio asset, got kind={row[2]}")
        if row[7] != "active":
            raise MergeError(f"audio asset is not active (status={row[7]}) — "
                             "activate it via POST /assets/<id>/activate first")
        audio_path_rel = row[8]
    # No same-brand check: user_id from the token is the only
    # ownership boundary (Nov 28 swap decision). The merged asset
    # files under the video's brand; the audio asset's brand is
    # just its own filing.
    conn.rollback()

    video_path = storage.get_path(video_path_rel)
    audio_path = storage.get_path(audio_path_rel)
    if not os.path.exists(video_path):
        raise MergeError("video file not found on backend storage")
    if not os.path.exists(audio_path):
        raise MergeError("audio file not found on backend storage")
    if os.path.getsize(audio_path) > MAX_AUDIO_BYTES:
        raise MergeError(f"audio file is {os.path.getsize(audio_path)} bytes, "
                         f"v1 limit is {MAX_AUDIO_BYTES} bytes")
    duration = dub.probe_duration(video_path)
    if not duration:
        raise MergeError("could not probe video duration")
    if duration > MAX_VIDEO_SEC:
        raise MergeError(f"video is {duration:.0f}s, "
                         f"merge v1 limit is {MAX_VIDEO_SEC:.0f}s")
    if not dub.probe_has_audio(audio_path):
        raise MergeError("audio asset has no audio stream")

    render_id = str(uuid.uuid4())
    with tempfile.TemporaryDirectory() as tmp:
        fitted = os.path.join(tmp, "merge-audio.wav")
        fit_audio_to_duration(audio_path, duration, fitted)
        merged_filename = f"merge-{uuid.uuid4().hex[:8]}.mp4"
        merged_tmp = os.path.join(tmp, merged_filename)
        try:
            dub.mux_dub(video_path, fitted, merged_tmp)
        except dub.DubError as e:
            raise MergeError(f"merge mux failed: {e}")
        with open(merged_tmp, "rb") as f:
            merged_bytes = f.read()
        merged_hash = hashlib.sha256(merged_bytes).hexdigest()
        rel_path = storage.put(user_id, brand_id, "finished_video",
                               merged_filename, merged_tmp)
    merged_duration = dub.probe_duration(storage.get_path(rel_path)) or duration
    with conn.cursor() as cur:
        s6.set_user_context(cur, user_id, False)
        cur.execute("""INSERT INTO assets (user_id, brand_id, type, storage_path, kind, category,
                       source_origin, production_method, hash_sha256, mime, status,
                       generator_provider, generator_model)
                       VALUES (%s,%s,'finished_video',%s,'finished_video','finished_video',NULL,'assembled',%s,'video/mp4','active',%s,%s)
                       RETURNING id""",
                    (user_id, brand_id, rel_path, merged_hash,
                     "ffmpeg", "merge"))
        finished_asset_id = str(cur.fetchone()[0])
        cur.execute("""INSERT INTO renders (id, user_id, project_id, brand_id, asset_id,
                       origin_composition, aspect_ratio, file_path, time_to_render_sec)
                       VALUES (%s,%s,%s,%s,%s,%s::jsonb,%s,%s,%s) RETURNING id""",
                    (render_id, user_id, project_id, brand_id, finished_asset_id,
                     json.dumps({"merge_of": cleaned.get("video_render_id") or cleaned.get("video_asset_id"),
                                 "audio_asset_id": audio_asset_id,
                                 "mode": cleaned["mode"]}),
                     aspect_ratio, rel_path, 0))
        if video_asset_id:
            cur.execute("""INSERT INTO asset_relationships (user_id, brand_id, source_asset_id,
                           target_asset_id, relationship_type)
                           VALUES (%s,%s,%s,%s,'version_of')""",
                        (user_id, brand_id, finished_asset_id, video_asset_id))
    conn.commit()
    return {"render_id": render_id, "project_id": project_id,
            "asset_id": finished_asset_id, "file_path": rel_path,
            "duration_sec": round(merged_duration, 2),
            "video_render_id": cleaned.get("video_render_id"),
            "video_asset_id": cleaned.get("video_asset_id"),
            "audio_asset_id": audio_asset_id, "mode": cleaned["mode"]}
