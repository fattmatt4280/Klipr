"""Swap lanes — POST /swap worker logic (UGC / Product Swap / Viral).

Route lives in app/server.py (Step 6, user token only, enqueue only).
This module holds the pure validation + the OpenRouter FLUX Video Edit
orchestration that the worker runs. Nothing here runs inline in a request
handler, and no live OpenRouter call is made unless a job is actually
claimed by the worker.

Engine (all three lanes, same call — Viral is kind "character" with
lane "viral", not a separate engine):
- FLUX Video Edit, model black-forest-labs/flux-video-edit via OpenRouter,
  $0.03/s of output. Input: source video at an HTTPS URL + text edit
  prompt. Output preserves source geometry, duration, audio.
- 15s input cap: longer sources are split into <=15s chunks, each chunk
  is edited separately, then stitched back together (same design as the
  Character Swap spec). The app shows one progress bar for the whole job.

Flow per job: resolve source (asset_id, direct video file URL, or a
pasted TikTok / Instagram / YouTube link) -> probe duration
-> split -> stage chunks under a signed URL on this API's public origin
-> submit FLUX edit per chunk -> poll -> download -> stitch -> store as
a finished_video asset + renders row, exactly like effects v1.

Base-clip acquisition (Matt's call, 2026-11-28, spec SS9 Q1): third-
party clips ARE the model — swap / link-recreation videos are NOT
based on our own content. The swap job therefore downloads the source
video directly from the pasted link with yt-dlp (same tool / flags as
/media/fetch, NO own-content attestation — that attestation stays as-is
for /media/fetch's own flow only). The swap itself is the
transformation (whole-body person/product replacement, a real edit),
and swapped exports get the AI label. Platform risks (Meta
unoriginal-content crackdown, TikTok strikes) stay as guardrails, not
blocks. A pasted link that is not a supported video host falls back to
a direct video-file download.

Hosting: OpenRouter fetches the source clip, so it must be reachable at
a public HTTPS URL. The VPS storage is local disk and Caddy reverse-
proxies the whole API domain to the server, so the worker stages chunks
in KLIPR_SWAP_STAGING_DIR and the server serves them at
GET /swap-source/<job_id>/<chunk>?exp=...&sig=... — HMAC-signed with
KLIPR_SWAP_SIGNING_SECRET, 1h expiry. The URL itself is the credential;
no bearer token is involved, and staging is deleted when the job ends
(success or failure). Both env vars are required: without them the job
fails with a clear error instead of serving an unsigned clip or
submitting a URL OpenRouter cannot fetch.

Auth: the OpenRouter key comes from server env only
(CONFIG.openrouter_api_key / OPENROUTER_API_KEY). If it is unset the job
fails with a clear error — a swap is never reported as done without a
real edit. No secrets in code, no dry-run success.

Limits (v1): source <= 120s (8 chunks, <= ~$3.60 at $0.03/s), chunk
<= 15s, source file <= 100MB. Credit price is NOT set (Matt to approve,
spec SS4) — jobs enqueue with credit_cost 0, same as effects v1.

Ported from the OpenRouter video CLI
(~/workspace/custom-connectors/custom.legacy-openrouter/bin/openrouter_video.py):
same /videos submit/poll/download shapes, adapted to the server's env
key instead of the CLI's credential surrogate, and to urllib only
(stdlib, no new deps). Edit models reject generate_audio / duration /
aspect_ratio / resolution, so those fields are never sent.
"""
import hashlib
import hmac
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

