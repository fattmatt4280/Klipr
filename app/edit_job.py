"""Server-side edit job: POST /edit renders one edit spec with FFmpeg.

The chat interface (via MCP tools in Lovable) sends an edit spec and
this job renders it — one ffmpeg pass, in the worker, never in the
request handler (same enqueue-only rule as /swap, /clip, /merge).
The result is a new finished_video asset + render row, downloadable
via GET /renders/<render_id>/file. The source video is never touched.

Edit spec (POST /edit JSON body):
  video_render_id (uuid) — exactly one of this or video_asset_id
  video_asset_id  (uuid) — a video_clip or finished_video asset, active
  ops (array, >= 1) — applied in canonical order regardless of list
    order: trim -> zoom -> text/captions -> music. At most one trim,
    one zoom, one captions and one music op; multiple text ops allowed.
    {"op": "trim", "start": 2.0, "end": 8.5}
      Cut one time range. start >= 0, end > start; end must be within
      the probed video duration (checked by the worker).
    {"op": "zoom", "factor": 1.5, "focus_x": 0.5, "focus_y": 0.4}
      Static zoom into a point (factor 1.0-2.0, focus 0-1 each, centre
      default). Or animated push: {"op": "zoom", "from_factor": 1.0,
      "to_factor": 1.5, ...} — linear push over the (trimmed) clip.
      Implemented as scale + crop with time expressions; video is
      re-encoded (libx264, yuv420p, crf 23).
    {"op": "text", "text": "SALE", "font_size": 64, "color": "#FFFFFF",
     "x": "center", "y": "bottom", "start": 0, "end": 5, "box": false}
      drawtext overlay. x/y are "left"/"center"/"right" (or 0-1
      fraction) and "top"/"center"/"bottom" (or 0-1 fraction). start/end
      are optional (default: whole clip). Font is the bundled Anton
      (app/fonts/Anton-Regular.ttf) with DejaVuSans fallback.
    {"op": "captions", "segments": [{"start": 0, "end": 2, "text": "hi"}],
     "font_size": 48, "color": "#FFFFFF", "x": "center", "y": "bottom",
     "box": true}
      Burn-in captions: one drawtext per segment (max 50 segments),
      each shown only between its start/end.
    {"op": "music", "music_asset_id": "<uuid>", "volume": 0.3}
      Mix a supplied music track under the video: the music asset must
      be an active 'audio' asset (upload via POST /assets, activate
      first). Volume 0.05-1.0, default 0.3. The track loops to cover
      the video. NOTE: there is no music library on the server — the
      caller supplies the track. Original audio stays at full volume
      under the mix (unlike merge mix, which ducks it).

Limits (same parity as /merge): video <= 120s, audio file <= 100MB.
Formats are whatever ffmpeg can read — probed, not extension-checked.
Free: $0, local ffmpeg only.
"""
import hashlib
import json
import os
import re
import tempfile
import uuid

from app import dub

MAX_VIDEO_SEC = 120.0  # same cap as swap source clips / merge
MAX_AUDIO_BYTES = 100 * 1024 * 1024  # same cap as merge audio
MAX_CAPTION_SEGMENTS = 50
MAX_TEXT_LEN = 200
MIN_FONT_SIZE = 16
MAX_FONT_SIZE = 200
MIN_ZOOM = 1.0
MAX_ZOOM = 2.0
MIN_MUSIC_VOLUME = 0.05
MAX_MUSIC_VOLUME = 1.0

EDIT_OPS = ("trim", "zoom", "text", "captions", "music")
_X_PRESETS = ("left", "center", "right")
_Y_PRESETS = ("top", "center", "bottom")
_HEX_COLOR = re.compile(r"^#?[0-9a-fA-F]{6}$")


class EditError(RuntimeError):
    """An expected edit failure (bad request or failed ffmpeg stage)."""


def _uuid_str(value):
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, AttributeError, TypeError):
        return None


