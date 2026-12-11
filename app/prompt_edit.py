"""Prompt-to-Edit: analyze raw clips, then render a reel from a plan.

The Director LLM lives in the app. This module is the server side:

- POST /prompt-edit/analyze inspects each dropped photo or video
  (library asset, or a direct https URL in `url` or `asset_url`) and
  returns duration, size, fps, audio presence, and a few small JPEG
  keyframes a vision model can look at. `url` wins when both are sent.
- POST /prompt-edit/render accepts the structured edit plan and
  enqueues a `prompt_edit` job. The worker (never the request handler)
  renders 1080x1920 H.264 + AAC with FFmpeg and stores a finished_video
  the same way /edit and /merge do. Poll GET /jobs/<id>; download
  GET /renders/<id>/file.

Schema validation is the same style as app/edit_job.py: plain functions
that raise ValueError. No new dependencies.

Plan (POST /prompt-edit/render body is {"plan": { ... }}):

  title: string
  aspect_ratio: "9:16" (only; default)
  width: 1080, height: 1920, fps: 30 (only these values in v1)
  bpm: number, default 90 (sets the fade-in length: half a beat)
  grade: {
    preset: moody_dark | warm_cinematic | clean_ugc | high_contrast | none,
    contrast, saturation, brightness, vignette, film_grain
  }
  music: { url?, volume (default 0.85), beat_drop_sec? } or omitted
  scenes: [{
    id, asset_id, asset_url?, media_type: video|image,
    trim_start (default 0), duration,
    layout: full_bleed | glass_card_blur_bg (default full_bleed),
    ken_burns: zoom_in | zoom_out | pan_left | pan_right | none,
    transition_in: cut | fade | flash | whoosh_zoom (default cut),
    overlay_text?, overlay_subtext?,
    overlay_position: top | center | bottom (default bottom),
    mute_original_audio: bool (default false)
  }]
  outro?: { enabled, title, subtitle?, duration }

Ken Burns (zoompan) runs on images. Video scenes are trimmed, filled,
and graded; a ken_burns value on a video is accepted and ignored.
glass_card_blur_bg is a blurred, dimmed full-frame background with a
crisp card of the source centered on it (for landscape clips).
Overlay text sits clear of the TikTok/Reels top and bottom chrome.
"""
import base64
import hashlib
import ipaddress
import json
import os
import socket
import subprocess
import tempfile
import urllib.error
import urllib.request
import uuid
from urllib.parse import urlparse

from app import dub

# Output locked to a 9:16 reel. Other sizes are rejected so every
# filter below can assume even 1080x1920 / 30fps.
OUTPUT_WIDTH = 1080
OUTPUT_HEIGHT = 1920
OUTPUT_FPS = 30
DEFAULT_BPM = 90.0

MAX_ANALYZE_ASSETS = 12
MAX_SCENES = 12
MIN_SCENE_SEC = 0.4
MAX_SCENE_SEC = 20.0
MAX_TOTAL_SEC = 90.0
MAX_SOURCE_SEC = 180.0
MAX_OUTRO_SEC = 6.0
MIN_OUTRO_SEC = 0.5
MAX_DOWNLOAD_BYTES = 100 * 1024 * 1024
MAX_TEXT_LEN = 80
MAX_SUBTEXT_LEN = 100
MAX_TITLE_LEN = 80
KEYFRAME_MAX_WIDTH = 384

ASPECT_RATIOS = ("9:16",)
LAYOUTS = ("full_bleed", "glass_card_blur_bg")
KEN_BURNS = ("zoom_in", "zoom_out", "pan_left", "pan_right", "none")
TRANSITIONS = ("cut", "fade", "flash", "whoosh_zoom")
OVERLAY_POSITIONS = ("top", "center", "bottom")
MEDIA_TYPES = ("video", "image")
GRADE_PRESETS = ("moody_dark", "warm_cinematic", "clean_ugc", "high_contrast", "none")

IMAGE_ASSET_KINDS = ("photo", "reference_image")
VIDEO_ASSET_KINDS = ("video_clip", "finished_video", "reference_video")
USABLE_STATUSES = ("active", "quarantined")

# Preset numbers are the grade when the caller omits a field.
# contrast / saturation / brightness map straight onto ffmpeg eq.
_GRADE_BASE = {
    "none": {"contrast": 1.0, "saturation": 1.0, "brightness": 0.0,
             "vignette": False, "film_grain": 0.0},
    "moody_dark": {"contrast": 1.18, "saturation": 0.72, "brightness": -0.08,
                   "vignette": True, "film_grain": 0.18},
    "warm_cinematic": {"contrast": 1.08, "saturation": 1.12, "brightness": 0.02,
                       "vignette": True, "film_grain": 0.08},
    "clean_ugc": {"contrast": 1.05, "saturation": 1.06, "brightness": 0.03,
                  "vignette": False, "film_grain": 0.0},
    "high_contrast": {"contrast": 1.35, "saturation": 1.05, "brightness": 0.0,
                      "vignette": True, "film_grain": 0.05},
}

_TITLE_PX = 68
_SUB_PX = 36
# Vertical slots sit under the top chrome (~15%) and above the
# bottom like/caption bar (the lower ~25% of a 1920-tall frame).
_OVERLAY_Y = {
    "top": ("h*0.15", "h*0.15+78"),
    "center": ("(h/2)-70", "(h/2)+16"),
    "bottom": ("h*0.68", "h*0.68+78"),
}

SCENE_TIMEOUT_SEC = 180
CONCAT_TIMEOUT_SEC = 300
_URL_SUFFIXES = (".mp4", ".mov", ".webm", ".mkv", ".m4v",
                 ".jpg", ".jpeg", ".png", ".webp",
                 ".mp3", ".m4a", ".wav", ".aac", ".ogg")


class PromptEditError(RuntimeError):
    """An expected analyze/render failure (missing file, bad media, ffmpeg)."""


def _uuid_str(value):
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, AttributeError, TypeError):
        return None


