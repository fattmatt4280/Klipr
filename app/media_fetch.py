"""Import from link — POST /media/fetch worker logic (v1, own-content only).

Route lives in app/server.py (Step 6, user token only, enqueue only).
This module holds the pure validation + the yt-dlp/ffmpeg download that
the worker runs. Nothing here runs inline in a request handler.

v1 scope (own-content only):
- The request must carry attest_own_content=true. The worker re-checks
  it and re-validates the URL server-side; the route's check is not trusted.
- No cookies, no account login, no age-gated / private content.
  yt-dlp is invoked with --no-cookies and --no-playlist.
  Narrow exception (added 2026-11-30, Matt's call): YouTube is
  bot-checking the VPS IP ("Sign in to confirm you're not a bot")
  even with deno installed, so for YouTube links ONLY, if a readable
  cookies file exists at YTDLP_COOKIES_FILE (default
  /root/klipr/.youtube-cookies.txt), yt-dlp gets --cookies <file>
  instead of --no-cookies. No file -> exactly the old behavior.
  Instagram / TikTok never get the cookies flag. The file's contents
  are never read by this module and never logged — only the boolean
  "cookies used" is logged. The file itself is Matt's to provide
  (exported from his browser, SFTP'd to the VPS, chmod 600).
- YouTube needs deno + an up-to-date yt-dlp, otherwise it 403s.
  IG/TikTok reels work with yt-dlp directly.

Provenance / enum note (read before changing these values):
- db/schema.sql CHECKs allow source_origin ONLY in
  ('authentic','synthetic') and production_method ONLY in
  ('original','enhanced','assembled'). The draft spec's
  source_origin=<host> and production_method='imported_link' would
  violate those CHECKs and fail the insert, so they are NOT used.
  Instead: source_origin='authentic' (a real recording, not synthetic),
  production_method='original', category='source_video', and the real
  host + source URL + uploader are preserved in the asset description
  and in the job payload / CRM log. Do not invent new enum values
  without a schema migration.
- kind is 'audio' for format=audio, 'video_clip' for format=video.
  Both are existing ALLOWED_KINDS values in app/step6.py.
- New assets are stored 'quarantined', exactly like upload_asset:
  the user must activate them via POST /assets/<id>/activate.
  On failure no asset row is left active (and no row at all — the
  insert happens only after a successful download + probe).
"""
import json
import logging
import os
import re
import subprocess
from urllib.parse import urlparse, parse_qs

logger = logging.getLogger(__name__)

MAX_DURATION_SEC = 60
MAX_FILE_BYTES = 100 * 1024 * 1024
YTDLP_TIMEOUT_SEC = 120

# YouTube cookies file for yt-dlp (see module docstring). Env is read
# at call time, not import time, so tests / deploys can override it.
YTDLP_COOKIES_ENV = "YTDLP_COOKIES_FILE"
DEFAULT_YTDLP_COOKIES_FILE = "/root/klipr/.youtube-cookies.txt"

# host -> platform label used for logging / description only.
# NOT the assets.source_origin column (see module docstring).
ALLOWED_HOSTS = {
    "youtube.com": "youtube",
    "www.youtube.com": "youtube",
    "m.youtube.com": "youtube",
    "youtu.be": "youtube",
    "tiktok.com": "tiktok",
    "www.tiktok.com": "tiktok",
    "instagram.com": "instagram",
    "www.instagram.com": "instagram",
}

_REJECTED_QUERY_PARAMS = {"list", "playlist", "playlist_id"}


def validate_media_url(url):
    """Validate a pasted link. Returns (platform, canonical_url).

    Raises ValueError on anything out of v1 scope: wrong host, playlist /
    channel / live / profile URL, missing video id, non-http(s) scheme.
    Single video only — no playlists, channels, live streams, stories.
    """
    if not isinstance(url, str) or not url.strip():
        raise ValueError("url is required")
    url = url.strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("url must start with http:// or https://")
    host = (parsed.hostname or "").lower()
    platform = ALLOWED_HOSTS.get(host)
    if not platform:
        raise ValueError(
            "unsupported host: only youtube.com, youtu.be, tiktok.com and instagram.com links are accepted"
        )
    qs = parse_qs(parsed.query)
    if _REJECTED_QUERY_PARAMS.intersection(qs):
        raise ValueError("playlists are not supported: paste a single video link")
    path = parsed.path or ""
    segments = [s for s in path.split("/") if s]

    if platform == "youtube":
        if segments and segments[0] in ("playlist", "channel", "feed", "results", "live", "@"):
            raise ValueError("only a single YouTube video (watch / shorts / youtu.be) is supported")
        if segments and segments[0] == "shorts":
            if len(segments) < 2:
                raise ValueError("YouTube Shorts link is missing a video id")
        elif host == "youtu.be":
            if len(segments) < 1:
                raise ValueError("youtu.be link is missing a video id")
        else:
            if not qs.get("v", [None])[0]:
                raise ValueError("YouTube link is missing a video id (?v=...)")
        if "/live/" in path or path.rstrip("/").endswith("/live"):
            raise ValueError("live streams are not supported")
    elif platform == "tiktok":
        if segments and segments[0] == "live":
            raise ValueError("live streams are not supported")
        if not (len(segments) >= 3 and segments[1] == "video"):
            raise ValueError("only a single TikTok video link (/@user/video/<id>) is supported")
    elif platform == "instagram":
        if segments and segments[0] in ("live", "explore", "stories"):
            raise ValueError("only a single Instagram reel/post link is supported")
        if not (len(segments) >= 2 and segments[0] in ("reel", "reels", "p", "tv")):
            raise ValueError("only a single Instagram reel/post link (/reel/<id> or /p/<id>) is supported")
    return platform, url