def _num(value, name):
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number")


def _pos(value, name, presets):
    if isinstance(value, str):
        if value not in presets:
            raise ValueError(f"{name} must be one of {', '.join(presets)} or a 0-1 fraction")
        return value
    v = _num(value, name)
    if not (0.0 <= v <= 1.0):
        raise ValueError(f"{name} must be 0-1 when given as a fraction")
    return v


def _clean_text(text, name, max_len=MAX_TEXT_LEN):
    if not isinstance(text, str) or not text.strip():
        raise ValueError(f"{name} must be a non-empty string")
    if "\n" in text or "\r" in text:
        raise ValueError(f"{name} must be a single line (no newlines)")
    if len(text) > max_len:
        raise ValueError(f"{name} must be <= {max_len} characters")
    return text


def _clean_color(color):
    """Validate a color and return its canonical form: #RRGGBB.

    The stored job spec keeps the canonical '#' form. The worker
    re-validates the stored spec, so the stored form must pass this
    same check — converting to ffmpeg's 0x form here broke that
    round-trip (the worker rejected the server's own stored value).
    The 0x conversion happens only at filter-build time, in
    _ffmpeg_color()."""
    if not isinstance(color, str) or not _HEX_COLOR.match(color):
        raise ValueError("color must be a #RRGGBB hex string")
    return "#" + color.lstrip("#").upper()


def _ffmpeg_color(color):
    """Canonical #RRGGBB -> ffmpeg 0xRRGGBB for drawtext fontcolor.
    Defensive about a stray 0x prefix so a non-canonical value can
    never produce a doubled 0x0x prefix."""
    hexpart = color.upper().lstrip("#")
    if hexpart.startswith("0X"):
        hexpart = hexpart[2:]
    return "0x" + hexpart


def _clean_time_range(start, end, name="op"):
    s = _num(start, f"{name}.start")
    e = _num(end, f"{name}.end")
    if s < 0:
        raise ValueError(f"{name}.start must be >= 0")
    if e <= s:
        raise ValueError(f"{name}.end must be > start")
    return s, e