SWAP_MODEL = "black-forest-labs/flux-video-edit"
FLUX_COST_USD_PER_SEC = 0.03
MAX_CHUNK_SEC = 15.0
MAX_SOURCE_SEC = 120.0
MAX_SOURCE_BYTES = 100 * 1024 * 1024
POLL_INTERVAL_SEC = 30
POLL_TIMEOUT_SEC = 1800  # 30 min per chunk; FLUX edits are slow
SIGNED_URL_TTL_SEC = 3600  # 1h; OpenRouter fetches at submit time
SWAP_KINDS = ("character", "product")
SWAP_LANES = ("ugc", "product", "viral")
TERMINAL_STATUSES = ("completed", "failed", "cancelled", "expired")
# Clean-metadata export (Matt's decided scope, 2026-11-28): every stored
# swap output is a fresh re-encode with source metadata stripped and
# this "AI-generated" metadata label applied (spec SS3 guardrails).
# Labelling only — nothing here is meant to evade platform AI
# detection.
AI_LABEL_COMMENT = "AI-generated"
_CHUNK_NAME_RE = re.compile(r"^chunk-\d+\.mp4$")
_JOB_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-_]*$")


def build_edit_prompt(kind, character=None, product=None):
    """Default edit prompt for a swap kind. The caller may override it
    with an explicit edit_prompt; this is what the worker uses otherwise.
    Character is text-described only — FLUX takes no image references.
    """
    if kind == "character":
        return (
            f"Replace the person in this video, whole body — face, body, "
            f"clothes, proportions — with {character}. Keep everything else "
            f"exactly the same: the product or object in their hands, "
            f"camera, framing, motion, timing, gestures, lighting, "
            f"background, and audio."
        )
    if kind == "product":
        return (
            f"Replace ONLY the product or object in the person's hands with "
            f"{product}. Keep the person, their motion, gestures, timing, "
            f"framing, lighting, background, and audio exactly the same."
        )
    raise ValueError(f"unknown swap kind: {kind!r}")


def validate_swap_request(kind, lane, asset_id=None, source_url=None,
                          character=None, product=None, edit_prompt=None,
                          voice=None):
    """Validate a /swap body. Returns a cleaned payload dict (no brand/
    project — the route adds those). Raises ValueError on anything out
    of v1 scope. The worker re-runs this server-side; the route's check
    is not trusted. voice, when given, is recorded on the job payload
    and drives the post-swap voice dub (app/dub.py) — the swap keeps the
    source audio, and the dub is a second, additional output."""
    if kind not in SWAP_KINDS:
        raise ValueError(f"kind must be one of {', '.join(SWAP_KINDS)}, got {kind!r}")
    if lane not in SWAP_LANES:
        raise ValueError(f"lane must be one of {', '.join(SWAP_LANES)}, got {lane!r}")
    if bool(asset_id) == bool(source_url):
        raise ValueError("exactly one of asset_id or source_url is required")
    if source_url is not None:
        if not isinstance(source_url, str) or not source_url.strip():
            raise ValueError("source_url must be a non-empty string")
        parsed = urllib.parse.urlparse(source_url.strip())
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError("source_url must be an http(s) URL")
    if asset_id is not None and (not isinstance(asset_id, str) or not asset_id.strip()):
        raise ValueError("asset_id must be a non-empty string")
    if kind == "character":
        if not character or not str(character).strip():
            raise ValueError("character is required for kind='character'")
        if product:
            raise ValueError("product must be empty for kind='character'")
    else:
        if not product or not str(product).strip():
            raise ValueError("product is required for kind='product'")
        if character:
            raise ValueError("character must be empty for kind='product'")
    if edit_prompt is not None:
        if not isinstance(edit_prompt, str) or not edit_prompt.strip():
            raise ValueError("edit_prompt must be a non-empty string when given")
        if len(edit_prompt) > 2000:
            raise ValueError("edit_prompt must be <= 2000 characters")
    if voice is not None:
        if not isinstance(voice, str) or not voice.strip():
            raise ValueError("voice must be a non-empty string when given")
        if len(voice) > 200:
            raise ValueError("voice must be <= 200 characters")
    cleaned = {"kind": kind, "lane": lane,
               "edit_prompt": (edit_prompt.strip() if edit_prompt else
                               build_edit_prompt(kind, character, product))}
    if asset_id:
        cleaned["asset_id"] = str(asset_id).strip()
    else:
        cleaned["source_url"] = source_url.strip()
    if character:
        cleaned["character"] = str(character).strip()
    if product:
        cleaned["product"] = str(product).strip()
    if voice:
        cleaned["voice"] = voice.strip()
    return cleaned