def _youtube_cookie_args(platform):
    """yt-dlp cookie flags for one platform.

    YouTube only, and only when a readable cookies file exists at the
    configured path: ["--cookies", <path>]. Everything else — other
    platforms, missing file, unreadable file — gets ["--no-cookies"].
    The file's contents are never read and never logged; only the
    boolean is logged. Never crashes: any filesystem surprise falls
    back to --no-cookies.
    """
    if platform != "youtube":
        return ["--no-cookies"]
    path = os.environ.get(YTDLP_COOKIES_ENV) or DEFAULT_YTDLP_COOKIES_FILE
    try:
        usable = bool(path) and os.path.isfile(path) and os.access(path, os.R_OK)
    except OSError:
        usable = False
    logger.debug("yt-dlp youtube cookies used: %s", usable)
    if usable:
        return ["--cookies", path]
    return ["--no-cookies"]


def _run(cmd, timeout=YTDLP_TIMEOUT_SEC):
    """Run a subprocess with a timeout. No shell, no cookies, no secrets."""
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def _probe_with_ytdlp(url, ytdlp="yt-dlp"):
    """Metadata probe only (no download). Returns the yt-dlp info dict."""
    platform, _ = validate_media_url(url)
    res = _run([ytdlp, "--dump-json", "--no-playlist", *_youtube_cookie_args(platform),
                "--no-warnings", "--socket-timeout", "30",
                "--skip-download", url])
    if res.returncode != 0:
        raise RuntimeError(f"yt-dlp probe failed: {(res.stderr or res.stdout or '').strip()[:300]}")
    try:
        info = json.loads(res.stdout.strip().splitlines()[0])
    except Exception:
        raise RuntimeError("yt-dlp probe returned unparseable metadata")
    if info.get("is_live"):
        raise ValueError("live streams are not supported")
    duration = info.get("duration")
    if duration is not None and float(duration) > MAX_DURATION_SEC:
        raise ValueError(f"video is {float(duration):.0f}s, v1 limit is {MAX_DURATION_SEC}s")
    return info


def _probe_file(path, ffprobe="ffprobe"):
    """Duration / dimensions of a local file via ffprobe. Returns dict."""
    res = _run([ffprobe, "-v", "error", "-show_entries",
                "format=duration", "-show_entries", "stream=width,height,codec_type",
                "-of", "json", path])
    out = {"duration": None, "width": None, "height": None}
    if res.returncode != 0:
        return out
    try:
        data = json.loads(res.stdout or "{}")
    except Exception:
        return out
    try:
        out["duration"] = float(data.get("format", {}).get("duration"))
    except (TypeError, ValueError):
        pass
    for stream in data.get("streams", []):
        if stream.get("codec_type") == "video":
            out["width"] = stream.get("width")
            out["height"] = stream.get("height")
            break
    return out