def validate_edit_request(body):
    """Validate a POST /edit body. Returns a cleaned dict:
    {"video_render_id"|"video_asset_id", "ops": [...]}.
    Raises ValueError on anything malformed. Ownership and existence
    are checked by the handler/worker, not here.
    """
    if not isinstance(body, dict):
        raise ValueError("request body must be a JSON object")
    video_render_id = _uuid_str(body.get("video_render_id"))
    video_asset_id = _uuid_str(body.get("video_asset_id"))
    if bool(video_render_id) == bool(video_asset_id):
        raise ValueError("exactly one of video_render_id or "
                         "video_asset_id is required")
    ops = body.get("ops")
    if not isinstance(ops, list) or not ops:
        raise ValueError("ops must be a non-empty list")
    seen_single = set()
    cleaned_ops = []
    for i, op in enumerate(ops):
        if not isinstance(op, dict):
            raise ValueError(f"ops[{i}] must be an object")
        kind = op.get("op")
        if kind not in EDIT_OPS:
            raise ValueError(f"ops[{i}].op must be one of {', '.join(EDIT_OPS)}, got {kind!r}")
        if kind in ("trim", "zoom", "captions", "music"):
            if kind in seen_single:
                raise ValueError(f"at most one {kind} op per edit job")
            seen_single.add(kind)
        if kind == "trim":
            if "start" not in op or "end" not in op:
                raise ValueError(f"ops[{i}] trim needs start and end")
            s, e = _clean_time_range(op["start"], op["end"], f"ops[{i}]")
            cleaned_ops.append({"op": "trim", "start": s, "end": e})
        elif kind == "zoom":
            fx = _pos(op.get("focus_x", 0.5), f"ops[{i}].focus_x", _X_PRESETS)
            fy = _pos(op.get("focus_y", 0.5), f"ops[{i}].focus_y", _Y_PRESETS)
            # focus presets are not meaningful here — only fractions;
            # a preset string is rejected by _pos via the preset list
            # only when it is not a known preset, so map presets to
            # fractions explicitly.
            if isinstance(fx, str):
                fx = {"left": 0.0, "center": 0.5, "right": 1.0}[fx]
            if isinstance(fy, str):
                fy = {"top": 0.0, "center": 0.5, "bottom": 1.0}[fy]
            if "factor" in op:
                z = _num(op["factor"], f"ops[{i}].factor")
                if not (MIN_ZOOM <= z <= MAX_ZOOM):
                    raise ValueError(f"ops[{i}].factor must be {MIN_ZOOM}-{MAX_ZOOM}")
                cleaned_ops.append({"op": "zoom", "factor": z,
                                    "focus_x": fx, "focus_y": fy})
            else:
                if "from_factor" not in op or "to_factor" not in op:
                    raise ValueError(f"ops[{i}] zoom needs factor or from_factor + to_factor")
                z1 = _num(op["from_factor"], f"ops[{i}].from_factor")
                z2 = _num(op["to_factor"], f"ops[{i}].to_factor")
                for z in (z1, z2):
                    if not (MIN_ZOOM <= z <= MAX_ZOOM):
                        raise ValueError(f"ops[{i}] zoom factors must be {MIN_ZOOM}-{MAX_ZOOM}")
                cleaned_ops.append({"op": "zoom", "from_factor": z1, "to_factor": z2,
                                    "focus_x": fx, "focus_y": fy})
        elif kind == "text":
            text = _clean_text(op.get("text"), f"ops[{i}].text")
            size = _num(op.get("font_size", 48), f"ops[{i}].font_size")
            if not (MIN_FONT_SIZE <= size <= MAX_FONT_SIZE):
                raise ValueError(f"ops[{i}].font_size must be {MIN_FONT_SIZE}-{MAX_FONT_SIZE}")
            color = _clean_color(op.get("color", "#FFFFFF"))
            x = _pos(op.get("x", "center"), f"ops[{i}].x", _X_PRESETS)
            y = _pos(op.get("y", "bottom"), f"ops[{i}].y", _Y_PRESETS)
            box = op.get("box", False)
            if not isinstance(box, bool):
                raise ValueError(f"ops[{i}].box must be a boolean when given")
            cleaned = {"op": "text", "text": text, "font_size": size,
                       "color": color, "x": x, "y": y, "box": box}
            if "start" in op or "end" in op:
                if "start" not in op or "end" not in op:
                    raise ValueError(f"ops[{i}] text needs both start and end when timed")
                s, e = _clean_time_range(op["start"], op["end"], f"ops[{i}]")
                cleaned["start"] = s
                cleaned["end"] = e
            cleaned_ops.append(cleaned)
        elif kind == "captions":
            segs = op.get("segments")
            if not isinstance(segs, list) or not segs:
                raise ValueError(f"ops[{i}].segments must be a non-empty list")
            if len(segs) > MAX_CAPTION_SEGMENTS:
                raise ValueError(f"ops[{i}] at most {MAX_CAPTION_SEGMENTS} caption segments")
            cleaned_segs = []
            for j, seg in enumerate(segs):
                if not isinstance(seg, dict):
                    raise ValueError(f"ops[{i}].segments[{j}] must be an object")
                if "start" not in seg or "end" not in seg or "text" not in seg:
                    raise ValueError(f"ops[{i}].segments[{j}] needs start, end and text")
                s, e = _clean_time_range(seg["start"], seg["end"], f"ops[{i}].segments[{j}]")
                cleaned_segs.append({"start": s, "end": e,
                                     "text": _clean_text(seg["text"], f"ops[{i}].segments[{j}].text")})
            size = _num(op.get("font_size", 48), f"ops[{i}].font_size")
            if not (MIN_FONT_SIZE <= size <= MAX_FONT_SIZE):
                raise ValueError(f"ops[{i}].font_size must be {MIN_FONT_SIZE}-{MAX_FONT_SIZE}")
            color = _clean_color(op.get("color", "#FFFFFF"))
            x = _pos(op.get("x", "center"), f"ops[{i}].x", _X_PRESETS)
            y = _pos(op.get("y", "bottom"), f"ops[{i}].y", _Y_PRESETS)
            box = op.get("box", True)
            if not isinstance(box, bool):
                raise ValueError(f"ops[{i}].box must be a boolean when given")
            cleaned_ops.append({"op": "captions", "segments": cleaned_segs,
                                "font_size": size, "color": color,
                                "x": x, "y": y, "box": box})
        elif kind == "music":
            mid = _uuid_str(op.get("music_asset_id"))
            if not mid:
                raise ValueError(f"ops[{i}].music_asset_id is required")
            vol = _num(op.get("volume", 0.3), f"ops[{i}].volume")
            if not (MIN_MUSIC_VOLUME <= vol <= MAX_MUSIC_VOLUME):
                raise ValueError(f"ops[{i}].volume must be {MIN_MUSIC_VOLUME}-{MAX_MUSIC_VOLUME}")
            cleaned_ops.append({"op": "music", "music_asset_id": mid, "volume": vol})
    cleaned = {"ops": cleaned_ops}
    if video_render_id:
        cleaned["video_render_id"] = video_render_id
    else:
        cleaned["video_asset_id"] = video_asset_id
    return cleaned