def build_swap_blueprint(kind, lane, asset_ids):
    """Synthesized blueprint for the one-project-per-swap-request row.
    Uses only the existing BLUEPRINT_KEYS from step6.create_project;
    recipe_name marks the row as a swap so it is easy to tell apart
    from photo-motion / effect projects in GET /projects."""
    return {
        "hook_type": "swap",
        "first_frame": str(asset_ids[0]) if asset_ids else "",
        "shot_list": [{"role": "clip", "duration": MAX_CHUNK_SEC} for _ in (asset_ids or [None])],
        "length": MAX_CHUNK_SEC,
        "cta": "",
        "music": "",
        "recipe_name": f"swap:{kind}:{lane}",
    }


def plan_chunks(duration):
    """Split a source duration into <=15s chunks. Returns a list of
    (start_sec, length_sec). Pure function, unit-tested."""
    duration = float(duration)
    if duration <= 0:
        raise ValueError("duration must be > 0")
    chunks = []
    start = 0.0
    while start < duration:
        length = min(MAX_CHUNK_SEC, duration - start)
        chunks.append((round(start, 3), round(length, 3)))
        start += length
    return chunks


# --- Signed source URLs (HMAC, expiry; the URL is the credential) ---

def sign_source_url(public_base, secret, job_id, chunk_name, ttl_sec=SIGNED_URL_TTL_SEC, now=None):
    """Build the signed public URL for one staged chunk. Raises
    ValueError when the public base or the signing secret is missing."""
    if not public_base:
        raise ValueError("KLIPR_PUBLIC_BASE_URL is not set — the worker cannot host the source clip for OpenRouter")
    if not secret:
        raise ValueError("KLIPR_SWAP_SIGNING_SECRET is not set — refusing to serve an unsigned source clip")
    if not _JOB_ID_RE.match(job_id) or not _CHUNK_NAME_RE.match(chunk_name):
        raise ValueError("invalid job_id or chunk_name for signed URL")
    exp = int((now or time.time()) + ttl_sec)
    msg = f"{job_id}/{chunk_name}/{exp}".encode()
    sig = hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()
    return f"{public_base}/swap-source/{job_id}/{chunk_name}?exp={exp}&sig={sig}"


def verify_source_token(secret, job_id, chunk_name, exp, sig, now=None):
    """Verify a signed source URL. Returns True only when the HMAC
    matches and the URL has not expired. Pure function, unit-tested."""
    if not secret or not _JOB_ID_RE.match(job_id or "") or not _CHUNK_NAME_RE.match(chunk_name or ""):
        return False
    try:
        exp = int(exp)
    except (TypeError, ValueError):
        return False
    if exp <= int(now or time.time()):
        return False
    msg = f"{job_id}/{chunk_name}/{exp}".encode()
    want = hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()
    return hmac.compare_digest(want, sig or "")


def staging_path(staging_dir, job_id, chunk_name=None):
    """Local path of a staged chunk (or the job's staging dir). Guards
    against path traversal: job_id / chunk_name must match the safe
    patterns, otherwise ValueError."""
    if not _JOB_ID_RE.match(job_id or ""):
        raise ValueError(f"invalid job_id: {job_id!r}")
    base = os.path.join(staging_dir, job_id)
    if chunk_name is None:
        return base
    if not _CHUNK_NAME_RE.match(chunk_name):
        raise ValueError(f"invalid chunk_name: {chunk_name!r}")
    return os.path.join(base, chunk_name)


# --- OpenRouter /videos client (ported from openrouter_video.py CLI) ---