def download_and_prepare(url, fmt, workdir, ytdlp="yt-dlp", ffmpeg="ffmpeg", ffprobe="ffprobe"):
    """Download one video and prepare the v1 asset file.

    Returns dict: file_path, mime, width, height, duration, uploader,
    title, platform, source_url. Raises ValueError / RuntimeError on
    any cap violation or tool failure; the caller must not store
    anything in that case.
    """
    if fmt not in ("audio", "video"):
        raise ValueError("format must be 'audio' or 'video'")
    platform, canonical = validate_media_url(url)
    info = _probe_with_ytdlp(canonical, ytdlp=ytdlp)
    uploader = info.get("uploader") or info.get("channel") or info.get("uploader_id")
    title = info.get("title")

    base = os.path.join(workdir, "source")
    if fmt == "audio":
        cmd = [ytdlp, "-f", "ba[ext=m4a]/ba/b", "--extract-audio",
               "--audio-format", "mp3", "--audio-quality", "0",
               "--no-playlist", *_youtube_cookie_args(platform), "--no-warnings",
               "--restrict-filenames", "--max-filesize", "100M",
               "--socket-timeout", "30", "-o", base + ".%(ext)s", canonical]
        ext, mime = "mp3", "audio/mpeg"
    else:
        cmd = [ytdlp, "-f", "bv*[ext=mp4][height<=1080]+ba[ext=m4a]/b[ext=mp4]/b",
               "--remux-video", "mp4",
               "--no-playlist", *_youtube_cookie_args(platform), "--no-warnings",
               "--restrict-filenames", "--max-filesize", "100M",
               "--socket-timeout", "30", "-o", base + ".%(ext)s", canonical]
        ext, mime = "mp4", "video/mp4"
    res = _run(cmd)
    if res.returncode != 0:
        raise RuntimeError(f"yt-dlp download failed: {(res.stderr or res.stdout or '').strip()[:300]}")

    downloaded = os.path.join(workdir, "source." + ext)
    if not os.path.exists(downloaded):
        # yt-dlp may have kept another extension (e.g. audio stayed m4a
        # if the extract step was skipped); find whatever it produced.
        produced = [f for f in os.listdir(workdir) if f.startswith("source.")]
        if not produced:
            raise RuntimeError("yt-dlp finished but produced no file")
        downloaded = os.path.join(workdir, produced[0])
        ext = downloaded.rsplit(".", 1)[-1].lower()

    # Audio must be mp3 for the v1 asset; convert if yt-dlp left another ext.
    if fmt == "audio" and ext != "mp3":
        converted = os.path.join(workdir, "source.mp3")
        res = _run([ffmpeg, "-y", "-i", downloaded, "-vn",
                    "-c:a", "libmp3lame", "-q:a", "2", converted])
        if res.returncode != 0 or not os.path.exists(converted):
            raise RuntimeError(f"ffmpeg audio extraction failed: {(res.stderr or '').strip()[:300]}")
        os.remove(downloaded)
        downloaded, ext, mime = converted, "mp3", "audio/mpeg"

    size = os.path.getsize(downloaded)
    if size > MAX_FILE_BYTES:
        raise ValueError(f"downloaded file is {size} bytes, v1 limit is {MAX_FILE_BYTES} bytes")
    if size == 0:
        raise ValueError("downloaded file is empty")

    probed = _probe_file(downloaded, ffprobe=ffprobe)
    duration = probed["duration"]
    if duration is None and info.get("duration") is not None:
        duration = float(info["duration"])
    if duration is not None and duration > MAX_DURATION_SEC:
        raise ValueError(f"downloaded media is {duration:.0f}s, v1 limit is {MAX_DURATION_SEC}s")

    return {
        "file_path": downloaded,
        "mime": mime,
        "width": probed["width"],
        "height": probed["height"],
        "duration": duration,
        "uploader": uploader,
        "title": title,
        "platform": platform,
        "source_url": canonical,
    }


def execute_media_fetch(conn, storage, user_id, payload, job_id=None):
    """Worker-side execution of one media_fetch job.

    Re-validates everything server-side, downloads, stores the asset
    via step6.store_imported_asset, and returns the asset dict plus
    provenance (source_url / uploader / platform) for the job result.
    Raises on any failure; the worker marks the job failed and no
    active asset row is left behind.
    """
    from app import step6 as s6

    brand_id = payload.get("brand_id")
    url = payload.get("url")
    fmt = payload.get("format")
    if payload.get("attest_own_content") is not True:
        raise ValueError("attest_own_content must be true (own-content only in v1)")
    if not brand_id:
        raise ValueError("brand_id is required")
    platform, canonical = validate_media_url(url)
    if fmt not in ("audio", "video"):
        raise ValueError("format must be 'audio' or 'video'")

    import tempfile
    kind = "audio" if fmt == "audio" else "video_clip"
    with tempfile.TemporaryDirectory() as tmp:
        prepared = download_and_prepare(canonical, fmt, tmp)
        filename = f"media-fetch-{job_id or 'job'}.{'mp3' if fmt == 'audio' else 'mp4'}"
        description = (
            f"Imported from {platform} (own-content attested): {canonical}"
            + (f" — uploader: {prepared['uploader']}" if prepared.get("uploader") else "")
            + (f" — title: {prepared['title']}" if prepared.get("title") else "")
        )
        asset = s6.store_imported_asset(
            conn, storage, user_id, brand_id, kind, filename,
            prepared["file_path"], prepared["mime"],
            width=prepared["width"], height=prepared["height"],
            duration=prepared["duration"], description=description,
        )
    return {
        "asset_id": asset["id"],
        "status": asset["status"],
        "storage_path": asset["storage_path"],
        "hash_sha256": asset["hash_sha256"],
        "source_url": canonical,
        "platform": platform,
        "uploader": prepared.get("uploader"),
        "title": prepared.get("title"),
        "duration": prepared.get("duration"),
    }