def build_edit_blueprint():
    """Synthesized blueprint for the one-project-per-edit row (asset-
    sourced path; a render-sourced edit reuses the source render's
    project, dub-style). Duration is unknown at enqueue time — the
    worker probes it — so length is 0; the render row and the job
    result carry the real duration_sec."""
    return {
        "hook_type": "edit",
        "first_frame": "",
        "shot_list": [{"role": "clip", "duration": 0}],
        "length": 0,
        "cta": "",
        "music": "",
        "recipe_name": "edit",
    }


def fontfile():
    """Font for drawtext: the bundled Anton first, DejaVuSans fallback.
    Raises EditError when neither exists (text/captions cannot render).
    """
    bundled = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "fonts", "Anton-Regular.ttf")
    if os.path.exists(bundled):
        return bundled
    dejavu = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    if os.path.exists(dejavu):
        return dejavu
    raise EditError("no font available for text/captions")


def _escape_drawtext(text):
    """Escape a drawtext text value: backslash, colon, percent, comma
    and single-quote are special inside a drawtext filter argument."""
    return (text.replace("\\", "\\\\").replace(":", "\\:")
                .replace("%", "\\%").replace(",", "\\,")
                .replace("'", "\\'"))


def _pos_expr(value, axis, dim):
    """Map a validated x/y (preset or 0-1 fraction) to a drawtext
    expression. dim is 'w'/'h'; text size is text_w/text_h."""
    if isinstance(value, (int, float)):
        return f"{value:.3f}*({dim}-text_{'w' if axis == 'x' else 'h'})"
    if axis == "x":
        return {"left": "20", "center": f"({dim}-text_w)/2",
                "right": f"{dim}-text_w-20"}[value]
    return {"top": "20", "center": f"({dim}-text_h)/2",
            "bottom": f"{dim}-text_h-20"}[value]


def _drawtext_filter(text, font_size, color, x, y, box, font, start=None, end=None):
    """One drawtext filter string. color is the canonical #RRGGBB
    from the validated spec; ffmpeg wants 0xRRGGBB here."""
    parts = [f"fontfile={font}",
             f"text='{_escape_drawtext(text)}'",
             f"fontsize={int(font_size)}",
             f"fontcolor={_ffmpeg_color(color)}",
             f"x={_pos_expr(x, 'x', 'w')}",
             f"y={_pos_expr(y, 'y', 'h')}"]
    if box:
        parts += ["box=1", "boxcolor=black@0.5", "boxborderw=10"]
    if start is not None and end is not None:
        parts.append(f"enable='between(t,{start:.3f},{end:.3f})'")
    return "drawtext=" + ":".join(parts)


