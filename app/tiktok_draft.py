"""TikTok Upload/draft (Shop Flow v1) — VPS side.

Upload mode (video.upload scope) sends a video to the creator's TikTok
inbox as a draft. No audit needed — the creator finishes the post in
the TikTok app (attaches the Shop link, confirms the AI label, checks
Ads Only OFF, taps Publish). A draft is NOT a published post: nothing
here reports it as one, and the external_posts row the worker logs
carries TikTok's publish_id, not a post link.

Sources (POST /tiktok/draft `source`):
  swap_ugc   a kept swap render (render_id + cta_keyword required).
             This is the original contract and is unchanged.
  asset      a Klipr video asset the caller owns (asset_id). Active
             video_clip, finished_video, or reference_video only.
  video_url  an http(s) URL of a video file (for example a signed
             Supabase Storage URL). The worker downloads it to a temp
             file, optionally hflips that copy, uploads, then deletes
             the temp file. cta_keyword is optional for asset and
             video_url.

Endpoints this module backs (routes in app/server.py, user token only):
  POST /tiktok/draft            enqueue a tiktok_draft job, 201 {job_id}
  GET  /tiktok/status           {deployed, configured, connected, handle,
                                drafts_used_today, drafts_remaining}
  POST /tiktok/oauth/authorize  {authorize_url} (Login Kit, video.upload)
  GET  /tiktok/oauth/callback   exchanges the code, stores tokens, HTML
                                success page (public — state is the
                                credential, validated by HMAC)
  PATCH /external_posts/<id>    attach the live TikTok link after the
                                creator publishes the draft in-app
  GET  /jobs (existing)         poll the job; the worker merges
                                publish_id + external_post_id into the
                                job payload on success (see queue.set_result)

TikTok API surface used (developers.tiktok.com, Content Posting API,
Upload guide + OAuth "Get a User Access Token", checked Nov 2026):
  POST https://open.tiktokapis.com/v2/post/publish/inbox/video/init/
    body: source_info {source: "FILE_UPLOAD"}, video_size, chunk_size,
    total_chunk_count  -> data {publish_id, upload_url}
    (6 init requests/min per user token; upload_url valid 1h)
  PUT <upload_url> with Content-Range: bytes <start>-<end>/<total>,
    Content-Type: video/mp4, one PUT per chunk (10MB chunks here)
  POST https://open.tiktokapis.com/v2/oauth/token/
    form-encoded: client_key, client_secret, code,
    grant_type=authorization_code, redirect_uri  -> access_token (24h),
    refresh_token (rotated on every refresh, ~365d), open_id, scope
    Refresh: same endpoint, grant_type=refresh_token.
  POST https://open.tiktokapis.com/v2/user/info/?fields=open_id,display_name,avatar_url
    (best-effort handle lookup; a 401 there means "not connected")
  Authorize URL: https://www.tiktok.com/v2/auth/authorize/
    ?client_key=...&scope=user.info.basic,video.upload
    &response_type=code&redirect_uri=...&state=...
  Direct Post (video.publish, /v2/post/publish/video/init/) is
  deliberately NOT wired: unaudited Direct Post goes private, and v1
  is draft-only.

Flip (Matt, 2026-11-30: optional, off by default, never mandatory):
  when flip=true the worker applies FFmpeg hflip to a TEMP copy of the
  render before uploading, and never overwrites the stored unflipped
  render. When flip is false/absent the original file is uploaded
  as-is — no copy, no re-encode, byte-identical to today's path.
  The flip flag is stored on the external_posts row (flip column) and
  merged into the job payload, so the app can show "flipped".

Tokens: tiktok_connections table, one row per user, VPS only. The
table has RLS enabled with the same owner_or_admin policy as the other
tables — the Supabase / Lovable client can never satisfy it, because
it never sets app.current_user_id, so tokens are unreadable from the
browser. Client key/secret come from VPS env only (TIKTOK_CLIENT_KEY,
TIKTOK_CLIENT_SECRET, TIKTOK_REDIRECT_URI); without them the server
reports configured=false and the app shows the setup checklist.
No secret is ever returned to the browser or logged.

Stdlib only (urllib + subprocess/ffmpeg), no new deps. All TikTok HTTP
goes through an injectable `http` callable so the tests run with no
network and no spend; ffmpeg goes through an injectable `run` callable.
"""
import base64
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import socket
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request

TIKTOK_API_BASE = "https://open.tiktokapis.com"
TIKTOK_AUTH_URL = "https://www.tiktok.com/v2/auth/authorize/"
TIKTOK_SCOPES = "user.info.basic,video.upload"
TIKTOK_DRAFT_DAILY_LIMIT = 5
CHUNK_SIZE = 10 * 1024 * 1024  # 10MB per PUT, per TikTok's chunked upload
AI_LABEL_COMMENT = "AI-generated"  # same label as swap.py's stitch step

# Non-swap drafts (asset / video_url). Same 100MB cap as swap source files.
DRAFT_SOURCES = ("swap_ugc", "asset", "video_url")
VIDEO_ASSET_KINDS = ("video_clip", "finished_video", "reference_video")
MAX_DRAFT_VIDEO_BYTES = 100 * 1024 * 1024
MAX_VIDEO_URL_LEN = 4096
_UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_INPUT_KEYS = ("render_id", "asset_id", "video_url")

