"""Read-only editor info: what the server's editor can actually do.

Lovable asked what the server can do so the editing can be wired
into the MCP tooling. Scope is INFO ONLY — no edit execution, no new
render jobs, no writes. Two things:

- GET /edit/options: the audited capability list below. Every entry
  names a real code path that exists in this repo. Operations Lovable
  asked about with NO implementation (speed change, standalone crop)
  are listed under "unavailable" with the reason — never presented as
  available. Text overlays, captions, music and free zoom are
  available through the composed edit job (POST /edit, app/edit_job.py).
- GET /edit/video-info: probe one video the caller owns (render id
  or asset id) and return duration / resolution / fps / streams /
  audio presence / file size. Read-only; probes with ffprobe via
  dub.probe_video_info (the single stream-level probe).

Auth is the same user-token auth as the other Step 6 endpoints;
ownership checks mirror POST /merge exactly.
"""
import copy
import os
import uuid

from app import dub

EDIT_OPTIONS_VERSION = "v1"

# Audited capability list. Each "available" entry must name a real
# endpoint + the module/function that implements it. Change this list
# only when the code behind an entry actually lands (or is removed).
EDIT_OPTIONS = {
    "version": EDIT_OPTIONS_VERSION,
    "operations": [
        {
            "id": "trim_moments",
            "name": "Trim / cut moments into shorts",
            "available": True,
            "endpoint": "POST /clip",
            "description": "Cut up to 10 moments from one long-form source into vertical 9:16 shorts. Each short is centre-cropped to cover 720x1280, audio kept.",
            "parameters": [
                {"name": "asset_id", "type": "uuid", "required": "exactly one of asset_id / source_url", "description": "Owned source asset (any video kind)."},
                {"name": "source_url", "type": "string (url)", "required": "exactly one of asset_id / source_url", "description": "Direct video-file URL, or a pasted TikTok / IG / YouTube link."},
                {"name": "moments", "type": "array of {start, end} (seconds, numbers)", "required": True, "description": "1-10 moments, each 5-90s, non-overlapping, sorted by start."},
            ],
            "limits": {"moments_max": 10, "short_min_sec": 5.0, "short_max_sec": 90.0, "source_max_bytes": 104857600, "output": "720x1280, 30fps, audio kept"},
            "implemented_in": "app/clipcut.py (validate_clip_request, execute_clip_cut)",
        },
        {
            "id": "voiceover_replace",
            "name": "Voiceover replace (merge)",
            "available": True,
            "endpoint": "POST /merge",
            "description": "Put a voiceover audio asset onto a video, REPLACING the video's original audio. The video stream is copied, never re-encoded; the source video is never touched.",
            "parameters": [
                {"name": "video_render_id", "type": "uuid", "required": "exactly one of video_render_id / video_asset_id", "description": "Finished render to merge onto."},
                {"name": "video_asset_id", "type": "uuid", "required": "exactly one of video_render_id / video_asset_id", "description": "video_clip or finished_video asset, status active."},
                {"name": "audio_asset_id", "type": "uuid", "required": True, "description": "audio asset, status active (upload via POST /assets, then activate)."},
                {"name": "mode", "type": "string", "required": False, "default": "replace", "enum": ["replace", "mix"], "description": "'replace' swaps the audio out; 'mix' lays the voiceover over the original (see voiceover_mix)."},
                {"name": "pad_video", "type": "boolean", "required": False, "default": False, "description": "When true and the voiceover outlasts the video, freeze the last frame to extend the video (see video_pad)."},
            ],
            "limits": {"video_max_sec": 120.0, "audio_max_bytes": 104857600, "audio_fit": "longer audio trimmed, shorter audio silence-padded to the video duration"},
            "implemented_in": "app/merge.py (validate_merge_request, execute_merge) + app/dub.py (mux_dub, fit_audio_to_duration)",
        },
        {
            "id": "voiceover_mix",
            "name": "Voiceover mix (merge, ducked original)",
            "available": True,
            "endpoint": "POST /merge",
            "description": "Mix the voiceover WITH the video's original audio instead of replacing it: voiceover at full volume, original ducked to 0.25 (-12 dB). A video with no audio stream falls back to replace.",
            "parameters": [
                {"name": "mode", "type": "string", "required": False, "default": "replace", "enum": ["replace", "mix"], "description": "Send \"mix\" on POST /merge; same video/audio refs as voiceover_replace."},
            ],
            "limits": {"video_max_sec": 120.0, "audio_max_bytes": 104857600, "orig_volume": 0.25},
            "implemented_in": "app/merge.py (mux_mix)",
        },
        {
            "id": "video_pad",
            "name": "Video padding (freeze last frame)",
            "available": True,
            "endpoint": "POST /merge",
            "description": "When the voiceover outlasts the video, extend the video to match the audio by freezing its last frame, instead of trimming the audio. The padded video is re-encoded (libx264, yuv420p, crf 23); the original audio stream, if any, is copied untouched.",
            "parameters": [
                {"name": "pad_video", "type": "boolean", "required": False, "default": False, "description": "Send true on POST /merge. Default false keeps v1 behaviour: longer audio is trimmed to the video."},
            ],
            "limits": {"padded_output_max_sec": 120.0, "error_over_cap": "job fails before ffmpeg runs when the voiceover would push the padded output past 120s"},
            "implemented_in": "app/merge.py (pad_video_to_duration)",
        },
        {
            "id": "edit_compose",
            "name": "Composed edit job (trim + zoom + text + captions + music)",
            "available": True,
            "endpoint": "POST /edit",
            "description": "One edit job that renders a whole spec in a single ffmpeg pass (enqueue-only, worker renders, poll GET /jobs, download via GET /renders/<id>/file). Ops apply in canonical order — trim, then zoom, then text/captions, then music — regardless of list order. At most one trim, one zoom, one captions and one music op; multiple text ops allowed. The source video is never touched; output is a new finished_video asset + render row.",
            "parameters": [
                {"name": "video_render_id", "type": "uuid", "required": "exactly one of video_render_id / video_asset_id"},
                {"name": "video_asset_id", "type": "uuid", "required": "exactly one of video_render_id / video_asset_id", "description": "video_clip or finished_video asset, status active."},
                {"name": "ops", "type": "array of op objects (see trim, zoom, text, captions, music entries)", "required": True, "description": ">= 1 op."},
            ],
            "limits": {"video_max_sec": 120.0, "audio_max_bytes": 104857600},
            "implemented_in": "app/edit_job.py (validate_edit_request, execute_edit)",
        },
        {
            "id": "text_overlay",
            "name": "Text overlays",
            "available": True,
            "endpoint": "POST /edit",
            "description": "drawtext overlay in the composed edit job. Font is the bundled Anton (DejaVuSans fallback).",
            "parameters": [
                {"name": "ops[]", "type": "object", "required": True, "description": "{\"op\": \"text\", \"text\": \"SALE\", \"font_size\": 48, \"color\": \"#FFFFFF\", \"x\": \"center\", \"y\": \"bottom\", \"start\": 0, \"end\": 5, \"box\": false}. x/y are left/center/right (or 0-1 fraction) and top/center/bottom (or 0-1 fraction). start/end optional (default: whole clip)."},
            ],
            "limits": {"text_max_chars": 200, "font_size": [16, 200]},
            "implemented_in": "app/edit_job.py (drawtext filter, fontfile())",
        },
        {
            "id": "captions",
            "name": "Captions / subtitles burn-in",
            "available": True,
            "endpoint": "POST /edit",
            "description": "Burn-in captions in the composed edit job: one drawtext per segment, each shown only between its start/end. There is no .srt/.ass file path — segments come in the edit spec.",
            "parameters": [
                {"name": "ops[]", "type": "object", "required": True, "description": "{\"op\": \"captions\", \"segments\": [{\"start\": 0, \"end\": 2, \"text\": \"hi\"}], \"font_size\": 48, \"color\": \"#FFFFFF\", \"x\": \"center\", \"y\": \"bottom\", \"box\": true}."},
            ],
            "limits": {"segments_max": 50, "text_max_chars": 200, "font_size": [16, 200]},
            "implemented_in": "app/edit_job.py (drawtext chain per segment)",
        },
        {
            "id": "music",
            "name": "Music track",
            "available": True,
            "endpoint": "POST /edit",
            "description": "Mix a supplied music track under the video in the composed edit job (original audio stays at full volume; the track loops to cover the video). There is no music library on the server — the caller supplies the track as an active audio asset.",
            "parameters": [
                {"name": "ops[]", "type": "object", "required": True, "description": "{\"op\": \"music\", \"music_asset_id\": \"<uuid>\", \"volume\": 0.3}. volume 0.05-1.0, default 0.3."},
            ],
            "limits": {"audio_max_bytes": 104857600, "volume": [0.05, 1.0]},
            "implemented_in": "app/edit_job.py (amix, music loop)",
        },
        {
            "id": "zoom_free",
            "name": "Free zoom (factor / direction / keyframes)",
            "available": True,
            "endpoint": "POST /edit",
            "description": "Parameterizable zoom in the composed edit job: static factor into a focus point, or an animated linear push from one factor to another over the (trimmed) clip. Implemented as scale + crop with time expressions.",
            "parameters": [
                {"name": "ops[]", "type": "object", "required": True, "description": "{\"op\": \"zoom\", \"factor\": 1.5, \"focus_x\": 0.5, \"focus_y\": 0.4} or {\"op\": \"zoom\", \"from_factor\": 1.0, \"to_factor\": 1.5, \"focus_x\": 0.5, \"focus_y\": 0.5}. factor 1.0-2.0; focus 0-1 each (centre default)."},
            ],
            "limits": {"factor": [1.0, 2.0]},
            "implemented_in": "app/edit_job.py (scale + crop)",
        },
        {
            "id": "flip_horizontal",
            "name": "Horizontal flip (mirror)",
            "available": True,
            "endpoint": "POST /tiktok/draft",
            "description": "Mirror the video horizontally (FFmpeg hflip) on a temp copy — but ONLY as part of sending a TikTok draft to the creator's inbox. There is no standalone flip endpoint or flip job. The draft source is a kept swap render, an owned video asset, or a downloadable video file URL.",
            "parameters": [
                {"name": "source", "type": "string", "required": True, "enum": ["swap_ugc", "asset", "video_url"], "description": "swap_ugc requires render_id and cta_keyword. asset requires asset_id. video_url requires video_url. cta_keyword is optional for asset and video_url."},
                {"name": "render_id", "type": "string", "required": False, "description": "Required when source is swap_ugc. The kept swap render."},
                {"name": "asset_id", "type": "uuid", "required": False, "description": "Required when source is asset. An active video_clip, finished_video, or reference_video the caller owns."},
                {"name": "video_url", "type": "string", "required": False, "description": "Required when source is video_url. An http(s) URL of a video file, for example a signed storage URL. Max 100MB."},
                {"name": "cta_keyword", "type": "string", "required": False, "description": "Required for swap_ugc (max 64). Optional for asset and video_url."},
                {"name": "flip", "type": "boolean", "required": False, "default": False, "description": "Send true on POST /tiktok/draft."},
            ],
            "limits": {"scope": "TikTok draft send only (draft/inbox, never direct post)", "drafts_per_day": 5},
            "implemented_in": "app/tiktok_draft.py (flip_video)",
        },
        {
            "id": "effect_collage",
            "name": "Effect: collage",
            "available": True,
            "endpoint": "POST /effects/render",
            "description": "2-4 video clips side by side in vertical strips, all playing at once. Output 1080x1920, no audio.",
            "parameters": [
                {"name": "effect", "type": "string", "required": True, "enum": ["collage", "glitch"]},
                {"name": "asset_ids", "type": "array of uuid", "required": True, "description": "2-4 assets for collage."},
                {"name": "params.duration", "type": "number (seconds)", "required": False, "default": 3.0, "range": [1.0, 15.0]},
            ],
            "limits": {"duration_sec": [1.0, 15.0], "output": "1080x1920, no audio"},
            "implemented_in": "app/effects.py (validate_effect_request, execute_effect_render)",
        },
        {
            "id": "effect_glitch",
            "name": "Effect: glitch",
            "available": True,
            "endpoint": "POST /effects/render",
            "description": "One video clip, clean most of the time, brief RGB-split + static-noise bursts.",
            "parameters": [
                {"name": "effect", "type": "string", "required": True, "enum": ["collage", "glitch"]},
                {"name": "asset_ids", "type": "array of uuid", "required": True, "description": "Exactly 1 asset for glitch."},
                {"name": "params.duration", "type": "number (seconds)", "required": False, "default": 5.0, "range": [1.0, 15.0]},
                {"name": "params.intensity", "type": "string", "required": False, "default": "medium", "enum": ["low", "medium", "high"]},
                {"name": "params.burst_every", "type": "number (seconds)", "required": False, "default": 3.0, "range": [1.0, 10.0]},
                {"name": "params.burst_len", "type": "number (seconds)", "required": False, "default": 0.5, "range": [0.2, 1.0]},
            ],
            "limits": {"duration_sec": [1.0, 15.0], "output": "1080x1920, no audio"},
            "implemented_in": "app/effects.py (validate_effect_request, execute_effect_render)",
        },
        {
            "id": "prompt_edit",
            "name": "Prompt-to-Edit reel (analyze + render)",
            "available": True,
            "endpoint": "POST /prompt-edit/render",
            "description": "Turn dropped photos and videos plus a structured edit plan into a 1080x1920 reel. POST /prompt-edit/analyze returns duration, size, fps, audio, and JPEG keyframes (runs in the request). POST /prompt-edit/render enqueues a prompt_edit job; the worker renders full-bleed or glass-card scenes, a color grade, overlays, transitions, optional music and an outro. Poll GET /jobs/<id>, download GET /renders/<id>/file.",
            "parameters": [
                {"name": "assets", "type": "array", "required": True, "description": "POST /prompt-edit/analyze: [{asset_id, url?, asset_url?, filename?, media_type?}]. A uuid asset_id is read from library storage; otherwise the remote file is downloaded. Send the address as url or asset_url (url wins when both are set)."},
                {"name": "plan", "type": "object", "required": True, "description": "POST /prompt-edit/render: {title, aspect_ratio, width, height, fps, bpm, grade, music, scenes, outro}. See app/prompt_edit.py."},
            ],
            "limits": {"scenes_max": 12, "scene_sec": [0.4, 20.0], "total_sec": 90.0, "output": "1080x1920, 30fps, yuv420p, h264 + aac 48kHz"},
            "implemented_in": "app/prompt_edit.py (validate_render_request, analyze_assets, execute_prompt_edit)",
        },
        {
            "id": "photo_motion_zoom",
            "name": "Photo-motion zoom (Ken Burns, fixed)",
            "available": True,
            "endpoint": "POST /projects/<id>/render",
            "description": "Turn 3-6 still photos into a 9:16 video with a fixed slow push-in (zoompan to max 1.3x). The zoom factor, direction and speed are NOT parameters — the push-in is baked into the render.",
            "parameters": [
                {"name": "photos", "type": "3-6 image assets", "required": True, "description": "One zoompan segment per photo, 30fps, 1080x1920."},
            ],
            "limits": {"photos": [3, 6], "zoom_max": 1.3, "output": "1080x1920, 30fps"},
            "implemented_in": "app/adapters.py (VideoAdapter.photo_motion_multi)",
        },
    ],
    "unavailable": [
        {
            "id": "speed_change",
            "name": "Speed change",
            "available": False,
            "reason": "No user-facing speed control. atempo exists only inside the voice dub to fit synthesized segments into their windows.",
        },
        {
            "id": "crop_standalone",
            "name": "Standalone crop",
            "available": False,
            "reason": "No standalone crop endpoint. Centre-crop to cover only runs inside /clip (720x1280 shorts) and the collage effect strips.",
        },
    ],
    "global_limits": {
        "video_max_sec": 120.0,
        "audio_max_bytes": 104857600,
        "note": "All edit jobs are enqueue-only: POST returns a job_id, the worker renders, poll GET /jobs, download via GET /renders/<id>/file. Nothing renders inside a request handler.",
    },
}