def build_edit_filter(ops, width, height, target_duration, has_audio, font):
    """Build the ffmpeg filter graph for one edit job.

    Returns (filter_complex, video_map, audio_map, needs_reencode).
    Video ops chain in canonical order (trim -> zoom -> text/captions);
    audio ops chain (trim -> music). When no video op is present the
    video stream is copied; when no audio op is present the audio
    stream is copied (or omitted when the source has none).
    """
    trim = next((o for o in ops if o["op"] == "trim"), None)
    zoom = next((o for o in ops if o["op"] == "zoom"), None)
    texts = [o for o in ops if o["op"] == "text"]
    caps = next((o for o in ops if o["op"] == "captions"), None)
    music = next((o for o in ops if o["op"] == "music"), None)

    video_filters = []
    if trim:
        video_filters.append(
            f"trim=start={trim['start']:.3f}:end={trim['end']:.3f},setpts=PTS-STARTPTS")
    if zoom:
        fx, fy = zoom["focus_x"], zoom["focus_y"]
        if "factor" in zoom:
            z = zoom["factor"]
            video_filters.append(
                f"scale={width * z:.0f}:{height * z:.0f},"
                f"crop={width}:{height}:"
                f"x='(in_w-{width})*{fx:.3f}':y='(in_h-{height})*{fy:.3f}'")
        else:
            z1, z2 = zoom["from_factor"], zoom["to_factor"]
            # eval=frame: the scale size varies with t, so it must be
            # re-evaluated per frame (the default init mode rejects
            # frame variables like t).
            video_filters.append(
                f"scale=eval=frame:w='{width}*({z1:.3f}+({z2:.3f}-{z1:.3f})*t/{target_duration:.3f})':"
                f"h='{height}*({z1:.3f}+({z2:.3f}-{z1:.3f})*t/{target_duration:.3f})',"
                f"crop={width}:{height}:"
                f"x='(in_w-{width})*{fx:.3f}':y='(in_h-{height})*{fy:.3f}'")
    for t in texts:
        video_filters.append(_drawtext_filter(
            t["text"], t["font_size"], t["color"], t["x"], t["y"], t["box"],
            font, t.get("start"), t.get("end")))
    if caps:
        for seg in caps["segments"]:
            video_filters.append(_drawtext_filter(
                seg["text"], caps["font_size"], caps["color"], caps["x"],
                caps["y"], caps["box"], font, seg["start"], seg["end"]))
    if video_filters:
        # yuv420p needs even dimensions; the crop already returns the
        # source size, but guard odd sources with a no-op even scale.
        video_filters.append("scale=trunc(iw/2)*2:trunc(ih/2)*2")
        video_chain = ",".join(video_filters)
    else:
        video_chain = None

    audio_filters = []
    if trim:
        audio_filters.append(
            f"atrim=0:{target_duration:.3f},asetpts=PTS-STARTPTS")
    audio_chain = None
    if music:
        # Music loops to cover the video; original stays full volume.
        if has_audio:
            base = ",".join(audio_filters) if audio_filters else "anull"
            audio_chain = (
                f"[0:a]{base}[a];"
                f"[1:a]volume={music['volume']:.2f}[m];"
                f"[a][m]amix=inputs=2:normalize=0:duration=first,"
                f"atrim=0:{target_duration:.3f}[aout]")
        else:
            audio_chain = (
                f"[1:a]volume={music['volume']:.2f},"
                f"atrim=0:{target_duration:.3f}[aout]")
    elif audio_filters:
        audio_chain = f"[0:a]{','.join(audio_filters)}[aout]"

    if video_chain is not None and audio_chain is not None:
        filt = f"[0:v]{video_chain}[vout];{audio_chain}"
        return filt, "[vout]", "[aout]", True
    if video_chain is not None:
        filt = f"[0:v]{video_chain}[vout]"
        return filt, "[vout]", ("0:a" if has_audio else None), True
    if audio_chain is not None:
        return audio_chain, "0:v", "[aout]", False
    # No ops affect any stream — unreachable after validation (ops is
    # non-empty), but stay total: copy both streams.
    return None, "0:v", ("0:a" if has_audio else None), False