class OpenRouterVideoClient:
    """Minimal OpenRouter async-video client over urllib (stdlib only).
    Auth is the server env key (OPENROUTER_API_KEY); the key is never
    logged or returned. A failed submit costs $0; a completed edit
    bills $0.03/s of output."""

    def __init__(self, api_key, base="https://openrouter.ai/api/v1"):
        self.api_key = api_key
        self.base = base.rstrip("/")

    def _req(self, method, url, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("User-Agent", "klipr-swap-worker")
        req.add_header("Authorization", f"Bearer {self.api_key}")
        if data:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                ctype = resp.headers.get("Content-Type", "")
                raw = resp.read()
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:2000]
            raise RuntimeError(f"OpenRouter HTTP {e.code}: {detail}")
        if "json" in ctype:
            return json.loads(raw.decode("utf-8", "replace"))
        return raw

    def submit_video_edit(self, prompt, video_url):
        """Submit one FLUX edit. Returns the OpenRouter job id.
        Edit models preserve the source clip, so duration / aspect /
        resolution / generate_audio are deliberately NOT sent."""
        body = {
            "model": SWAP_MODEL,
            "prompt": prompt,
            "input_references": [
                {"type": "video_url", "video_url": {"url": video_url}}
            ],
        }
        out = self._req("POST", self.base + "/videos", body)
        job_id = out.get("id") if isinstance(out, dict) else None
        if not job_id:
            raise RuntimeError(f"OpenRouter submit returned no job id: {str(out)[:500]}")
        return job_id

    def poll(self, job_id, interval=POLL_INTERVAL_SEC, timeout=POLL_TIMEOUT_SEC):
        """Poll until a terminal status. Returns the final payload dict.
        Raises RuntimeError on failed/cancelled/expired, TimeoutError
        on timeout (the caller may re-queue; the OpenRouter job may
        still finish and can be re-polled by job id)."""
        deadline = time.time() + timeout
        last = None
        while True:
            last = self._req("GET", f"{self.base}/videos/{job_id}")
            status = last.get("status") if isinstance(last, dict) else None
            if status in TERMINAL_STATUSES:
                if status != "completed":
                    err = last.get("error") or last.get("message") or status
                    raise RuntimeError(f"OpenRouter video job {job_id} ended {status}: {str(err)[:500]}")
                return last
            if time.time() > deadline:
                raise TimeoutError(f"OpenRouter video job {job_id} did not finish in {timeout}s (last status: {status})")
            time.sleep(interval)

    def download(self, job_id, out_path, index=0):
        """Download the finished clip bytes to out_path. Returns bytes."""
        raw = self._req("GET", f"{self.base}/videos/{job_id}/content?index={index}")
        if isinstance(raw, dict):
            raise RuntimeError(f"OpenRouter download returned JSON, not video: {str(raw)[:500]}")
        with open(out_path, "wb") as f:
            f.write(raw)
        return len(raw)


# --- ffmpeg helpers (same shapes as effects.py / adapters.py) ---

def _run(cmd, timeout=300):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def probe_duration(path, ffprobe="ffprobe"):
    """Duration of a local file via ffprobe. Returns float or None."""
    res = _run([ffprobe, "-v", "error", "-show_entries",
                "format=duration", "-of", "json", path], timeout=30)
    if res.returncode != 0:
        return None
    try:
        return float(json.loads(res.stdout or "{}").get("format", {}).get("duration"))
    except (TypeError, ValueError):
        return None


def probe_has_audio(path, ffprobe="ffprobe"):
    """True when the file has at least one audio stream."""
    res = _run([ffprobe, "-v", "error", "-show_entries",
                "stream=codec_type", "-of", "json", path], timeout=30)
    if res.returncode != 0:
        return False
    try:
        return any(s.get("codec_type") == "audio"
                   for s in json.loads(res.stdout or "{}").get("streams", []))
    except (TypeError, ValueError):
        return False