def _num(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    return float(value)


def _clean_text(text, name, max_len):
    if not isinstance(text, str) or not text.strip():
        raise ValueError(f"{name} must be a non-empty string")
    if "\n" in text or "\r" in text or "\x00" in text:
        raise ValueError(f"{name} must be a single line")
    text = text.strip()
    if len(text) > max_len:
        raise ValueError(f"{name} must be <= {max_len} characters")
    return text


def _optional_text(value, name, max_len):
    if value is None or value == "":
        return None
    return _clean_text(value, name, max_len)


def _exact(value, name, expected):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be {expected}")
    if float(value) != float(expected):
        raise ValueError(f"{name} must be {expected}")
    return expected


def _host_blocked(host):
    host = (host or "").strip().lower().rstrip(".")
    if not host:
        return True
    if host in ("localhost", "metadata.google.internal") or host.endswith(".localhost") or host.endswith(".local"):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return (ip.is_private or ip.is_loopback or ip.is_link_local
            or ip.is_multicast or ip.is_reserved or ip.is_unspecified)


def validate_remote_url(url, resolve=False):
    """Accept an http(s) URL with a public host. Raises ValueError.

    resolve=True also refuses a hostname that DNS-resolves to a
    private, loopback, or link-local address (download time).
    Schema checks pass resolve=False so they do not need the network.
    """
    if not isinstance(url, str) or not url.strip():
        raise ValueError("url is required")
    if len(url) > 2000:
        raise ValueError("url is too long")
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        raise ValueError("url must be http or https")
    if parsed.username or parsed.password:
        raise ValueError("url must not include credentials")
    host = parsed.hostname
    if not host:
        raise ValueError("url must include a host")
    if _host_blocked(host):
        raise ValueError("url host is not allowed")
    if resolve:
        try:
            infos = socket.getaddrinfo(host, None)
        except socket.gaierror:
            raise ValueError("url host could not be resolved")
        for info in infos:
            ip = info[4][0]
            if _host_blocked(ip):
                raise ValueError("url host is not allowed")
    return url.strip()


def escape_drawtext(text):
    """Make overlay text safe inside a drawtext text='...' argument.

    The apostrophe would end the quoted string, so it becomes a
    typographic apostrophe. Backslash, colon, and comma are filtergraph
    separators and are escaped. Percent is left literal: the filter
    sets expansion=none, so drawtext does not treat % as a template.
    """
    text = text.replace("'", "\u2019")
    return (text.replace("\\", "\\\\")
                .replace(":", "\\:")
                .replace(",", "\\,"))


def _escape_filter_path(path):
    return (path.replace("\\", "\\\\").replace(":", "\\:")
                .replace("'", "\\'").replace(",", "\\,"))


def fontfile():
    """Bundled Anton, then DejaVu Sans. Raises if neither is installed."""
    bundled = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "fonts", "Anton-Regular.ttf")
    if os.path.exists(bundled):
        return bundled
    dejavu = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    if os.path.exists(dejavu):
        return dejavu
    raise PromptEditError("no font available for overlay text")


def _font_px(base, text):
    n = len(text or "")
    if n > 48:
        return max(28, int(base * 0.62))
    if n > 28:
        return max(32, int(base * 0.78))
    return base


def drawtext_filter(text, font, size, x_expr, y_expr):
    """One drawtext filter. expansion=none keeps % and timestamps literal."""
    return (
        f"drawtext=fontfile={_escape_filter_path(font)}:"
        f"text='{escape_drawtext(text)}':expansion=none:"
        f"fontsize={int(size)}:fontcolor=white:"
        f"shadowcolor=black@0.80:shadowx=3:shadowy=3:"
        f"box=1:boxcolor=black@0.45:boxborderw=16:"
        f"x={x_expr}:y={y_expr}"
    )


def overlay_filters(scene, font):
    """drawtext filters for a scene's title and subtext, or []."""
    title = scene.get("overlay_text")
    sub = scene.get("overlay_subtext")
    if not title and not sub:
        return []
    pos = scene.get("overlay_position") or "bottom"
    y_title, y_sub = _OVERLAY_Y[pos]
    parts = []
    # A lone subtext uses the title slot so it doesn't sit in the HUD.
    if title and sub:
        parts.append(drawtext_filter(title, font, _font_px(_TITLE_PX, title),
                                     "(w-text_w)/2", y_title))
        parts.append(drawtext_filter(sub, font, _font_px(_SUB_PX, sub),
                                     "(w-text_w)/2", y_sub))
    else:
        only = title or sub
        size = _TITLE_PX if title else _SUB_PX
        parts.append(drawtext_filter(only, font, _font_px(size, only),
                                     "(w-text_w)/2", y_title))
    return parts


def resolve_grade(raw):
    """Fill a grade from its preset, then apply any explicit overrides."""
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValueError("grade must be an object")
    preset = raw.get("preset", "none")
    if preset not in GRADE_PRESETS:
        raise ValueError(
            f"grade.preset must be one of {', '.join(GRADE_PRESETS)}")
    grade = dict(_GRADE_BASE[preset])
    grade["preset"] = preset
    ranges = (("contrast", 0.5, 2.0), ("saturation", 0.0, 3.0),
              ("brightness", -1.0, 1.0), ("film_grain", 0.0, 1.0))
    for key, lo, hi in ranges:
        if key not in raw or raw[key] is None:
            continue
        value = _num(raw[key], f"grade.{key}")
        if not (lo <= value <= hi):
            raise ValueError(f"grade.{key} must be {lo}-{hi}")
        grade[key] = value
    if "vignette" in raw and raw["vignette"] is not None:
        if not isinstance(raw["vignette"], bool):
            raise ValueError("grade.vignette must be a boolean")
        grade["vignette"] = raw["vignette"]
    return grade


def grade_filter(grade):
    """ffmpeg filters for one resolved grade (eq, warmth, vignette, grain)."""
    parts = [
        "eq=contrast={contrast:.3f}:saturation={saturation:.3f}:brightness={brightness:.3f}".format(**grade)
    ]
    if grade.get("preset") == "warm_cinematic":
        parts.append("colorbalance=rs=0.06:gs=0.02:bs=-0.08")
    if grade.get("vignette"):
        parts.append("vignette=PI/5")
    grain = float(grade.get("film_grain") or 0)
    if grain > 0:
        alls = max(1, min(40, int(round(grain * 20))))
        parts.append(f"noise=alls={alls}:allf=t+u")
    return ",".join(parts)


def transition_seconds(kind, bpm):
    """Fade length tracks half a beat. Flash and whoosh stay fixed."""
    if kind == "fade":
        return max(0.20, min(0.50, 30.0 / float(bpm)))
    if kind == "flash":
        return 0.16
    if kind == "whoosh_zoom":
        return 0.40
    return 0.0


def transition_filter(kind, width, height, bpm):
    """Visual in-point for a scene, or None for a hard cut."""
    if kind == "fade":
        return f"fade=t=in:st=0:d={transition_seconds(kind, bpm):.3f}:color=black"
    if kind == "flash":
        return f"fade=t=in:st=0:d={transition_seconds(kind, bpm):.3f}:color=white"
    if kind == "whoosh_zoom":
        seconds = transition_seconds(kind, bpm)
        return (
            "scale=eval=frame:"
            f"w='trunc({width}*(1.22-0.22*min(t/{seconds:.3f},1))/2)*2':"
            f"h='trunc({height}*(1.22-0.22*min(t/{seconds:.3f},1))/2)*2',"
            f"crop={width}:{height}:(in_w-{width})/2:(in_h-{height})/2"
        )
    return None