# Error kinds — the frontend maps these (see tiktok-draft.ts).
KIND_NOT_CONFIGURED = "not-configured"
KIND_NOT_CONNECTED = "not-connected"
KIND_LIMIT_REACHED = "limit-reached"
KIND_TOKEN_EXPIRED = "token-expired"
KIND_UPLOAD_FAILED = "upload-failed"
KIND_TIKTOK_ERROR = "tiktok-error"
KIND_INVALID_SOURCE = "invalid-source"


class TikTokDraftError(Exception):
    """A draft failure with a frontend-mappable kind."""

    def __init__(self, kind, message):
        super().__init__(message)
        self.kind = kind
        self.message = message


def _clean_acqr_tag(body):
    acqr_tag = body.get("acqr_tag")
    if acqr_tag is None:
        return None
    if not isinstance(acqr_tag, str):
        raise ValueError("acqr_tag must be a string when given")
    acqr_tag = acqr_tag.strip()
    if not acqr_tag:
        return None
    if len(acqr_tag) > 200:
        raise ValueError("acqr_tag must be <= 200 characters")
    return acqr_tag


def _clean_flip(body):
    """flip defaults to False and must be a real boolean when given —
    a truthy string must never flip a video by accident."""
    flip = body.get("flip", False)
    if not isinstance(flip, bool):
        raise ValueError("flip must be a boolean when given")
    return flip


def _clean_cta(body, required):
    """swap_ugc requires a CTA. asset and video_url may omit it
    (stored as NULL). A non-empty value is stripped and capped at 64
    characters on every source."""
    cta = body.get("cta_keyword")
    if cta is None:
        if required:
            raise ValueError("cta_keyword is required (max 64 characters)")
        return None
    if not isinstance(cta, str):
        if required:
            raise ValueError("cta_keyword is required (max 64 characters)")
        raise ValueError("cta_keyword must be a string of at most 64 characters")
    if len(cta) > 64:
        if required:
            raise ValueError("cta_keyword is required (max 64 characters)")
        raise ValueError("cta_keyword must be at most 64 characters")
    if not cta.strip():
        if required:
            raise ValueError("cta_keyword is required (max 64 characters)")
        return None
    return cta.strip()


def _reject_extra_inputs(body, allowed):
    """Each source takes exactly one video input. Empty / null extras
    are ignored so an older client that sends unused nulls still works."""
    for key in _INPUT_KEYS:
        if key == allowed:
            continue
        value = body.get(key)
        if value is None or value == "":
            continue
        raise ValueError(f"{body.get('source')} does not accept {key}")


def _host_blocked(host):
    """True for loopback, private, link-local, and metadata hosts."""
    host = (host or "").strip().lower().rstrip(".")
    if not host:
        return True
    if host in ("localhost", "metadata.google.internal") or host.endswith(".localhost") or host.endswith(".local"):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    mapped = getattr(ip, "ipv4_mapped", None)
    if mapped is not None:
        ip = mapped
    return (ip.is_private or ip.is_loopback or ip.is_link_local
            or ip.is_multicast or ip.is_reserved or ip.is_unspecified)


def validate_draft_video_url(url, resolve=False):
    """Accept an http(s) video-file URL with a public host.

    resolve=True also refuses a hostname that DNS-resolves to a
    private, loopback, or link-local address. Request validation
    passes resolve=False (no network); the worker download passes
    resolve=True. Raises ValueError.
    """
    if not isinstance(url, str) or not url.strip():
        raise ValueError("video_url is required")
    url = url.strip()
    if len(url) > MAX_VIDEO_URL_LEN:
        raise ValueError("video_url is too long")
    if any(ch in url for ch in ("\n", "\r", "\x00")):
        raise ValueError("video_url must be a single line")
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("video_url must be an http(s) URL")
    if parsed.username or parsed.password:
        raise ValueError("video_url must not include credentials")
    host = parsed.hostname
    if not host:
        raise ValueError("video_url must include a host")
    if _host_blocked(host):
        raise ValueError("video_url host is not allowed")
    if resolve:
        try:
            infos = socket.getaddrinfo(host, None)
        except socket.gaierror:
            raise ValueError("video_url host could not be resolved")
        for info in infos:
            ip = info[4][0]
            if _host_blocked(ip):
                raise ValueError("video_url host is not allowed")
    return url


def asset_row_error(row):
    """None when an assets row may be drafted, else a 400 message.

    row is the tuple from step6._check_asset_owner, or None.
    """
    if not row:
        return "asset not found for this user"
    if row[2] not in VIDEO_ASSET_KINDS:
        return f"TikTok draft needs a video asset, got kind={row[2]}"
    if row[7] != "active":
        return f"asset is not active (status={row[7]})"
    return None