def get_edit_options():
    """Return a deep copy of the audited editor-options payload."""
    return copy.deepcopy(EDIT_OPTIONS)


class EditInfoError(RuntimeError):
    """An expected edit-info failure (bad request or unprobbable file)."""


def _uuid_str(value):
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, AttributeError, TypeError):
        return None


def validate_video_info_request(query):
    """Validate GET /edit/video-info query params (a parse_qs dict).

    Exactly one of video_render_id / video_asset_id is required.
    Returns a cleaned dict. Raises ValueError on anything malformed.
    Ownership and existence are checked by the resolver, not here.
    """
    video_render_id = _uuid_str((query.get("video_render_id") or [None])[0])
    video_asset_id = _uuid_str((query.get("video_asset_id") or [None])[0])
    if bool(video_render_id) == bool(video_asset_id):
        raise ValueError("exactly one of video_render_id or "
                         "video_asset_id is required")
    if video_render_id:
        return {"video_render_id": video_render_id}
    return {"video_asset_id": video_asset_id}


def resolve_video_source(conn, storage, user_id, cleaned):
    """Resolve a video render or asset the user owns to a local path.

    Mirrors POST /merge's ownership checks exactly: renders must belong
    to the token user; assets must be video_clip/finished_video and
    active. Returns (kind, id, local_path). Raises EditInfoError with
    the same message strings /merge uses.
    """
    from app import step6 as s6

    user_id = str(user_id)
    with conn.cursor() as cur:
        s6.set_user_context(cur, user_id, False)
        if cleaned.get("video_render_id"):
            cur.execute("SELECT file_path FROM renders WHERE id=%s AND user_id=%s",
                        (cleaned["video_render_id"], user_id))
            row = cur.fetchone()
            if not row:
                raise EditInfoError("video render not found for this user")
            path_rel = row[0]
            if not path_rel:
                raise EditInfoError("video render has no file to probe")
            kind, vid = "render", cleaned["video_render_id"]
        else:
            row = s6._check_asset_owner(cur, cleaned["video_asset_id"], user_id)
            if not row:
                raise EditInfoError("video asset not found or not owned")
            if row[2] not in ("video_clip", "finished_video"):
                raise EditInfoError(
                    f"video info needs a video_clip or finished_video source asset, "
                    f"got kind={row[2]}")
            if row[7] != "active":
                raise EditInfoError(f"video asset is not active (status={row[7]})")
            path_rel = row[8]
            kind, vid = "asset", cleaned["video_asset_id"]
    conn.rollback()
    local_path = storage.get_path(path_rel)
    if not os.path.exists(local_path):
        raise EditInfoError("video file not found on backend storage")
    return kind, vid, local_path


def video_info_for_path(kind, vid, local_path, ffprobe="ffprobe"):
    """Probe one local video file and return its info dict.

    Uses dub.probe_video_info (the single stream-level probe). Raises
    EditInfoError when ffprobe cannot read the file.
    """
    info = dub.probe_video_info(local_path, ffprobe=ffprobe)
    if info is None:
        raise EditInfoError("could not probe video file")
    return {
        "id": vid,
        "kind": kind,
        "duration_sec": info["duration_sec"],
        "width": info["width"],
        "height": info["height"],
        "fps": info["fps"],
        "video_codec": info["video_codec"],
        "has_audio": info["has_audio"],
        "audio_codec": info["audio_codec"],
        "format": info["format"],
        "file_size_bytes": os.path.getsize(local_path),
    }