def card_size(width, height):
    """Even card box: 86% of the frame width, 62% of the height."""
    cw = int(width * 0.86) // 2 * 2
    ch = int(height * 0.62) // 2 * 2
    return max(cw, 2), max(ch, 2)


def ken_burns_filter(mode, frames, out_w, out_h, fps):
    """zoompan for a still. None when mode is none. frames is the hold count."""
    if mode in (None, "none"):
        return None
    n = max(int(frames), 1)
    if mode == "zoom_in":
        z, x, y = f"1+0.15*on/{n}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    elif mode == "zoom_out":
        z, x, y = f"1.15-0.15*on/{n}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    elif mode == "pan_left":
        z, x, y = "1.12", f"(iw-iw/zoom)*(1-on/{n})", "ih/2-(ih/zoom/2)"
    elif mode == "pan_right":
        z, x, y = "1.12", f"(iw-iw/zoom)*(on/{n})", "ih/2-(ih/zoom/2)"
    else:
        raise ValueError(f"unknown ken_burns {mode}")
    return (
        f"scale=2048:-2,zoompan=z='{z}':x='{x}':y='{y}':"
        f"d={n}:s={out_w}x{out_h}:fps={fps}"
    )


def _full_bleed(width, height):
    return (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},setsar=1"
    )


def build_scene_graph(scene, grade, width, height, fps, has_audio, font, bpm=DEFAULT_BPM):
    """filter_complex for one scene, plus whether an anullsrc input is required.

    Returns (filter_complex, needs_silence). The graph reads [0:v] and
    either [0:a] or [1:a], and labels [v] and [a].
    """
    dur = float(scene["duration"])
    trim = float(scene["trim_start"])
    layout = scene["layout"]
    is_image = scene["media_type"] == "image"
    # zoompan is for stills. Video keeps its own motion.
    burns = scene["ken_burns"] if is_image else "none"
    frames = max(1, int(round(dur * fps)))
    cw, ch = card_size(width, height)
    if (scene.get("overlay_text") or scene.get("overlay_subtext")) and not font:
        raise PromptEditError("no font available for overlay text")

    head = []
    if not is_image:
        head.append(f"trim=start={trim:.3f}:duration={dur:.3f},setpts=PTS-STARTPTS")

    if layout == "glass_card_blur_bg":
        bg = (
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},boxblur=18:2,"
            f"eq=brightness=-0.220:saturation=0.850,setsar=1"
        )
        if burns != "none":
            fg = ken_burns_filter(burns, frames, cw, ch, fps)
        else:
            fg = f"scale={cw}:{ch}:force_original_aspect_ratio=decrease"
        # trim (when present) has to be comma-joined onto split; an image
        # has no trim and split is the first filter.
        lead = "[0:v]" + (",".join(head) + "," if head else "")
        video_prefix = (
            f"{lead}split=2[bg][fg];"
            f"[bg]{bg}[bg];"
            f"[fg]{fg}[fg];"
            "[bg][fg]overlay=(W-w)/2:(H-h)/2"
        )
    else:
        if burns != "none":
            body = ken_burns_filter(burns, frames, width, height, fps)
        else:
            body = _full_bleed(width, height)
        chain = head + [body]
        video_prefix = "[0:v]" + ",".join(chain)

    tail = [grade_filter(grade)]
    # Whoosh scales the picture; text is drawn after it so the type stays put.
    # Fade / flash run after the type so the words fade in with the picture.
    if scene["transition_in"] == "whoosh_zoom":
        tail.append(transition_filter("whoosh_zoom", width, height, bpm))
    if font and (scene.get("overlay_text") or scene.get("overlay_subtext")):
        tail.extend(overlay_filters(scene, font))
    if scene["transition_in"] in ("fade", "flash"):
        tail.append(transition_filter(scene["transition_in"], width, height, bpm))
    tail.append(f"fps={fps},format=yuv420p,setsar=1,setpts=PTS-STARTPTS")
    video = video_prefix + "," + ",".join(p for p in tail if p) + "[v]"

    if (not is_image) and has_audio and not scene["mute_original_audio"]:
        audio = (
            f"[0:a]atrim=start={trim:.3f}:duration={dur:.3f},asetpts=PTS-STARTPTS,"
            f"aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"apad=whole_dur={dur:.3f},atrim=0:{dur:.3f}[a]"
        )
        needs_silence = False
    else:
        audio = (
            f"[1:a]atrim=0:{dur:.3f},asetpts=PTS-STARTPTS,"
            f"aformat=sample_fmts=fltp:channel_layouts=stereo[a]"
        )
        needs_silence = True
    return video + ";" + audio, needs_silence


def build_scene_argv(scene, grade, src, out_path, width, height, fps,
                     has_audio, font, bpm=DEFAULT_BPM, ffmpeg="ffmpeg"):
    """Full ffmpeg argv for one scene. Pure: does not run anything."""
    graph, needs_silence = build_scene_graph(
        scene, grade, width, height, fps, has_audio, font, bpm=bpm)
    cmd = [ffmpeg, "-y", "-v", "error"]
    if scene["media_type"] == "image":
        cmd += ["-loop", "1", "-framerate", str(fps), "-i", src]
    else:
        cmd += ["-i", src]
    if needs_silence:
        cmd += ["-f", "lavfi", "-i",
                "anullsrc=channel_layout=stereo:sample_rate=48000"]
    cmd += ["-filter_complex", graph, "-map", "[v]", "-map", "[a]",
            "-t", f"{float(scene['duration']):.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "-r", str(fps),
            "-c:a", "aac", "-ar", "48000", "-ac", "2",
            out_path]
    return cmd


def build_outro_argv(outro, out_path, width, height, fps, font, ffmpeg="ffmpeg"):
    """Dark end card with the outro title (and optional subtitle)."""
    dur = float(outro["duration"])
    title_y, sub_y = _OVERLAY_Y["center"]
    texts = [drawtext_filter(outro["title"], font, _font_px(_TITLE_PX, outro["title"]),
                             "(w-text_w)/2", title_y)]
    if outro.get("subtitle"):
        texts.append(drawtext_filter(
            outro["subtitle"], font, _font_px(_SUB_PX, outro["subtitle"]),
            "(w-text_w)/2", sub_y))
    texts.append("fade=t=in:st=0:d=0.300:color=black")
    texts.append(f"fps={fps},format=yuv420p,setsar=1")
    return [
        ffmpeg, "-y", "-v", "error",
        "-f", "lavfi", "-i",
        f"color=c=0x101014:s={width}x{height}:r={fps}:d={dur:.3f}",
        "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
        "-vf", ",".join(texts),
        "-map", "0:v", "-map", "1:a",
        "-t", f"{dur:.3f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-r", str(fps),
        "-c:a", "aac", "-ar", "48000", "-ac", "2",
        "-shortest", out_path,
    ]