def execute_edit(conn, storage, user_id, payload, job_id=None):
    """Worker-side execution of one edit job. Re-validates everything
    server-side, probes the video, builds one ffmpeg filter graph for
    the whole spec, renders, and stores the MP4 + render row exactly
    like the merge does. Returns the render dict for the job result.
    Raises on any failure; the worker marks the job failed and no
    partial render row is left behind (DB writes happen once, after
    ffmpeg).
    """
    from app import step6 as s6

    user_id = str(user_id)
    cleaned = validate_edit_request(payload)
    project_id = str(payload.get("project_id") or "")
    if not project_id:
        raise EditError("edit job missing project_id")
    brand_id = str(payload.get("brand_id") or "")
    if not brand_id:
        raise EditError("edit job missing brand_id")
    ops = cleaned["ops"]
    music_op = next((o for o in ops if o["op"] == "music"), None)

    with conn.cursor() as cur:
        s6.set_user_context(cur, user_id, False)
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
                raise EditError("video render not found for this user")
            project_id, brand_id = str(row[0]), str(row[1])
            video_asset_id = str(row[2]) if row[2] else None
            aspect_ratio = row[3] or "9:16"
            video_path_rel = row[4]
            if not video_path_rel:
                raise EditError("video render has no file to edit")
        else:
            row = s6._check_asset_owner(cur, cleaned["video_asset_id"], user_id)
            if not row:
                raise EditError("video asset not found or not owned")
            if row[2] not in ("video_clip", "finished_video"):
                raise EditError(f"edit needs a video_clip or finished_video source asset, got kind={row[2]}")
            if row[7] != "active":
                raise EditError(f"video asset is not active (status={row[7]})")
            video_asset_id = str(row[0])
            video_path_rel = row[8]
        music_path_rel = None
        if music_op:
            row = s6._check_asset_owner(cur, music_op["music_asset_id"], user_id)
            if not row:
                raise EditError("music asset not found or not owned")
            if row[2] != "audio":
                raise EditError(f"edit music needs an audio asset, got kind={row[2]}")
            if row[7] != "active":
                raise EditError(f"music asset is not active (status={row[7]}) — activate it via POST /assets/<id>/activate first")
            music_path_rel = row[8]
    conn.rollback()

    video_path = storage.get_path(video_path_rel)
    if not os.path.exists(video_path):
        raise EditError("video file not found on backend storage")
    info = dub.probe_video_info(video_path)
    if info is None or not info["duration_sec"]:
        raise EditError("could not probe video duration")
    duration = info["duration_sec"]
    if duration > MAX_VIDEO_SEC:
        raise EditError(f"video is {duration:.0f}s, "
                        f"edit limit is {MAX_VIDEO_SEC:.0f}s")
    width, height = info["width"], info["height"]
    if not width or not height:
        raise EditError("could not probe video dimensions")
    has_audio = bool(info["has_audio"])

    music_path = None
    if music_op:
        music_path = storage.get_path(music_path_rel)
        if not os.path.exists(music_path):
            raise EditError("music file not found on backend storage")
        if os.path.getsize(music_path) > MAX_AUDIO_BYTES:
            raise EditError(f"music file is {os.path.getsize(music_path)} bytes, "
                            f"edit limit is {MAX_AUDIO_BYTES} bytes")
        if not dub.probe_has_audio(music_path):
            raise EditError("music asset has no audio stream")

    trim = next((o for o in ops if o["op"] == "trim"), None)
    target_duration = duration
    if trim:
        if trim["end"] > duration:
            raise EditError(f"trim end {trim['end']:.1f}s is past the video duration {duration:.1f}s")
        target_duration = trim["end"] - trim["start"]
    font = fontfile() if any(o["op"] in ("text", "captions") for o in ops) else None
    filt, vmap, amap, reencode = build_edit_filter(
        ops, width, height, target_duration, has_audio, font)

    render_id = str(uuid.uuid4())
    with tempfile.TemporaryDirectory() as tmp:
        out_filename = f"edit-{uuid.uuid4().hex[:8]}.mp4"
        out_tmp = os.path.join(tmp, out_filename)
        cmd = ["ffmpeg", "-y", "-v", "error", "-i", video_path]
        if music_path:
            cmd += ["-stream_loop", "-1", "-i", music_path]
        if filt is not None:
            cmd += ["-filter_complex", filt]
        cmd += ["-map", vmap]
        if amap is not None:
            cmd += ["-map", amap]
        cmd += ["-c:v", "libx264" if reencode else "copy",
                "-pix_fmt", "yuv420p",
                "-c:a", "aac" if (filt is not None and amap == "[aout]") else "copy",
                "-map_metadata", "-1",
                "-metadata", "comment=AI-generated",
                "-t", f"{target_duration:.3f}",
                "-movflags", "+faststart", out_tmp]
        res = dub._run(cmd, timeout=600)
        if res.returncode != 0 or not os.path.exists(out_tmp):
            raise EditError(f"edit render failed: {(res.stderr or '').strip()[:300]}")
        with open(out_tmp, "rb") as f:
            out_hash = hashlib.sha256(f.read()).hexdigest()
        rel_path = storage.put(user_id, brand_id, "finished_video",
                               out_filename, out_tmp)
    out_duration = dub.probe_duration(storage.get_path(rel_path)) or target_duration
    with conn.cursor() as cur:
        s6.set_user_context(cur, user_id, False)
        cur.execute("""INSERT INTO assets (user_id, brand_id, type, storage_path, kind, category,
                       source_origin, production_method, hash_sha256, mime, status,
                       generator_provider, generator_model)
                       VALUES (%s,%s,'finished_video',%s,'finished_video','finished_video',NULL,'assembled',%s,'video/mp4','active',%s,%s)
                       RETURNING id""",
                    (user_id, brand_id, rel_path, out_hash,
                     "ffmpeg", "edit"))
        finished_asset_id = str(cur.fetchone()[0])
        cur.execute("""INSERT INTO renders (id, user_id, project_id, brand_id, asset_id,
                       origin_composition, aspect_ratio, file_path, time_to_render_sec)
                       VALUES (%s,%s,%s,%s,%s,%s::jsonb,%s,%s,%s) RETURNING id""",
                    (render_id, user_id, project_id, brand_id, finished_asset_id,
                     json.dumps({"edit_of": cleaned.get("video_render_id") or cleaned.get("video_asset_id"),
                                 "ops": ops,
                                 "music_asset_id": music_op["music_asset_id"] if music_op else None}),
                     aspect_ratio, rel_path, 0))
        if video_asset_id:
            cur.execute("""INSERT INTO asset_relationships (user_id, brand_id, source_asset_id,
                           target_asset_id, relationship_type)
                           VALUES (%s,%s,%s,%s,'version_of')""",
                        (user_id, brand_id, finished_asset_id, video_asset_id))
    conn.commit()
    return {"render_id": render_id, "project_id": project_id,
            "asset_id": finished_asset_id, "file_path": rel_path,
            "duration_sec": round(out_duration, 2),
            "video_render_id": cleaned.get("video_render_id"),
            "video_asset_id": cleaned.get("video_asset_id"),
            "ops": ops}