def split_source(src, chunks, tmpdir, ffmpeg="ffmpeg"):
    """Cut the source into one mp4 per chunk (re-encode, libx264 /
    yuv420p + aac, +faststart). Returns the chunk file paths in order."""
    paths = []
    for i, (start, length) in enumerate(chunks):
        out = os.path.join(tmpdir, f"chunk-{i}.mp4")
        cmd = [ffmpeg, "-y", "-v", "error", "-ss", str(start), "-t", str(length),
               "-i", src, "-c:v", "libx264", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-movflags", "+faststart", out]
        res = _run(cmd, timeout=600)
        if res.returncode != 0 or not os.path.exists(out):
            raise RuntimeError(f"ffmpeg split chunk {i} failed: {(res.stderr or '').strip()[:300]}")
        paths.append(out)
    return paths


def stitch_chunks(chunk_paths, out_path, ffmpeg="ffmpeg"):
    """Join edited chunks back into one mp4, always as a fresh
    re-encode (libx264 / yuv420p + aac, +faststart) with source
    metadata stripped (-map_metadata -1) and the "AI-generated"
    metadata label applied (spec SS3 guardrails). A single chunk is
    re-encoded too, never remuxed — the stored file must never carry
    over the FLUX output's metadata. Audio is kept only when every
    chunk has an audio stream — FLUX preserves audio, so a missing
    stream means that chunk's edit dropped it and video-only is the
    honest result."""
    has_audio = all(probe_has_audio(p) for p in chunk_paths)
    if len(chunk_paths) == 1:
        cmd = [ffmpeg, "-y", "-v", "error", "-i", chunk_paths[0],
               "-map_metadata", "-1",
               "-metadata", f"comment={AI_LABEL_COMMENT}",
               "-c:v", "libx264", "-pix_fmt", "yuv420p"]
        if has_audio:
            cmd += ["-c:a", "aac"]
        else:
            cmd += ["-an"]
        cmd += ["-movflags", "+faststart", out_path]
        res = _run(cmd, timeout=600)
        if res.returncode != 0 or not os.path.exists(out_path):
            raise RuntimeError(f"ffmpeg stitch (single chunk) failed: {(res.stderr or '').strip()[:300]}")
        return out_path
    cmd = [ffmpeg, "-y", "-v", "error"]
    for p in chunk_paths:
        cmd += ["-i", p]
    n = len(chunk_paths)
    if has_audio:
        filt = "".join(f"[{i}:v][{i}:a]" for i in range(n)) + f"concat=n={n}:v=1:a=1[v][a]"
        cmd += ["-filter_complex", filt, "-map", "[v]", "-map", "[a]",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac"]
    else:
        filt = "".join(f"[{i}:v]" for i in range(n)) + f"concat=n={n}:v=1:a=0[v]"
        cmd += ["-filter_complex", filt, "-map", "[v]", "-an",
                "-c:v", "libx264", "-pix_fmt", "yuv420p"]
    cmd += ["-map_metadata", "-1",
            "-metadata", f"comment={AI_LABEL_COMMENT}",
            "-movflags", "+faststart", out_path]
    res = _run(cmd, timeout=900)
    if res.returncode != 0 or not os.path.exists(out_path):
        raise RuntimeError(f"ffmpeg stitch failed: {(res.stderr or '').strip()[:300]}")
    return out_path


def download_source_url(url, tmpdir, max_bytes=MAX_SOURCE_BYTES):
    """Download a direct video-file URL to a local mp4 (v1: the URL
    must point at a video file, not a TikTok/IG page — pasted page
    links go through download_source_link below instead). 100MB cap,
    60s timeout."""
    req = urllib.request.Request(url, headers={"User-Agent": "klipr-swap-worker"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip()
            if ctype and not ctype.startswith("video/"):
                raise ValueError(f"source_url is not a video (Content-Type: {ctype})")
            out = os.path.join(tmpdir, "source.mp4")
            total = 0
            with open(out, "wb") as f:
                while True:
                    block = resp.read(1024 * 1024)
                    if not block:
                        break
                    total += len(block)
                    if total > max_bytes:
                        raise ValueError(f"source_url exceeds the {max_bytes // (1024 * 1024)}MB v1 limit")
                    f.write(block)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"source_url download failed: HTTP {e.code}")
    except urllib.error.URLError as e:
        raise RuntimeError(f"source_url download failed: {e.reason}")
    if os.path.getsize(out) == 0:
        raise ValueError("source_url download is empty")
    return out


def is_platform_link(url):
    """True when the URL is a TikTok / Instagram / YouTube video link
    (the hosts media_fetch accepts). Pure function, unit-tested.
    Such links are downloaded with yt-dlp, not fetched as files."""
    from app import media_fetch as mf
    try:
        host = (urllib.parse.urlparse(url).hostname or "").lower()
    except Exception:
        return False
    return host in mf.ALLOWED_HOSTS


def download_source_link(url, tmpdir, ytdlp="yt-dlp", ffmpeg="ffmpeg", ffprobe="ffprobe"):
    """Download a third-party source video from a pasted TikTok /
    Instagram / YouTube link, with yt-dlp (same tool and flags as
    /media/fetch, but NO own-content attestation — per Matt's
    2026-11-28 call, swap base clips are third-party by design and
    the swap itself is the transformation). Single video only, no
    playlists / live / private content, no cookies, no login.
    Caps: source <= MAX_SOURCE_SEC (120s), file <= 100MB.
    Returns the local mp4 path. Raises ValueError / RuntimeError on
    any cap violation or tool failure."""
    from app import media_fetch as mf

    platform, canonical = mf.validate_media_url(url)
    res = _run([ytdlp, "--dump-json", "--no-playlist", "--no-cookies",
                "--no-warnings", "--socket-timeout", "30",
                "--skip-download", canonical], timeout=120)
    if res.returncode != 0:
        raise RuntimeError(f"yt-dlp probe failed: {(res.stderr or res.stdout or '').strip()[:300]}")
    try:
        info = json.loads((res.stdout or "").strip().splitlines()[0])
    except Exception:
        raise RuntimeError("yt-dlp probe returned unparseable metadata")
    if info.get("is_live"):
        raise ValueError("live streams are not supported")
    meta_duration = info.get("duration")
    if meta_duration is not None and float(meta_duration) > MAX_SOURCE_SEC:
        raise ValueError(f"video is {float(meta_duration):.0f}s, swap v1 limit is {MAX_SOURCE_SEC:.0f}s")

    base = os.path.join(tmpdir, "source")
    cmd = [ytdlp, "-f", "bv*[ext=mp4][height<=1080]+ba[ext=m4a]/b[ext=mp4]/b",
           "--remux-video", "mp4",
           "--no-playlist", "--no-cookies", "--no-warnings",
           "--restrict-filenames", "--max-filesize", "100M",
           "--socket-timeout", "30", "-o", base + ".%(ext)s", canonical]
    res = _run(cmd, timeout=120)
    if res.returncode != 0:
        raise RuntimeError(f"yt-dlp download failed: {(res.stderr or res.stdout or '').strip()[:300]}")
    downloaded = os.path.join(tmpdir, "source.mp4")
    if not os.path.exists(downloaded):
        produced = [f for f in os.listdir(tmpdir) if f.startswith("source.")]
        if not produced:
            raise RuntimeError("yt-dlp finished but produced no file")
        downloaded = os.path.join(tmpdir, produced[0])
    size = os.path.getsize(downloaded)
    if size > MAX_SOURCE_BYTES:
        raise ValueError(f"downloaded file is {size} bytes, v1 limit is {MAX_SOURCE_BYTES} bytes")
    if size == 0:
        raise ValueError("downloaded file is empty")
    duration = probe_duration(downloaded, ffprobe=ffprobe)
    if duration is None and meta_duration is not None:
        duration = float(meta_duration)
    if duration is not None and duration > MAX_SOURCE_SEC:
        raise ValueError(f"downloaded media is {duration:.0f}s, swap v1 limit is {MAX_SOURCE_SEC:.0f}s")
    return downloaded


# --- Worker execution ---

def execute_swap(conn, storage, user_id, payload, job_id=None, config=None):
    """Worker-side execution of one swap job.

    Re-validates everything server-side, resolves the source, splits,
    stages, submits, polls, downloads, stitches, and stores the finished
    MP4 + renders row exactly like effects.execute_effect_render.
    Raises on any failure; the worker marks the job failed, no partial
    render row is left behind, and the staging dir is always removed.
    """
    from app import step6 as s6
    from app.crm import log_event

    if config is None:
        from app.config import CONFIG as config
    user_id = str(user_id)
    job_id = str(job_id or uuid.uuid4())
    cleaned = validate_swap_request(
        payload.get("kind"), payload.get("lane"),
        asset_id=payload.get("asset_id"), source_url=payload.get("source_url"),
        character=payload.get("character"), product=payload.get("product"),
        edit_prompt=payload.get("edit_prompt"),
        voice=payload.get("voice"))
    project_id = str(payload.get("project_id") or "")
    brand_id = str(payload.get("brand_id") or "")
    if not project_id:
        raise ValueError("swap job missing project_id")
    if not brand_id:
        raise ValueError("swap job missing brand_id")
    if not config.openrouter_api_key:
        raise ValueError("OPENROUTER_API_KEY is not set on the server — swap cannot run (no live call made)")
    if not config.public_base_url or not config.swap_signing_secret:
        raise ValueError("KLIPR_PUBLIC_BASE_URL and KLIPR_SWAP_SIGNING_SECRET must both be set on the server — the worker cannot host the source clip for OpenRouter")

    source_asset_id = cleaned.get("asset_id")
    stage_dir = staging_path(config.swap_staging_dir, job_id)
    start = time.time()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            # Resolve the source to a local file.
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
                        raise ValueError(f"swap needs a video_clip source asset, got kind={row[2]}")
                    if row[7] != "active":
                        raise ValueError(f"source asset is not active (status={row[7]})")
                    storage_path = row[8]
                src_path = storage.get_path(storage_path)
                if not os.path.exists(src_path):
                    raise ValueError("source asset file not found on backend storage")
            else:
                # Third-party link: yt-dlp, no own-content attestation
                # (Matt's 2026-11-28 call). Direct video-file URL:
                # plain download.
                if is_platform_link(cleaned["source_url"]):
                    src_path = download_source_link(cleaned["source_url"], tmp)
                else:
                    src_path = download_source_url(cleaned["source_url"], tmp)

            duration = probe_duration(src_path)
            if duration is None:
                raise ValueError("could not probe source duration")
            if duration > MAX_SOURCE_SEC:
                raise ValueError(f"source is {duration:.1f}s, v1 limit is {MAX_SOURCE_SEC:.0f}s")
            if duration < 1.0:
                raise ValueError(f"source is {duration:.2f}s, below the 1s minimum")
            chunks = plan_chunks(duration)
            chunk_files = split_source(src_path, chunks, tmp)

            # Stage chunks for OpenRouter to fetch, one signed URL each.
            os.makedirs(stage_dir, exist_ok=True)
            signed_urls = []
            for i, chunk_file in enumerate(chunk_files):
                name = f"chunk-{i}.mp4"
                shutil.copyfile(chunk_file, staging_path(config.swap_staging_dir, job_id, name))
                signed_urls.append(sign_source_url(
                    config.public_base_url, config.swap_signing_secret, job_id, name))

            client = OpenRouterVideoClient(config.openrouter_api_key, config.openrouter_base)
            edited = []
            for i, (url, (_s, length)) in enumerate(zip(signed_urls, chunks)):
                or_job = client.submit_video_edit(cleaned["edit_prompt"], url)
                log_event(config.crm_log_path, "swap_submit", user_id=user_id,
                          job_id=job_id, kind=cleaned["kind"], lane=cleaned["lane"],
                          chunk=i, chunks=len(chunks), openrouter_job_id=or_job,
                          estimated_usd=round(FLUX_COST_USD_PER_SEC * length, 2))
                client.poll(or_job)
                out_chunk = os.path.join(tmp, f"edited-{i}.mp4")
                client.download(or_job, out_chunk)
                if os.path.getsize(out_chunk) == 0:
                    raise RuntimeError(f"OpenRouter returned an empty edit for chunk {i}")
                edited.append(out_chunk)

            final_path = os.path.join(tmp, f"swap-{cleaned['kind']}-{cleaned['lane']}-{job_id}.mp4")
            stitch_chunks(edited, final_path)
            with open(final_path, "rb") as f:
                final_bytes = f.read()
            final_hash = hashlib.sha256(final_bytes).hexdigest()
            final_duration = probe_duration(final_path) or duration
            rel_path = storage.put(user_id, brand_id, "finished_video",
                                   f"swap-{cleaned['kind']}-{cleaned['lane']}-{job_id}.mp4",
                                   final_path)
        elapsed = int(time.time() - start)
        with conn.cursor() as cur:
            s6.set_user_context(cur, user_id, False)
            cur.execute("""INSERT INTO assets (user_id, brand_id, type, storage_path, kind, category,
                           source_origin, production_method, hash_sha256, mime, status,
                           generator_provider, generator_model)
                           VALUES (%s,%s,'finished_video',%s,'finished_video','finished_video',NULL,'assembled',%s,'video/mp4','active',%s,%s)
                           RETURNING id""",
                        (user_id, brand_id, rel_path, final_hash, "openrouter", SWAP_MODEL))
            finished_asset_id = str(cur.fetchone()[0])
            render_id = str(uuid.uuid4())
            cur.execute("""INSERT INTO renders (id, user_id, project_id, brand_id, asset_id,
                           origin_composition, aspect_ratio, file_path, time_to_render_sec)
                           VALUES (%s,%s,%s,%s,%s,%s::jsonb,'9:16',%s,%s) RETURNING id""",
                        (render_id, user_id, project_id, brand_id, finished_asset_id,
                         json.dumps({}), rel_path, elapsed))
            if source_asset_id:
                cur.execute("""INSERT INTO asset_usage (user_id, brand_id, project_id, render_id, asset_id,
                               usage_state, slot_role, sequence_index, occurrence_index, duration, rendered_at)
                               VALUES (%s,%s,%s,%s,%s,'rendered','clip',0,1,%s,now())""",
                            (user_id, brand_id, project_id, render_id, source_asset_id, duration))
                cur.execute("""INSERT INTO asset_relationships (user_id, brand_id, source_asset_id,
                               target_asset_id, relationship_type)
                               VALUES (%s,%s,%s,%s,'version_of')""",
                            (user_id, brand_id, finished_asset_id, source_asset_id))
            composition = s6._compute_composition(cur, render_id)
            cur.execute("UPDATE renders SET origin_composition=%s::jsonb WHERE id=%s",
                        (json.dumps(composition), render_id))
        conn.commit()
        # Voice dub (app/dub.py): optional, post-swap, never destructive.
        # The original-audio video above is already stored + committed,
        # so a dub failure can never lose the swap — it is recorded on
        # the job result and the original stands.
        dub = None
        voice = cleaned.get("voice")
        if voice:
            from app import dub as dub_mod
            dub = dub_mod.attempt_dub(
                conn, storage, user_id, brand_id, project_id,
                finished_asset_id, rel_path, voice, config,
                duration_sec=final_duration)
    finally:
        shutil.rmtree(stage_dir, ignore_errors=True)
    log_event(config.crm_log_path, "swap_done", user_id=user_id, job_id=job_id,
              kind=cleaned["kind"], lane=cleaned["lane"],
              render_id=render_id, chunks=len(chunks),
              duration_sec=round(final_duration, 2),
              estimated_usd=round(FLUX_COST_USD_PER_SEC * final_duration, 2))
    if dub is not None:
        log_event(config.crm_log_path, "swap_dub", user_id=user_id, job_id=job_id,
                  kind=cleaned["kind"], lane=cleaned["lane"],
                  dub_status=dub.get("status"), voice=voice,
                  dub_asset_id=dub.get("asset_id"),
                  dub_error=dub.get("error"))
    return {"render_id": render_id, "project_id": project_id,
            "kind": cleaned["kind"], "lane": cleaned["lane"],
            "file_path": rel_path, "asset_id": finished_asset_id,
            "duration_sec": round(final_duration, 2),
            "chunks": len(chunks), "source_asset_id": source_asset_id,
            "dub": dub,
            "origin_composition": composition}