def build_concat_graph(count, music, total_dur):
    """Normalize SAR / fps / audio, concat, then optionally mix music.

    Returns (filter_complex, video_map, audio_map).
    """
    if count < 1:
        raise ValueError("concat needs at least one clip")
    parts = []
    pairs = []
    for i in range(count):
        parts.append(f"[{i}:v]setsar=1,format=yuv420p,fps=30,setpts=PTS-STARTPTS[v{i}]")
        parts.append(
            f"[{i}:a]aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"aresample=48000,asetpts=PTS-STARTPTS[a{i}]")
        pairs.append(f"[v{i}][a{i}]")
    parts.append(f"{''.join(pairs)}concat=n={count}:v=1:a=1[v][a]")
    if not music:
        return ";".join(parts), "[v]", "[a]"
    vol = float(music["volume"])
    beat = music.get("beat_drop_sec")
    if beat is None:
        vol_filter = f"volume={vol:.3f}"
    else:
        quiet = vol * 0.35
        vol_filter = (
            f"volume='if(lt(t,{float(beat):.3f}),{quiet:.3f},{vol:.3f})':eval=frame"
        )
    parts.append(
        f"[{count}:a]{vol_filter},atrim=0:{float(total_dur):.3f},asetpts=PTS-STARTPTS[m]")
    parts.append("[a][m]amix=inputs=2:duration=first:normalize=0:dropout_transition=0[aout]")
    return ";".join(parts), "[v]", "[aout]"


def build_concat_argv(paths, out_path, music_path, music, total_dur, ffmpeg="ffmpeg"):
    """Full ffmpeg argv that concatenates scene files and mixes music."""
    graph, vmap, amap = build_concat_graph(len(paths), music if music_path else None, total_dur)
    cmd = [ffmpeg, "-y", "-v", "error"]
    for path in paths:
        cmd += ["-i", path]
    if music_path:
        cmd += ["-stream_loop", "-1", "-i", music_path]
    cmd += ["-filter_complex", graph, "-map", vmap, "-map", amap,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "-r", str(OUTPUT_FPS),
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart",
            "-t", f"{float(total_dur):.3f}", out_path]
    return cmd


def plan_duration(plan):
    total = sum(float(s["duration"]) for s in plan["scenes"])
    if plan.get("outro"):
        total += float(plan["outro"]["duration"])
    return total


def _validate_scene(scene, index):
    if not isinstance(scene, dict):
        raise ValueError(f"scenes[{index}] must be an object")
    prefix = f"scenes[{index}]"
    sid = scene.get("id")
    if not isinstance(sid, str) or not sid.strip() or len(sid) > 64 or "\n" in sid:
        raise ValueError(f"{prefix}.id must be a short non-empty string")
    asset_id = scene.get("asset_id")
    if not isinstance(asset_id, str) or not asset_id.strip() or len(asset_id) > 200:
        raise ValueError(f"{prefix}.asset_id is required")
    asset_id = asset_id.strip()
    asset_url = scene.get("asset_url")
    if asset_url is not None and asset_url != "":
        asset_url = validate_remote_url(asset_url, resolve=False)
    else:
        asset_url = None
    if not _uuid_str(asset_id) and not asset_url:
        raise ValueError(f"{prefix} needs a server asset_id or an asset_url")
    media_type = scene.get("media_type")
    if media_type not in MEDIA_TYPES:
        raise ValueError(f"{prefix}.media_type must be video or image")
    trim = _num(scene.get("trim_start", 0), f"{prefix}.trim_start")
    if trim < 0:
        raise ValueError(f"{prefix}.trim_start must be >= 0")
    duration = _num(scene.get("duration"), f"{prefix}.duration")
    if not (MIN_SCENE_SEC <= duration <= MAX_SCENE_SEC):
        raise ValueError(
            f"{prefix}.duration must be {MIN_SCENE_SEC}-{MAX_SCENE_SEC}s")
    layout = scene.get("layout", "full_bleed")
    if layout not in LAYOUTS:
        raise ValueError(f"{prefix}.layout must be one of {', '.join(LAYOUTS)}")
    burns = scene.get("ken_burns", "none")
    if burns not in KEN_BURNS:
        raise ValueError(f"{prefix}.ken_burns must be one of {', '.join(KEN_BURNS)}")
    transition = scene.get("transition_in", "cut")
    if transition not in TRANSITIONS:
        raise ValueError(
            f"{prefix}.transition_in must be one of {', '.join(TRANSITIONS)}")
    position = scene.get("overlay_position", "bottom")
    if position not in OVERLAY_POSITIONS:
        raise ValueError(
            f"{prefix}.overlay_position must be one of {', '.join(OVERLAY_POSITIONS)}")
    mute = scene.get("mute_original_audio", False)
    if not isinstance(mute, bool):
        raise ValueError(f"{prefix}.mute_original_audio must be a boolean")
    return {
        "id": sid.strip(),
        "asset_id": asset_id,
        "asset_url": asset_url,
        "media_type": media_type,
        "trim_start": trim,
        "duration": duration,
        "layout": layout,
        "ken_burns": burns,
        "transition_in": transition,
        "overlay_text": _optional_text(scene.get("overlay_text"), f"{prefix}.overlay_text", MAX_TEXT_LEN),
        "overlay_subtext": _optional_text(scene.get("overlay_subtext"), f"{prefix}.overlay_subtext", MAX_SUBTEXT_LEN),
        "overlay_position": position,
        "mute_original_audio": mute,
    }


def _validate_music(raw, total):
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError("music must be an object")
    url = raw.get("url")
    if url is None or url == "":
        return None
    url = validate_remote_url(url, resolve=False)
    volume = _num(raw.get("volume", 0.85), "music.volume")
    if not (0.0 <= volume <= 1.0):
        raise ValueError("music.volume must be 0-1")
    beat = raw.get("beat_drop_sec", None)
    if beat is not None:
        beat = _num(beat, "music.beat_drop_sec")
        if beat < 0:
            raise ValueError("music.beat_drop_sec must be >= 0")
        if beat > total:
            raise ValueError("music.beat_drop_sec is past the end of the reel")
    if volume == 0:
        return None
    return {"url": url, "volume": volume, "beat_drop_sec": beat}


def _validate_outro(raw):
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError("outro must be an object")
    enabled = raw.get("enabled", False)
    if not isinstance(enabled, bool):
        raise ValueError("outro.enabled must be a boolean")
    if not enabled:
        return None
    duration = _num(raw.get("duration", 2.0), "outro.duration")
    if not (MIN_OUTRO_SEC <= duration <= MAX_OUTRO_SEC):
        raise ValueError(f"outro.duration must be {MIN_OUTRO_SEC}-{MAX_OUTRO_SEC}s")
    return {
        "enabled": True,
        "title": _clean_text(raw.get("title"), "outro.title", MAX_TITLE_LEN),
        "subtitle": _optional_text(raw.get("subtitle"), "outro.subtitle", MAX_SUBTEXT_LEN),
        "duration": duration,
    }


def validate_render_request(body):
    """Validate {"plan": {...}}. Returns the cleaned plan.

    Raises ValueError. Safe to run twice: a cleaned plan validates
    back to the same numbers (the worker re-validates the stored job).
    """
    if not isinstance(body, dict):
        raise ValueError("request body must be a JSON object")
    plan = body.get("plan", body if "scenes" in body else None)
    # The worker payload is {plan, project_id, brand_id}. Only `plan` is the spec.
    # A bare plan (already unwrapped) is accepted so filter tests can pass one.
    if "scenes" in body and "plan" not in body:
        plan = body
    if not isinstance(plan, dict):
        raise ValueError("plan must be an object")
    title = _clean_text(plan.get("title"), "title", MAX_TITLE_LEN)
    aspect = plan.get("aspect_ratio", "9:16")
    if aspect not in ASPECT_RATIOS:
        raise ValueError('aspect_ratio must be "9:16"')
    width = _exact(plan.get("width", OUTPUT_WIDTH), "width", OUTPUT_WIDTH)
    height = _exact(plan.get("height", OUTPUT_HEIGHT), "height", OUTPUT_HEIGHT)
    fps = _exact(plan.get("fps", OUTPUT_FPS), "fps", OUTPUT_FPS)
    bpm = _num(plan.get("bpm", DEFAULT_BPM), "bpm")
    if not (40.0 <= bpm <= 240.0):
        raise ValueError("bpm must be 40-240")
    scenes = plan.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise ValueError("scenes must be a non-empty list")
    if len(scenes) > MAX_SCENES:
        raise ValueError(f"at most {MAX_SCENES} scenes")
    cleaned_scenes = [_validate_scene(s, i) for i, s in enumerate(scenes)]
    ids = [s["id"] for s in cleaned_scenes]
    if len(ids) != len(set(ids)):
        raise ValueError("scene id values must be unique")
    outro = _validate_outro(plan.get("outro"))
    total = sum(s["duration"] for s in cleaned_scenes)
    if outro:
        total += outro["duration"]
    if total > MAX_TOTAL_SEC:
        raise ValueError(f"reel is {total:.1f}s, limit is {MAX_TOTAL_SEC:.0f}s")
    music = _validate_music(plan.get("music"), total)
    return {
        "title": title,
        "aspect_ratio": aspect,
        "width": width,
        "height": height,
        "fps": fps,
        "bpm": bpm,
        "grade": resolve_grade(plan.get("grade")),
        "music": music,
        "scenes": cleaned_scenes,
        "outro": outro,
    }


def _analyze_media_url(asset):
    """Remote URL for one analyze item. `url` wins; `asset_url` is the fallback.

    The Dajavue app sends `asset_url`. Empty strings count as absent.
    Returns the raw string, or None when neither field is set.
    """
    for key in ("url", "asset_url"):
        value = asset.get(key) if isinstance(asset, dict) else None
        if isinstance(value, str) and value.strip():
            return value.strip()
        if value not in (None, ""):
            return value
    return None


def validate_analyze_request(body):
    """Validate POST /prompt-edit/analyze. Returns {"assets": [...]}."""
    if not isinstance(body, dict):
        raise ValueError("request body must be a JSON object")
    assets = body.get("assets")
    if not isinstance(assets, list) or not assets:
        raise ValueError("assets must be a non-empty list")
    if len(assets) > MAX_ANALYZE_ASSETS:
        raise ValueError(f"at most {MAX_ANALYZE_ASSETS} assets")
    cleaned = []
    for i, asset in enumerate(assets):
        if not isinstance(asset, dict):
            raise ValueError(f"assets[{i}] must be an object")
        asset_id = asset.get("asset_id")
        if not isinstance(asset_id, str) or not asset_id.strip() or len(asset_id) > 200:
            raise ValueError(f"assets[{i}].asset_id is required")
        raw_url = _analyze_media_url(asset)
        if raw_url is not None:
            url = validate_remote_url(raw_url, resolve=False)
        else:
            url = None
        if not _uuid_str(asset_id) and not url:
            raise ValueError(f"assets[{i}] needs a server asset_id or a url")
        media_type = asset.get("media_type")
        if media_type is not None and media_type not in MEDIA_TYPES:
            raise ValueError(f"assets[{i}].media_type must be video or image")
        filename = asset.get("filename")
        if filename is not None and (not isinstance(filename, str) or len(filename) > 200):
            raise ValueError(f"assets[{i}].filename must be a short string")
        cleaned.append({
            "asset_id": asset_id.strip(),
            "url": url,
            "filename": filename,
            "media_type": media_type,
        })
    return {"assets": cleaned}


def build_prompt_edit_blueprint(plan):
    """Synthesized project blueprint (one project per render)."""
    return {
        "hook_type": "prompt_edit",
        "first_frame": plan["scenes"][0]["asset_id"],
        "shot_list": [{"role": "scene", "duration": s["duration"]} for s in plan["scenes"]],
        "length": round(plan_duration(plan), 3),
        "cta": (plan.get("outro") or {}).get("title") or "",
        "music": (plan.get("music") or {}).get("url") or "",
        "recipe_name": "prompt_edit",
    }


def _run(cmd, timeout):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise PromptEditError("ffmpeg timed out")


def probe_media(path, ffprobe="ffprobe"):
    """ffprobe a local file. None when the file is missing or unreadable."""
    if not path or not os.path.exists(path):
        return None
    res = _run([ffprobe, "-v", "error", "-show_streams", "-show_format",
                "-of", "json", path], timeout=30)
    if res.returncode != 0:
        return None
    try:
        data = json.loads(res.stdout or "{}")
    except (TypeError, ValueError):
        return None
    streams = data.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not video:
        return None
    fps = None
    raw = video.get("avg_frame_rate") or video.get("r_frame_rate") or ""
    try:
        num, den = str(raw).split("/", 1)
        if float(den):
            fps = float(num) / float(den)
    except (ValueError, ZeroDivisionError):
        fps = None
    fmt = data.get("format") or {}
    duration = None
    for candidate in (fmt.get("duration"), video.get("duration")):
        try:
            duration = float(candidate)
            break
        except (TypeError, ValueError):
            continue
    nb = video.get("nb_frames")
    try:
        nb_frames = int(nb) if nb not in (None, "N/A") else None
    except (TypeError, ValueError):
        nb_frames = None
    try:
        width = int(video.get("width")) if video.get("width") else None
        height = int(video.get("height")) if video.get("height") else None
    except (TypeError, ValueError):
        width = height = None
    return {
        "duration_sec": duration,
        "width": width,
        "height": height,
        "fps": fps,
        "has_audio": audio is not None,
        "video_codec": video.get("codec_name"),
        "format": fmt.get("format_name"),
        "nb_frames": nb_frames,
    }


def _is_still_image(info):
    codec = (info.get("video_codec") or "").lower()
    fmt = (info.get("format") or "").lower()
    nb = info.get("nb_frames")
    dur = info.get("duration_sec") or 0
    if any(token in fmt for token in ("png", "image2", "jpeg_pipe", "webp_pipe", "bmp_pipe")):
        return True
    if codec in ("png", "mjpeg", "bmp", "webp", "gif", "tiff") and (nb in (None, 1) or dur < 0.15):
        return True
    return False


def _keyframe_times(media_type, duration):
    if media_type != "video" or not duration:
        return [0.0]
    d = float(duration)
    last = max(d - 0.05, 0.0)
    return [min(d * p, last) for p in (0.15, 0.50, 0.85)]


def _jpeg_data_url(path, timestamp, ffmpeg):
    fd, dest = tempfile.mkstemp(suffix=".jpg")
    os.close(fd)
    try:
        cmd = [ffmpeg, "-y", "-v", "error", "-ss", f"{float(timestamp):.3f}",
               "-i", path, "-frames:v", "1",
               "-vf", f"scale=min({KEYFRAME_MAX_WIDTH}\\,iw):-2",
               "-q:v", "6", dest]
        res = _run(cmd, timeout=30)
        if res.returncode != 0 or not os.path.exists(dest) or os.path.getsize(dest) == 0:
            raise PromptEditError("could not extract a preview frame")
        with open(dest, "rb") as f:
            encoded = base64.b64encode(f.read()).decode("ascii")
        return f"data:image/jpeg;base64,{encoded}"
    finally:
        try:
            os.remove(dest)
        except OSError:
            pass


def analyze_file(path, asset_id, hinted=None, ffmpeg="ffmpeg", ffprobe="ffprobe"):
    """Probe one local file and return the analyze record. Raises PromptEditError."""
    info = probe_media(path, ffprobe=ffprobe)
    if not info or not info.get("width") or not info.get("height"):
        raise PromptEditError("could not read this file (missing or corrupt)")
    if info.get("duration_sec") and info["duration_sec"] > MAX_SOURCE_SEC:
        raise PromptEditError(
            f"clip is {info['duration_sec']:.0f}s, limit is {MAX_SOURCE_SEC:.0f}s")
    still = _is_still_image(info)
    if hinted == "image" and not still and (info.get("duration_sec") or 0) > 0.15:
        # The caller asked for an image and the file is a real video.
        # Report the truth so the model does not treat a clip as a photo.
        still = False
    media_type = "image" if still else "video"
    if media_type == "image":
        record = {
            "asset_id": asset_id,
            "media_type": "image",
            "duration_sec": None,
            "width": info["width"],
            "height": info["height"],
            "fps": None,
            "has_audio": False,
        }
        times = _keyframe_times("image", None)
    else:
        duration = info.get("duration_sec")
        if not duration:
            raise PromptEditError("could not read the video duration")
        fps = info.get("fps")
        record = {
            "asset_id": asset_id,
            "media_type": "video",
            "duration_sec": round(float(duration), 3),
            "width": info["width"],
            "height": info["height"],
            "fps": round(float(fps), 3) if fps else None,
            "has_audio": bool(info.get("has_audio")),
        }
        times = _keyframe_times("video", duration)
    record["keyframes"] = [_jpeg_data_url(path, t, ffmpeg) for t in times]
    return record


def lookup_library_assets(conn, user_id, asset_ids):
    """Map uuid -> asset row for this user. Archived rows are skipped.

    Read-only: the transaction is rolled back before returning.
    """
    from app import step6 as s6
    found = {}
    try:
        with conn.cursor() as cur:
            s6.set_user_context(cur, user_id, False)
            for aid in asset_ids:
                uid = _uuid_str(aid)
                if not uid or uid in found:
                    continue
                row = s6._check_asset_owner(cur, uid, user_id)
                if row and row[7] != "archived":
                    found[str(row[0])] = row
    finally:
        try:
            conn.rollback()
        except Exception:
            pass
    return found


def _unlink(path):
    try:
        if path and os.path.exists(path):
            os.remove(path)
    except OSError:
        pass


def _download_name(url, ctype):
    ext = ""
    c = (ctype or "").split(";")[0].strip().lower()
    ext = {
        "video/mp4": ".mp4", "video/quicktime": ".mov", "video/webm": ".webm",
        "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp",
        "audio/mpeg": ".mp3", "audio/mp4": ".m4a", "audio/wav": ".wav",
        "audio/aac": ".aac",
    }.get(c, "")
    if not ext:
        suffix = os.path.splitext(urlparse(url).path)[1].lower()
        if suffix in _URL_SUFFIXES:
            ext = ".jpg" if suffix == ".jpeg" else suffix
        else:
            ext = ".bin"
    return f"dl-{uuid.uuid4().hex[:10]}{ext}"


def _ctype_ok(ctype):
    c = (ctype or "").split(";")[0].strip().lower()
    if not c:
        return True
    if c in ("application/octet-stream", "binary/octet-stream", "application/binary"):
        return True
    return c.startswith(("video/", "image/", "audio/"))


class _CheckedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_remote_url(newurl, resolve=True)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download_to(url, dest_dir, max_bytes=MAX_DOWNLOAD_BYTES, timeout=120):
    """Download a remote media file into dest_dir. Raises PromptEditError."""
    validate_remote_url(url, resolve=True)
    opener = urllib.request.build_opener(_CheckedRedirect)
    req = urllib.request.Request(url, headers={"User-Agent": "klipr-prompt-edit"})
    dest = None
    try:
        with opener.open(req, timeout=timeout) as resp:
            ctype = resp.headers.get("Content-Type") if resp.headers else ""
            if not _ctype_ok(ctype):
                raise PromptEditError(f"url is not a media file (Content-Type: {ctype})")
            dest = os.path.join(dest_dir, _download_name(url, ctype))
            total = 0
            with open(dest, "wb") as f:
                while True:
                    block = resp.read(1024 * 1024)
                    if not block:
                        break
                    total += len(block)
                    if total > max_bytes:
                        raise PromptEditError(
                            f"download exceeds the {max_bytes // (1024 * 1024)}MB limit")
                    f.write(block)
    except PromptEditError:
        _unlink(dest)
        raise
    except urllib.error.HTTPError as e:
        _unlink(dest)
        raise PromptEditError(f"download failed: HTTP {e.code}")
    except urllib.error.URLError as e:
        _unlink(dest)
        raise PromptEditError(f"download failed: {e.reason}")
    except ValueError as e:
        _unlink(dest)
        raise PromptEditError(str(e))
    if not dest or not os.path.exists(dest) or os.path.getsize(dest) == 0:
        _unlink(dest)
        raise PromptEditError("download is empty")
    return dest


def _resolve_local(asset_id, url, rows, storage, workdir, download):
    uid = _uuid_str(asset_id)
    row = rows.get(uid) if uid else None
    if row:
        if row[7] not in USABLE_STATUSES:
            raise PromptEditError(f"asset is not available (status={row[7]})")
        path = storage.get_path(row[8])
        if not path or not os.path.exists(path):
            raise PromptEditError("asset file not found on backend storage")
        return path
    if not url:
        raise PromptEditError("asset not found on the server and no url was given")
    return download(url, workdir)


def analyze_assets(conn, storage, user_id, body, download=None,
                   ffmpeg="ffmpeg", ffprobe="ffprobe"):
    """Analyze every asset. One bad file becomes an error on that item.

    Returns {"assets": [record or {asset_id, error}, ...]}.
    """
    cleaned = validate_analyze_request(body)
    download = download or download_to
    rows = lookup_library_assets(conn, user_id, [a["asset_id"] for a in cleaned["assets"]])
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        for asset in cleaned["assets"]:
            aid = asset["asset_id"]
            try:
                # Cleaned items store the chosen remote address on `url`
                # (`url` wins over `asset_url` at validation). Re-read it
                # the same way so a raw asset_url still resolves.
                path = _resolve_local(aid, _analyze_media_url(asset), rows, storage, tmp, download)
                results.append(analyze_file(
                    path, aid, hinted=asset.get("media_type"),
                    ffmpeg=ffmpeg, ffprobe=ffprobe))
            except (PromptEditError, ValueError, OSError) as e:
                results.append({"asset_id": aid, "error": str(e)[:300]})
    return {"assets": results}


def check_scene_assets(conn, user_id, plan):
    """Confirm library assets in the plan belong to this user.

    Returns the owned asset ids to attach to the project. A scene whose
    id is not on the server must carry asset_url (already required for
    non-uuids at validation). Raises PromptEditError.
    """
    from app import step6 as s6
    owned = []
    try:
        with conn.cursor() as cur:
            s6.set_user_context(cur, user_id, False)
            for scene in plan["scenes"]:
                uid = _uuid_str(scene["asset_id"])
                if not uid:
                    continue
                row = s6._check_asset_owner(cur, uid, user_id)
                if not row:
                    if not scene.get("asset_url"):
                        raise PromptEditError(
                            f"asset not found or not owned: {scene['asset_id']}")
                    continue
                if row[7] not in USABLE_STATUSES:
                    raise PromptEditError(
                        f"asset is not available (status={row[7]}): {uid}")
                kinds = IMAGE_ASSET_KINDS if scene["media_type"] == "image" else VIDEO_ASSET_KINDS
                if row[2] not in kinds:
                    raise PromptEditError(
                        f"asset {uid} is kind={row[2]}, scene expects {scene['media_type']}")
                if uid not in owned:
                    owned.append(uid)
    except PromptEditError:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    try:
        conn.rollback()
    except Exception:
        pass
    return owned


def _assert_source_covers(scene, info):
    """Raise PromptEditError when the file cannot cover the scene."""
    if not info or not info.get("width"):
        raise PromptEditError(f"scene {scene['id']}: could not read the source file")
    still = _is_still_image(info)
    detected = "image" if still else "video"
    if detected != scene["media_type"]:
        raise PromptEditError(
            f"scene {scene['id']} is marked {scene['media_type']} but the file is {detected}")
    if scene["media_type"] == "video":
        duration = info.get("duration_sec")
        if not duration:
            raise PromptEditError(f"scene {scene['id']}: could not read the video duration")
        if duration > MAX_SOURCE_SEC:
            raise PromptEditError(
                f"scene {scene['id']}: clip is {duration:.0f}s, limit is {MAX_SOURCE_SEC:.0f}s")
        if scene["trim_start"] >= duration:
            raise PromptEditError(
                f"scene {scene['id']}: trim_start is past the end of the clip")
        available = duration - scene["trim_start"]
        if scene["duration"] > available + 0.05:
            raise PromptEditError(
                f"scene {scene['id']}: asks for {scene['duration']:.2f}s "
                f"from {scene['trim_start']:.2f}s but only {available:.2f}s is left")
    return bool(info.get("has_audio"))


def _needs_font(plan):
    if plan.get("outro"):
        return True
    return any(s.get("overlay_text") or s.get("overlay_subtext") for s in plan["scenes"])


def render_reel(plan, sources, out_path, music_path=None, ffmpeg="ffmpeg", ffprobe="ffprobe"):
    """Render a cleaned plan to out_path. sources maps asset_id -> local path.

    Returns the output duration in seconds. Raises PromptEditError.
    """
    plan = validate_render_request({"plan": plan})
    for scene in plan["scenes"]:
        src = sources.get(scene["asset_id"])
        if not src or not os.path.exists(src):
            raise PromptEditError(f"scene {scene['id']}: source file is missing")
    if plan.get("music"):
        if not music_path or not os.path.exists(music_path):
            raise PromptEditError("music file is missing")
        if os.path.getsize(music_path) > MAX_DOWNLOAD_BYTES:
            raise PromptEditError("music file is over the size limit")
    font = fontfile() if _needs_font(plan) else None
    width, height, fps = plan["width"], plan["height"], int(plan["fps"])
    grade = plan["grade"]
    with tempfile.TemporaryDirectory() as tmp:
        paths = []
        for i, scene in enumerate(plan["scenes"]):
            src = sources[scene["asset_id"]]
            info = probe_media(src, ffprobe=ffprobe)
            has_audio = _assert_source_covers(scene, info)
            scene_out = os.path.join(tmp, f"scene-{i:02d}.mp4")
            cmd = build_scene_argv(scene, grade, src, scene_out, width, height, fps,
                                   has_audio, font, bpm=plan["bpm"], ffmpeg=ffmpeg)
            res = _run(cmd, timeout=SCENE_TIMEOUT_SEC)
            if res.returncode != 0 or not os.path.exists(scene_out):
                detail = (res.stderr or "").strip()[:300]
                raise PromptEditError(f"scene {scene['id']} failed to render: {detail}")
            paths.append(scene_out)
        if plan.get("outro"):
            outro_path = os.path.join(tmp, "outro.mp4")
            cmd = build_outro_argv(plan["outro"], outro_path, width, height, fps, font, ffmpeg=ffmpeg)
            res = _run(cmd, timeout=SCENE_TIMEOUT_SEC)
            if res.returncode != 0 or not os.path.exists(outro_path):
                detail = (res.stderr or "").strip()[:300]
                raise PromptEditError(f"outro failed to render: {detail}")
            paths.append(outro_path)
        total = plan_duration(plan)
        cmd = build_concat_argv(paths, out_path, music_path, plan.get("music"), total, ffmpeg=ffmpeg)
        res = _run(cmd, timeout=CONCAT_TIMEOUT_SEC)
        if res.returncode != 0 or not os.path.exists(out_path) or os.path.getsize(out_path) == 0:
            detail = (res.stderr or "").strip()[:300]
            raise PromptEditError(f"reel concat failed: {detail}")
    probed = dub.probe_duration(out_path, ffprobe=ffprobe)
    return float(probed) if probed else total


def result_urls(render_id, public_base_url):
    download_path = f"/renders/{render_id}/file"
    base = (public_base_url or "").rstrip("/")
    url = f"{base}{download_path}" if base else download_path
    return download_path, url


def execute_prompt_edit(conn, storage, user_id, payload, job_id=None,
                        public_base_url=None, download=None, render=None):
    """Worker entry. Re-validates, renders, stores the MP4 + render row.

    `render` and `download` are injectable for tests. The default render
    is render_reel (real ffmpeg). DB rows are written only after ffmpeg
    succeeds.
    """
    from app import step6 as s6
    if public_base_url is None:
        from app.config import CONFIG
        public_base_url = CONFIG.public_base_url
    download = download or download_to
    render = render or render_reel

    user_id = str(user_id)
    plan = validate_render_request(payload if isinstance(payload, dict) else {})
    project_id = str((payload or {}).get("project_id") or "")
    brand_id = str((payload or {}).get("brand_id") or "")
    if not project_id:
        raise PromptEditError("prompt_edit job missing project_id")
    if not brand_id:
        raise PromptEditError("prompt_edit job missing brand_id")

    rows = lookup_library_assets(conn, user_id, [s["asset_id"] for s in plan["scenes"]])
    for scene in plan["scenes"]:
        uid = _uuid_str(scene["asset_id"])
        row = rows.get(uid) if uid else None
        if not row:
            continue
        if row[7] not in USABLE_STATUSES:
            raise PromptEditError(f"asset is not available (status={row[7]})")
        kinds = IMAGE_ASSET_KINDS if scene["media_type"] == "image" else VIDEO_ASSET_KINDS
        if row[2] not in kinds:
            raise PromptEditError(
                f"asset {uid} is kind={row[2]}, scene expects {scene['media_type']}")

    render_id = str(uuid.uuid4())
    with tempfile.TemporaryDirectory() as tmp:
        sources = {}
        for scene in plan["scenes"]:
            aid = scene["asset_id"]
            if aid in sources:
                continue
            sources[aid] = _resolve_local(
                aid, scene.get("asset_url"), rows, storage, tmp, download)
        music_path = None
        if plan.get("music"):
            music_path = download(plan["music"]["url"], tmp)
        out_filename = f"prompt-edit-{uuid.uuid4().hex[:8]}.mp4"
        out_tmp = os.path.join(tmp, out_filename)
        rendered = render(plan, sources, out_tmp, music_path=music_path)
        with open(out_tmp, "rb") as f:
            out_hash = hashlib.sha256(f.read()).hexdigest()
        rel_path = storage.put(user_id, brand_id, "finished_video", out_filename, out_tmp)
    out_duration = dub.probe_duration(storage.get_path(rel_path)) or rendered
    owned = []
    for scene in plan["scenes"]:
        uid = _uuid_str(scene["asset_id"])
        if uid and uid in rows and uid not in owned:
            owned.append(uid)
    with conn.cursor() as cur:
        s6.set_user_context(cur, user_id, False)
        cur.execute("""INSERT INTO assets (user_id, brand_id, type, storage_path, kind, category,
                       source_origin, production_method, hash_sha256, mime, status,
                       generator_provider, generator_model)
                       VALUES (%s,%s,'finished_video',%s,'finished_video','finished_video',NULL,'assembled',%s,'video/mp4','active',%s,%s)
                       RETURNING id""",
                    (user_id, brand_id, rel_path, out_hash, "ffmpeg", "prompt_edit"))
        finished_asset_id = str(cur.fetchone()[0])
        cur.execute("""INSERT INTO renders (id, user_id, project_id, brand_id, asset_id,
                       origin_composition, aspect_ratio, file_path, time_to_render_sec)
                       VALUES (%s,%s,%s,%s,%s,%s::jsonb,%s,%s,%s) RETURNING id""",
                    (render_id, user_id, project_id, brand_id, finished_asset_id,
                     json.dumps({"prompt_edit": True, "title": plan["title"],
                                 "scene_ids": [s["id"] for s in plan["scenes"]]}),
                     plan["aspect_ratio"], rel_path, 0))
        for src_id in owned:
            cur.execute("""INSERT INTO asset_relationships (user_id, brand_id, source_asset_id,
                           target_asset_id, relationship_type)
                           VALUES (%s,%s,%s,%s,'version_of')""",
                        (user_id, brand_id, finished_asset_id, src_id))
    conn.commit()
    download_path, url = result_urls(render_id, public_base_url)
    return {
        "render_id": render_id,
        "project_id": project_id,
        "asset_id": finished_asset_id,
        "file_path": rel_path,
        "duration_sec": round(float(out_duration), 2),
        "download_path": download_path,
        "url": url,
        "title": plan["title"],
    }