def validate_draft_request(body):
    """Validate a POST /tiktok/draft body. Returns a cleaned dict.

    source="swap_ugc" keeps the original contract: render_id and
    cta_keyword are required, and the returned keys are render_id,
    cta_keyword, acqr_tag, source, flip.

    source="asset" requires asset_id (a uuid). source="video_url"
    requires a downloadable http(s) video URL. cta_keyword is optional
    on those two sources (omitted -> None). flip defaults to False.
    """
    if not isinstance(body, dict):
        raise ValueError("request body must be an object")
    source = body.get("source")
    if source not in DRAFT_SOURCES:
        raise ValueError("source must be 'swap_ugc', 'asset', or 'video_url'")
    acqr_tag = _clean_acqr_tag(body)
    flip = _clean_flip(body)
    if source == "swap_ugc":
        _reject_extra_inputs(body, "render_id")
        render_id = body.get("render_id")
        if not isinstance(render_id, str) or not render_id.strip() or len(render_id) > 200:
            raise ValueError("render_id is required (max 200 characters)")
        cta_keyword = _clean_cta(body, required=True)
        return {"render_id": render_id.strip(), "cta_keyword": cta_keyword,
                "acqr_tag": acqr_tag, "source": "swap_ugc", "flip": flip}
    cta_keyword = _clean_cta(body, required=False)
    if source == "asset":
        _reject_extra_inputs(body, "asset_id")
        asset_id = body.get("asset_id")
        if not isinstance(asset_id, str) or not asset_id.strip() or len(asset_id) > 200:
            raise ValueError("asset_id is required (max 200 characters)")
        asset_id = asset_id.strip()
        if not _UUID_RE.match(asset_id):
            raise ValueError("asset_id must be a uuid")
        return {"asset_id": asset_id, "cta_keyword": cta_keyword,
                "acqr_tag": acqr_tag, "source": "asset", "flip": flip}
    _reject_extra_inputs(body, "video_url")
    video_url = body.get("video_url")
    if not isinstance(video_url, str) or not video_url.strip():
        raise ValueError("video_url is required")
    video_url = validate_draft_video_url(video_url, resolve=False)
    return {"video_url": video_url, "cta_keyword": cta_keyword,
            "acqr_tag": acqr_tag, "source": "video_url", "flip": flip}


# --- ffmpeg flip -------------------------------------------------------

def _default_run(cmd, timeout=600):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def _has_audio(path, ffprobe="ffprobe", run=None):
    """True when the file has at least one audio stream (same shape as
    swap.probe_has_audio, local copy so this module never imports swap)."""
    run = run or _default_run
    res = run([ffprobe, "-v", "error", "-show_entries", "stream=codec_type",
               "-of", "json", path], timeout=30)
    if res.returncode != 0:
        return False
    try:
        return any(s.get("codec_type") == "audio"
                   for s in json.loads(res.stdout or "{}").get("streams", []))
    except (TypeError, ValueError):
        return False


def flip_video(src, out_path, ffmpeg="ffmpeg", run=None):
    """Horizontally mirror src into out_path (FFmpeg hflip, fresh
    re-encode libx264/yuv420p + aac, +faststart, source metadata
    stripped, AI label kept — same encode shape as swap's stitch).
    src is never modified. Raises RuntimeError on ffmpeg failure."""
    run = run or _default_run
    cmd = [ffmpeg, "-y", "-v", "error", "-i", src, "-vf", "hflip",
           "-map_metadata", "-1", "-metadata", f"comment={AI_LABEL_COMMENT}",
           "-c:v", "libx264", "-pix_fmt", "yuv420p"]
    if _has_audio(src, run=run):
        cmd += ["-c:a", "aac"]
    else:
        cmd += ["-an"]
    cmd += ["-movflags", "+faststart", out_path]
    res = run(cmd, timeout=600)
    if res.returncode != 0 or not os.path.exists(out_path):
        raise RuntimeError(f"ffmpeg hflip failed: {(res.stderr or '').strip()[:300]}")
    return out_path


def prepare_upload_file(src, flip, tmpdir, ffmpeg="ffmpeg", run=None):
    """Return (path_to_upload, flipped). flip=False returns src itself
    — no copy, no re-encode, byte-identical to today's path. flip=True
    returns a flipped temp copy inside tmpdir; src is untouched."""
    if not flip:
        return src, False
    out_path = os.path.join(tmpdir, "flipped.mp4")
    flip_video(src, out_path, ffmpeg=ffmpeg, run=run)
    return out_path, True


def _unlink(path):
    try:
        if path and os.path.exists(path):
            os.remove(path)
    except OSError:
        pass


def _ctype_mode(ctype):
    """'video' when Content-Type is a video type, 'sniff' when it is
    missing or a generic binary type, None when it is something else."""
    c = (ctype or "").split(";")[0].strip().lower()
    if not c or c in ("application/octet-stream", "binary/octet-stream", "application/binary"):
        return "sniff"
    if c.startswith("video/"):
        return "video"
    return None


def _looks_like_video(path):
    """True for an ISO BMFF file (mp4/mov, 'ftyp' at offset 4) or EBML
    (webm/mkv). Used only when the server did not send a video type."""
    try:
        with open(path, "rb") as f:
            head = f.read(32)
    except OSError:
        return False
    if len(head) >= 12 and head[4:8] == b"ftyp":
        return True
    return head.startswith(b"\x1a\x45\xdf\xa3")


def assert_local_video(path, max_bytes=MAX_DRAFT_VIDEO_BYTES,
                       missing_message="video file not found on backend storage"):
    """Reject an empty or oversized local file before it is uploaded.
    Missing files are upload-failed (storage can blip); an empty or
    oversized file is invalid-source (a retry will not change it)."""
    if not path or not os.path.exists(path):
        raise TikTokDraftError(KIND_UPLOAD_FAILED, missing_message)
    size = os.path.getsize(path)
    if size <= 0:
        raise TikTokDraftError(KIND_INVALID_SOURCE, "video file is empty")
    if size > max_bytes:
        raise TikTokDraftError(
            KIND_INVALID_SOURCE,
            f"video exceeds the {max_bytes // (1024 * 1024)}MB limit")


class _DraftRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Re-check every redirect target. A public URL must not bounce
    the worker at a loopback or link-local address."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_draft_video_url(newurl, resolve=True)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download_draft_video(url, tmpdir, max_bytes=MAX_DRAFT_VIDEO_BYTES, timeout=60,
                         opener=None, resolve=True):
    """Download a video file URL into tmpdir/draft-source.mp4.

    Caps the body at max_bytes, refuses non-video Content-Types, and
    sniffs generic binary responses for an mp4/mov/webm header. The
    partial file is removed on every failure. Raises TikTokDraftError.
    `opener` is injectable so tests never touch the network; production
    uses a redirect handler that re-validates each hop.
    """
    try:
        validate_draft_video_url(url, resolve=resolve)
    except ValueError as e:
        raise TikTokDraftError(KIND_INVALID_SOURCE, str(e))
    if opener is None:
        opener = urllib.request.build_opener(_DraftRedirectHandler)
    req = urllib.request.Request(url, headers={"User-Agent": "klipr-tiktok-draft"})
    dest = os.path.join(tmpdir, "draft-source.mp4")
    try:
        with opener.open(req, timeout=timeout) as resp:
            headers = getattr(resp, "headers", None)
            ctype = headers.get("Content-Type") if headers is not None else ""
            mode = _ctype_mode(ctype)
            if mode is None:
                shown = (ctype or "").split(";")[0].strip() or "unknown"
                raise TikTokDraftError(
                    KIND_INVALID_SOURCE, f"video_url is not a video (Content-Type: {shown})")
            length = None
            if headers is not None:
                raw_len = headers.get("Content-Length")
                if raw_len:
                    try:
                        length = int(raw_len)
                    except (TypeError, ValueError):
                        length = None
            if length is not None and length > max_bytes:
                raise TikTokDraftError(
                    KIND_INVALID_SOURCE,
                    f"video exceeds the {max_bytes // (1024 * 1024)}MB limit")
            total = 0
            with open(dest, "wb") as f:
                while True:
                    block = resp.read(1024 * 1024)
                    if not block:
                        break
                    total += len(block)
                    if total > max_bytes:
                        raise TikTokDraftError(
                            KIND_INVALID_SOURCE,
                            f"video exceeds the {max_bytes // (1024 * 1024)}MB limit")
                    f.write(block)
        if total <= 0:
            raise TikTokDraftError(KIND_INVALID_SOURCE, "video_url download is empty")
        if mode == "sniff" and not _looks_like_video(dest):
            raise TikTokDraftError(KIND_INVALID_SOURCE, "video_url is not a video file")
        return dest
    except TikTokDraftError:
        _unlink(dest)
        raise
    except ValueError as e:
        _unlink(dest)
        raise TikTokDraftError(KIND_INVALID_SOURCE, str(e))
    except urllib.error.HTTPError as e:
        _unlink(dest)
        raise TikTokDraftError(KIND_UPLOAD_FAILED, f"video_url download failed: HTTP {e.code}")
    except urllib.error.URLError as e:
        _unlink(dest)
        raise TikTokDraftError(KIND_UPLOAD_FAILED, f"video_url download failed: {e.reason}")


# --- TikTok HTTP --------------------------------------------------------

def _default_http(method, url, headers=None, body=None):
    """One stdlib HTTP call. Returns (status, parsed_json_or_None, raw_bytes).
    Never raises for an HTTP error status — the caller maps it."""
    req = urllib.request.Request(url, data=body, method=method,
                                 headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read()
            status = resp.status
    except urllib.error.HTTPError as e:
        raw = e.read()
        status = e.code
    try:
        parsed = json.loads(raw.decode("utf-8", "replace")) if raw else None
    except (TypeError, ValueError):
        parsed = None
    return status, parsed, raw


def _tiktok_error(payload, status, default):
    """Pull (code, message) out of TikTok's error shapes — top-level
    {"error": {...}} or nested {"data": {"error": {...}}} — and map to a
    TikTokDraftError kind. 401 / token codes are token-expired (the
    user must reconnect); the pending-share spam code is limit-reached."""
    code, message = "", ""
    if isinstance(payload, dict):
        err = payload.get("error") or {}
        if isinstance(err, dict):
            code = str(err.get("code") or "")
            message = str(err.get("message") or "")
        if not code and isinstance(payload.get("data"), dict):
            derr = payload["data"].get("error") or {}
            if isinstance(derr, dict):
                code = str(derr.get("code") or "")
                message = str(derr.get("message") or "")
    message = message or default
    if status == 401 or "access_token" in code or "invalid_grant" in code or "token" in code.lower():
        return TikTokDraftError(KIND_TOKEN_EXPIRED, f"TikTok's connection expired — reconnect TikTok and send the draft again. ({message})")
    if code == "spam_risk_too_many_pending_share":
        return TikTokDraftError(KIND_LIMIT_REACHED, "Draft limit reached — TikTok allows at most 5 pending inbox drafts in 24 hours. Finish a pending draft in the TikTok app first, then send another.")
    return TikTokDraftError(KIND_TIKTOK_ERROR, f"TikTok said no: {message}")


class TikTokClient:
    """Thin TikTok API client. `http` is injectable for tests:
    http(method, url, headers, body_bytes) -> (status, parsed_json, raw).
    """

    def __init__(self, client_key, client_secret, redirect_uri, http=None):
        self.client_key = client_key
        self.client_secret = client_secret
        self.redirect_uri = redirect_uri
        self._http = http or _default_http

    @property
    def configured(self):
        return bool(self.client_key and self.client_secret and self.redirect_uri)

    def require_configured(self):
        if not self.configured:
            raise TikTokDraftError(KIND_NOT_CONFIGURED, "TikTok is not configured on this server — the developer app still needs creating.")

    # -- OAuth --
    def authorize_url(self, user_id, state_secret, ttl_sec=600):
        """Login Kit authorize URL. state = base64url(user_id:exp:hmac)
        so the callback can verify it came from this server, for this
        user, and has not expired. The client key is public by design;
        the secret never appears here."""
        self.require_configured()
        exp = int(time.time()) + ttl_sec
        payload = f"{user_id}:{exp}".encode()
        sig = hmac.new(str(state_secret).encode(), payload, hashlib.sha256).hexdigest()
        state = base64.urlsafe_b64encode(f"{user_id}:{exp}:{sig}".encode()).decode().rstrip("=")
        qs = urllib.parse.urlencode({
            "client_key": self.client_key,
            "scope": TIKTOK_SCOPES,
            "response_type": "code",
            "redirect_uri": self.redirect_uri,
            "state": state,
        })
        return f"{TIKTOK_AUTH_URL}?{qs}"

    @staticmethod
    def state_user_id(state):
        """The user_id a state names, without verifying it — the
        callback uses this to learn who to verify the state for.
        Returns None when the state does not decode."""
        try:
            raw = base64.urlsafe_b64decode(state + "=" * (-len(state) % 4)).decode()
            return raw.split(":")[0] or None
        except Exception:
            return None

    @staticmethod
    def verify_state(state, state_secret, user_id):
        """True only when state decodes, names this user, has not
        expired, and the HMAC matches (constant-time compare)."""
        try:
            raw = base64.urlsafe_b64decode(state + "=" * (-len(state) % 4)).decode()
            uid, exp, sig = raw.split(":")
            if uid != str(user_id) or int(exp) < int(time.time()):
                return False
            expect = hmac.new(str(state_secret).encode(), f"{uid}:{exp}".encode(),
                              hashlib.sha256).hexdigest()
            return hmac.compare_digest(expect, sig)
        except Exception:
            return False

    def _token_request(self, form):
        body = urllib.parse.urlencode(form).encode()
        status, payload, _ = self._http(
            "POST", f"{TIKTOK_API_BASE}/v2/oauth/token/",
            {"Content-Type": "application/x-www-form-urlencoded"}, body)
        if status != 200 or not isinstance(payload, dict) or "access_token" not in payload:
            raise _tiktok_error(payload, status, "TikTok token request failed")
        return payload

    def exchange_code(self, code):
        """Authorization code -> tokens. Returns the raw token dict
        (access_token, refresh_token, expires_in, refresh_expires_in,
        open_id, scope)."""
        self.require_configured()
        return self._token_request({
            "client_key": self.client_key, "client_secret": self.client_secret,
            "code": code, "grant_type": "authorization_code",
            "redirect_uri": self.redirect_uri})

    def refresh_access_token(self, refresh_token):
        """Refresh token -> new tokens. TikTok rotates the refresh
        token on every refresh — the caller must store the new one and
        discard the old."""
        self.require_configured()
        return self._token_request({
            "client_key": self.client_key, "client_secret": self.client_secret,
            "grant_type": "refresh_token", "refresh_token": refresh_token})

    def get_user_info(self, access_token):
        """Best-effort handle lookup. Returns {"open_id", "display_name"}
        or raises TikTokDraftError (401 -> token-expired)."""
        status, payload, _ = self._http(
            "POST", f"{TIKTOK_API_BASE}/v2/user/info/?fields=open_id,display_name,avatar_url",
            {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json; charset=UTF-8"},
            b"{}")
        if status != 200 or not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
            raise _tiktok_error(payload, status, "TikTok user lookup failed")
        user = payload["data"].get("user") or {}
        return {"open_id": user.get("open_id"), "display_name": user.get("display_name")}

    # -- Upload/draft --
    def init_upload(self, access_token, video_size, chunk_size=CHUNK_SIZE):
        """POST /v2/post/publish/inbox/video/init/ (video.upload scope).
        Returns (publish_id, upload_url)."""
        total_chunks = max(1, -(-int(video_size) // int(chunk_size)))
        status, payload, _ = self._http(
            "POST", f"{TIKTOK_API_BASE}/v2/post/publish/inbox/video/init/",
            {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json; charset=UTF-8"},
            json.dumps({"source_info": {"source": "FILE_UPLOAD"},
                        "video_size": int(video_size), "chunk_size": int(chunk_size),
                        "total_chunk_count": total_chunks}).encode())
        if status != 200 or not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
            raise _tiktok_error(payload, status, "TikTok upload init failed")
        data = payload["data"]
        publish_id, upload_url = data.get("publish_id"), data.get("upload_url")
        if not publish_id or not upload_url:
            raise TikTokDraftError(KIND_TIKTOK_ERROR, "TikTok upload init failed: no publish_id or upload_url came back")
        return publish_id, upload_url

    def upload_file(self, upload_url, path, chunk_size=CHUNK_SIZE):
        """PUT the file to TikTok in chunks. One PUT per chunk with
        Content-Range: bytes <start>-<end>/<total>. Any non-2xx PUT
        fails the whole upload (the worker retries the job, not the
        chunk — TikTok's upload_url is single-use per init)."""
        total = os.path.getsize(path)
        with open(path, "rb") as f:
            start = 0
            while start < total:
                chunk = f.read(chunk_size)
                end = start + len(chunk) - 1
                status, payload, _ = self._http(
                    "PUT", upload_url,
                    {"Content-Range": f"bytes {start}-{end}/{total}",
                     "Content-Type": "video/mp4"}, chunk)
                if status not in (200, 201):
                    raise _tiktok_error(payload, status, "TikTok video upload failed")
                start = end + 1


# --- Token storage (tiktok_connections, VPS only) -----------------------

def _set_user_context(cur, user_id):
    cur.execute("SELECT set_config('app.current_user_id', %s, true)", (str(user_id),))
    cur.execute("SELECT set_config('app.is_admin', 'false', true)")


def load_connection(conn, user_id):
    """Return the stored TikTok connection row for this user, or None.
    Tokens are read server-side only, under the caller's own user
    context — they never leave this process."""
    with conn.cursor() as cur:
        _set_user_context(cur, user_id)
        try:
            cur.execute("SELECT open_id, display_name, access_token, refresh_token, "
                        "access_expires_at, refresh_expires_at FROM tiktok_connections "
                        "WHERE user_id=%s", (user_id,))
            row = cur.fetchone()
        except Exception as e:
            # Table not migrated yet (deploy order: migration first, but
            # /tiktok/status must degrade instead of 500ing the app).
            if "does not exist" in str(e):
                conn.rollback()
                return None
            raise
    if not row:
        return None
    return {"open_id": row[0], "display_name": row[1], "access_token": row[2],
            "refresh_token": row[3], "access_expires_at": row[4],
            "refresh_expires_at": row[5]}


def save_connection(conn, user_id, tokens, display_name=None):
    """Insert/update the caller's TikTok tokens after an OAuth exchange
    or a refresh. A rotated refresh token replaces the old one — the
    old value stops working the moment TikTok issues the new one."""
    import datetime
    now = datetime.datetime.now(datetime.timezone.utc)
    access_exp = now + datetime.timedelta(seconds=int(tokens.get("expires_in") or 86400))
    refresh_exp = now + datetime.timedelta(seconds=int(tokens.get("refresh_expires_in") or 0)) \
        if tokens.get("refresh_expires_in") else None
    with conn.cursor() as cur:
        _set_user_context(cur, user_id)
        cur.execute(
            """INSERT INTO tiktok_connections (user_id, open_id, display_name, access_token,
                                              refresh_token, access_expires_at, refresh_expires_at, scope)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT (user_id) DO UPDATE SET
                 open_id=EXCLUDED.open_id, display_name=EXCLUDED.display_name,
                 access_token=EXCLUDED.access_token, refresh_token=EXCLUDED.refresh_token,
                 access_expires_at=EXCLUDED.access_expires_at,
                 refresh_expires_at=EXCLUDED.refresh_expires_at,
                 scope=EXCLUDED.scope, updated_at=now()""",
            (user_id, tokens.get("open_id"), display_name,
             tokens.get("access_token"), tokens.get("refresh_token"),
             access_exp, refresh_exp, tokens.get("scope")))
    conn.commit()


def clear_access_token(conn, user_id):
    """Forget the access token after a failed refresh (token-expired):
    the stored refresh token is dead too, so the user must reconnect.
    The row stays so /tiktok/status can still say "not connected"
    instead of "not set up"."""
    with conn.cursor() as cur:
        _set_user_context(cur, user_id)
        cur.execute("UPDATE tiktok_connections SET access_token=NULL, refresh_token=NULL "
                    "WHERE user_id=%s", (user_id,))
    conn.commit()


def drafts_used_today(conn, user_id):
    """Pending inbox drafts in the last 24h, by TikTok's own
    definition: drafts sent (posted_by='api') and not yet finished
    in-app. A draft stops counting once the creator publishes it and
    attaches the live link (PATCH /external_posts/<id> replaces the
    publish_id platform_post_id with a tiktok.com URL)."""
    with conn.cursor() as cur:
        _set_user_context(cur, user_id)
        try:
            cur.execute(
                """SELECT count(*) FROM external_posts
                   WHERE user_id=%s AND platform='tiktok' AND posted_by='api'
                   AND posted_at >= now() - interval '24 hours'
                   AND platform_post_id NOT LIKE '%tiktok.com%'""", (user_id,))
            row = cur.fetchone()
        except Exception as e:
            if "does not exist" in str(e):
                conn.rollback()
                return 0
            raise
    return int(row[0]) if row else 0


def connection_status(conn, user_id, config, client=None):
    """What GET /tiktok/status returns (snake_case keys, exactly what
    the frontend's getTikTokConnection reads). connected is true only
    when a refresh token is stored and not yet expired — the worker
    refreshes the access token on demand, so an expired access token
    alone does not disconnect the account.

    This is a read-only report, so it degrades instead of raising:
    a DB hiccup reading the stored connection or the drafts count
    reports "not connected / 0 used" (and logs the traceback) instead
    of 500ing the app's Post screen. 2026-12-09: the live check
    surfaced a bare "tuple index out of range" instead of a clean
    not-configured state. The send path keeps its own strict reads —
    only this report degrades. A naive expiry from the DB (timestamp
    without tz) is read as UTC rather than crashing the compare."""
    import datetime
    import traceback
    client = client or _client_from_config(config)
    configured = bool(client.configured)
    try:
        row = load_connection(conn, user_id) if configured else None
    except Exception:
        traceback.print_exc()
        row = None
    connected = False
    handle = None
    if row and row.get("refresh_token"):
        exp = row.get("refresh_expires_at")
        if exp is not None and getattr(exp, "tzinfo", None) is None:
            exp = exp.replace(tzinfo=datetime.timezone.utc)
        if exp is None or exp > datetime.datetime.now(datetime.timezone.utc):
            connected = True
            handle = row.get("display_name")
    try:
        used = drafts_used_today(conn, user_id)
    except Exception:
        traceback.print_exc()
        used = 0
    return {"deployed": True, "configured": configured, "connected": connected,
            "handle": handle, "drafts_used_today": used,
            "drafts_remaining": max(0, TIKTOK_DRAFT_DAILY_LIMIT - used)}


def _client_from_config(config):
    return TikTokClient(getattr(config, "tiktok_client_key", ""),
                        getattr(config, "tiktok_client_secret", ""),
                        getattr(config, "tiktok_redirect_uri", "")
                        or (getattr(config, "public_base_url", "") + "/tiktok/oauth/callback"
                            if getattr(config, "public_base_url", "") else ""))


def _valid_access_token(conn, user_id, client):
    """Return a working access token for this user, refreshing it when
    it is expired or about to expire (60s buffer). Raises
    TikTokDraftError not-connected / token-expired. Stores rotated
    tokens before returning."""
    import datetime
    row = load_connection(conn, user_id)
    if not row or not row.get("refresh_token"):
        raise TikTokDraftError(KIND_NOT_CONNECTED, "TikTok is not connected — connect it once and drafts will send from here.")
    now = datetime.datetime.now(datetime.timezone.utc)
    exp = row.get("access_expires_at")
    aware_exp = exp if exp is None or exp.tzinfo is not None else exp.replace(tzinfo=datetime.timezone.utc)
    if row.get("access_token") and (aware_exp is None or aware_exp > now + datetime.timedelta(seconds=60)):
        return row["access_token"]
    try:
        tokens = client.refresh_access_token(row["refresh_token"])
    except TikTokDraftError as e:
        if e.kind == KIND_TOKEN_EXPIRED:
            clear_access_token(conn, user_id)
        raise
    save_connection(conn, user_id, tokens, display_name=row.get("display_name"))
    return tokens["access_token"]


# --- Worker: execute one tiktok_draft job ------------------------------

def _log_non_swap_draft(conn, user_id, cleaned, publish_id, flip, asset_id=None,
                        asset_brand_id=None):
    """Log an asset or video_url inbox draft.

    render_id is NULL (there is no render). cta_keyword is NULL when
    the caller omitted it. An asset draft is filed under that asset's
    brand when the caller owns it; otherwise, and for every video_url
    draft, it is filed under the per-user Default brand — the same
    filing record_external_post uses for a brandless swap_ugc post.
    The INSERT lists asset_id, which the swap_ugc INSERT does not, so
    the original post-log SQL is unchanged.
    """
    from app import step6 as s6
    with conn.cursor() as cur:
        s6.set_user_context(cur, user_id, False)
        brand_id = None
        if asset_brand_id and s6._check_brand(cur, asset_brand_id, user_id):
            brand_id = str(asset_brand_id)
        if not brand_id:
            brand_id = s6._get_or_create_default_brand(cur, user_id)
        try:
            cur.execute(
                """INSERT INTO external_posts (user_id, brand_id, render_id, platform, platform_post_id, cta_keyword, posted_by, acqr_tag, ads_only, flip, asset_id)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                (user_id, brand_id, None, "tiktok", publish_id, cleaned.get("cta_keyword"),
                 "api", cleaned.get("acqr_tag"), False, flip, asset_id))
            out = cur.fetchone()
        except Exception as e:
            conn.rollback()
            raise ValueError(f"external_post failed (likely duplicate cta_keyword for this brand): {e}")
    conn.commit()
    return str(out[0])


def _reuse_logged_draft(conn, user_id, cleaned, render_id, asset_id):
    """The external_posts row a retry should reuse after a duplicate
    CTA, or None. A missing CTA cannot collide (Postgres unique allows
    multiple NULLs), so there is nothing to reuse."""
    cta = cleaned.get("cta_keyword")
    if not cta:
        return None
    with conn.cursor() as cur:
        _set_user_context(cur, user_id)
        if cleaned["source"] == "swap_ugc":
            cur.execute("SELECT id FROM external_posts WHERE user_id=%s AND render_id=%s "
                        "AND cta_keyword=%s AND posted_by='api' ORDER BY posted_at DESC LIMIT 1",
                        (user_id, render_id, cta))
        elif asset_id:
            cur.execute("SELECT id FROM external_posts WHERE user_id=%s AND asset_id=%s "
                        "AND cta_keyword=%s AND posted_by='api' ORDER BY posted_at DESC LIMIT 1",
                        (user_id, asset_id, cta))
        else:
            cur.execute("SELECT id FROM external_posts WHERE user_id=%s AND render_id IS NULL "
                        "AND asset_id IS NULL AND cta_keyword=%s AND posted_by='api' "
                        "ORDER BY posted_at DESC LIMIT 1",
                        (user_id, cta))
        existing = cur.fetchone()
    return str(existing[0]) if existing else None


def execute_tiktok_draft(conn, storage, user_id, payload, job_id=None, config=None,
                         client=None, ffmpeg="ffmpeg", run=None, download=None):
    """Run a tiktok_draft job (worker-side only, never in a request
    handler). Resolves the caller's video (swap render, owned asset, or
    a downloaded video_url), enforces the 5-pending daily limit,
    refreshes the TikTok token, optionally hflips a temp copy, uploads
    it as an inbox draft, and logs the external_posts row
    (posted_by='api', platform_post_id=publish_id, ads_only=false, flip
    stored). Returns {"publish_id", "external_post_id", "render_id",
    "asset_id", "source", "flip", "status": "sent"}. render_id is null
    for asset and video_url; asset_id is null except for source=asset.

    The stored render or asset is never modified: flip=true uploads a
    temp copy, and a downloaded video_url lives only inside the temp
    dir. Both are deleted when this returns, including on failure.
    `download` is injectable (url, tmpdir) -> path so tests never fetch.
    """
    from app import step6 as s6
    config = config or _default_config()
    client = client or _client_from_config(config)
    download = download or download_draft_video
    try:
        cleaned = validate_draft_request(payload)
    except ValueError as e:
        # A bad body never succeeds on retry. The route already 400s
        # these; this covers a payload that reached the worker anyway.
        raise TikTokDraftError(KIND_INVALID_SOURCE, str(e))
    source = cleaned["source"]
    flip = cleaned["flip"]
    render_id = cleaned.get("render_id")
    asset_id = cleaned.get("asset_id")
    asset_brand_id = None
    storage_path = None
    # Ownership first, before any TikTok call and before a download.
    # swap_ugc: the render must belong to the caller. asset: an active
    # video asset the caller owns. video_url has no row to check.
    with conn.cursor() as cur:
        _set_user_context(cur, user_id)
        if source == "swap_ugc":
            cur.execute("SELECT file_path FROM renders WHERE id=%s AND user_id=%s",
                        (render_id, user_id))
            row = cur.fetchone()
            if not row or not row[0]:
                raise TikTokDraftError(KIND_TIKTOK_ERROR, "render not found for this user")
            storage_path = row[0]
        elif source == "asset":
            row = s6._check_asset_owner(cur, asset_id, user_id)
            err = asset_row_error(row)
            if err:
                raise TikTokDraftError(KIND_INVALID_SOURCE, err)
            storage_path = row[8]
            asset_brand_id = row[1]
            asset_id = str(row[0])
    if drafts_used_today(conn, user_id) >= TIKTOK_DRAFT_DAILY_LIMIT:
        raise TikTokDraftError(KIND_LIMIT_REACHED, "Draft limit reached — TikTok allows at most 5 pending inbox drafts in 24 hours. Finish a pending draft in the TikTok app first, then send another.")
    client.require_configured()
    access_token = _valid_access_token(conn, user_id, client)
    with tempfile.TemporaryDirectory() as tmp:
        if source == "video_url":
            src = download(cleaned["video_url"], tmp)
            missing = "video_url download is missing"
        elif source == "swap_ugc":
            src = storage.get_path(storage_path)
            missing = "render file not found on backend storage"
        else:
            src = storage.get_path(storage_path)
            missing = "asset file not found on backend storage"
        assert_local_video(src, missing_message=missing)
        upload_path, _flipped = prepare_upload_file(src, flip, tmp, ffmpeg=ffmpeg, run=run)
        size = os.path.getsize(upload_path)
        publish_id, upload_url = client.init_upload(access_token, size)
        client.upload_file(upload_url, upload_path)
    # Log the draft. posted_by='api', platform_post_id is the TikTok
    # publish_id (not a post link — the creator finishes it in-app).
    # A worker retry after a successful log hits the (brand, cta)
    # unique key; reuse the existing row instead of failing the job —
    # the draft is already in the inbox either way. The temp download
    # and any flipped copy are already gone with the temp dir.
    try:
        if source == "swap_ugc":
            out = s6.record_external_post(
                conn, user_id, None, render_id, "tiktok", publish_id,
                cleaned["cta_keyword"], posted_by="api", acqr_tag=cleaned["acqr_tag"],
                source="swap_ugc", flip=flip, ads_only=False)
            external_post_id = out["external_post_id"]
        else:
            external_post_id = _log_non_swap_draft(
                conn, user_id, cleaned, publish_id, flip,
                asset_id=asset_id, asset_brand_id=asset_brand_id)
    except ValueError as e:
        if "duplicate" not in str(e).lower():
            raise
        external_post_id = _reuse_logged_draft(conn, user_id, cleaned, render_id, asset_id)
        if not external_post_id:
            raise
    return {"publish_id": publish_id, "external_post_id": external_post_id,
            "render_id": render_id if source == "swap_ugc" else None,
            "asset_id": asset_id if source == "asset" else None,
            "source": source, "flip": flip, "status": "sent"}


def _default_config():
    from app.config import CONFIG
    return CONFIG
