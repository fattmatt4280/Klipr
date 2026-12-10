"""Wan 3.0 video generation (Dajavue, 2026-12-10) — VPS side.

One endpoint, one job kind, no new infrastructure:

  POST /wan/generate (user token only) — prompt + optional
  first-frame / reference images, enqueues a `wan_video` job; poll
  GET /jobs, download the finished MP4 via
  GET /renders/<render_id>/file.
  Worker kind `wan_video` (this module) — creates the async Wan
  task, polls it to completion, downloads the MP4, and stores it as
  a new finished_video asset + render row, exactly like /merge.

Why Wan: Seedance rejects real-person reference images and Kling
was delisted from OpenRouter; Wan 3.0 is the likeness route — its
reference-based generation holds a face from reference images, and
it is cheaper per second than Seedance. Matt picked it Dec 10, 2026
("Kling sucks"). Model is standard wan3.0-video, NOT
wan3.0-video-prime (Prime is the faster tier, ~40% more, same
capabilities).

API surface used (Qwen Cloud docs, docs.qwencloud.com, checked
2026-12-10 — the key was created on Qwen Cloud, home.qwencloud.com,
NOT in the Model Studio console, so the Qwen Cloud host is used,
not the Model Studio {WorkspaceId} host):
  POST https://ap-southeast-1.maas.qwencloudapi.com/api/v1/services/aigc/video-generation/video-synthesis
    headers: Authorization: Bearer <key>, Content-Type: application/json,
    X-DashScope-Async: enable (required — without it the API refuses
    synchronous calls)
    body: {"model": "wan3.0-video",
           "input": {"prompt": ..., "media": [{"type": ..., "url": ...}]},
           "parameters": {"resolution": "720P", "ratio": "adaptive",
                          "duration": 5, "audio": true, "seed": -1,
                          "watermark": false, "prompt_extend": true}}
    -> {"output": {"task_id": ..., "task_status": "PENDING"},
        "request_id": ...}
  GET https://ap-southeast-1.maas.qwencloudapi.com/api/v1/tasks/{task_id}
    headers: Authorization: Bearer <key>
    -> {"output": {"task_status": "SUCCEEDED",
                   "video_url": ..., "usage": {...}}}
       task_status: PENDING -> RUNNING -> SUCCEEDED / FAILED
       (CANCELED / UNKNOWN = expired or invalid task)
       video_url is an MP4 valid 24 hours — download promptly.
  Media types (input.media): first_frame (max 1), last_frame
  (max 1), reference_image (max 10, each <= 20 MB), reference_video,
  reference_audio, file, link. reference_* and first/last_frame are
  mutually exclusive in one request. url is a public HTTPS URL or a
  Base64 data URI (data:{MIME};base64,...). There is no top-level
  first_frame / reference_images field in this API.
  The task type is set by the media, not by switching models.

Regions: the host carries only the region id
({region}.maas.qwencloudapi.com) — no WorkspaceId in the URL; the
API key identifies the workspace. The key only works against its
own region's host (a key from one region 401s on another's).
WAN_BASE_URL (config) is the base for the key's region — Singapore
default, e.g. us-east-1.maas.qwencloudapi.com for a US-region key.
The model, endpoint and key must all belong to the same region.

Pricing (Qwen Cloud model page, International scope / Singapore):
480P $0.05/s, 720P $0.10/s, 1080P $0.20/s. Billable seconds are
input video + output video (reference images/audio/files/links are
not billed; only reference *video* seconds count). Audio on/off
does not change the price. The API defaults resolution to 1080P —
this module defaults to 720P instead, so a caller who forgets the
parameter does not silently pay double. Failed requests are not
billed. Singapore has a 30-second free quota for wan3.0-video
(90 days, one-off; Prime has none); other regions have no free
quota. Poll every ~15s; never re-create a task to check it — a
retry resumes the stored wan_task_id instead of creating a second
task (a second create would bill twice).

Images in v1 come only from the caller's own library assets
(first_frame_asset_id / reference_image_asset_ids, kinds "photo"
or "reference_image", active) — never raw URLs from the request
body. The worker reads the files from storage and sends them as
Base64 data URIs, so reference photos never need a public URL and
the user_id-from-token stays the only ownership boundary. A
reference photo the app wants to use is uploaded first via
POST /assets, then named here.

Stdlib only (urllib), no new deps. All Wan HTTP goes through an
injectable `http` callable and the poll sleep is injectable, so the
tests run with no network, no spend, and no real key — a live call
is NEVER made by a test. The API key is never returned to the
browser, never logged, and never appears in an error message.
"""
import base64
import hashlib
import json
import os
import tempfile
import time
import urllib.error
import urllib.request
import uuid

WAN_MODEL = "wan3.0-video"
WAN_CREATE_PATH = "/services/aigc/video-generation/video-synthesis"
WAN_TASK_PATH = "/tasks"

# Limits (API limits, from the Qwen Cloud create-task reference).
MAX_PROMPT_CHARS = 20000
MIN_DURATION_SEC = 2
MAX_DURATION_SEC = 30
DEFAULT_DURATION_SEC = 5
RESOLUTIONS = ("480P", "720P", "1080P")
DEFAULT_RESOLUTION = "720P"  # the API defaults to 1080P — do not inherit that cost
RATIOS = ("adaptive", "21:9", "16:9", "4:3", "1:1", "3:4", "9:16")
DEFAULT_RATIO = "adaptive"
MAX_REFERENCE_IMAGES = 10
MAX_IMAGE_BYTES = 20 * 1024 * 1024  # per reference image, per the API
IMAGE_MIME_BY_EXT = {"jpg": "image/jpeg", "jpeg": "image/jpeg",
                     "png": "image/png", "webp": "image/webp"}
IMAGE_ASSET_KINDS = ("photo", "reference_image")
POLL_INTERVAL_SEC = 15
POLL_TIMEOUT_SEC = 1800  # 30 min: a Wan render takes minutes, not seconds

# Error kinds — the worker maps these (see worker.py): terminal kinds
# fail the job outright, transient kinds keep the normal retry path.
KIND_NOT_CONFIGURED = "not-configured"
KIND_INVALID_REQUEST = "invalid-request"
KIND_TASK_FAILED = "task-failed"
KIND_API_ERROR = "api-error"  # transient: 5xx / 429 / network
KIND_TIMEOUT = "timeout"  # poll ran out; the task may still finish
KIND_DOWNLOAD_FAILED = "download-failed"  # transient: retry re-downloads


class WanError(Exception):
    """A Wan failure with a worker-mappable kind."""

    def __init__(self, kind, message):
        super().__init__(message)
        self.kind = kind
        self.message = message


def _uuid_str(value):
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, AttributeError, TypeError):
        return None


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def validate_wan_request(body):
    """Validate a POST /wan/generate body. Returns a cleaned dict:
    {"prompt", "duration", "resolution", "ratio", "audio", "seed",
    "watermark", "prompt_extend", "mode",
    "first_frame_asset_id", "last_frame_asset_id",
    "reference_image_asset_ids"}.
    mode is "text" (prompt only), "first_frame" (first_frame, plus
    an optional last_frame) or "reference" (reference images).
    Raises ValueError on anything malformed. Ownership and existence
    are checked by the handler/worker, not here."""
    if not isinstance(body, dict):
        raise ValueError("request body must be a JSON object")
    prompt = body.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("prompt is required")
    prompt = prompt.strip()
    if len(prompt) > MAX_PROMPT_CHARS:
        raise ValueError(f"prompt must be <= {MAX_PROMPT_CHARS} characters")
    duration = body.get("duration", DEFAULT_DURATION_SEC)
    if not _is_int(duration) or not MIN_DURATION_SEC <= duration <= MAX_DURATION_SEC:
        raise ValueError(f"duration must be an integer {MIN_DURATION_SEC}-{MAX_DURATION_SEC} (seconds)")
    resolution = body.get("resolution", DEFAULT_RESOLUTION)
    if resolution not in RESOLUTIONS:
        raise ValueError("resolution must be '480P', '720P' or '1080P'")
    ratio = body.get("ratio", DEFAULT_RATIO)
    if ratio not in RATIOS:
        raise ValueError("ratio must be one of 'adaptive', '21:9', '16:9', '4:3', '1:1', '3:4', '9:16'")
    audio = body.get("audio", True)
    if not isinstance(audio, bool):
        raise ValueError("audio must be a boolean when given")
    seed = body.get("seed", -1)
    if not _is_int(seed) or seed < -1:
        raise ValueError("seed must be -1 (random) or a non-negative integer")
    watermark = body.get("watermark", False)
    if not isinstance(watermark, bool):
        raise ValueError("watermark must be a boolean when given")
    prompt_extend = body.get("prompt_extend", True)
    if not isinstance(prompt_extend, bool):
        raise ValueError("prompt_extend must be a boolean when given")
    first_frame_asset_id = _uuid_str(body.get("first_frame_asset_id")) \
        if body.get("first_frame_asset_id") is not None else None
    if body.get("first_frame_asset_id") is not None and not first_frame_asset_id:
        raise ValueError("first_frame_asset_id must be a uuid when given")
    last_frame_asset_id = _uuid_str(body.get("last_frame_asset_id")) \
        if body.get("last_frame_asset_id") is not None else None
    if body.get("last_frame_asset_id") is not None and not last_frame_asset_id:
        raise ValueError("last_frame_asset_id must be a uuid when given")
    if last_frame_asset_id and not first_frame_asset_id:
        raise ValueError("last_frame_asset_id requires first_frame_asset_id")
    ref_ids = body.get("reference_image_asset_ids") or []
    if not isinstance(ref_ids, list):
        raise ValueError("reference_image_asset_ids must be a list when given")
    cleaned_refs = []
    for rid in ref_ids:
        uid = _uuid_str(rid)
        if not uid:
            raise ValueError("reference_image_asset_ids must contain uuids")
        cleaned_refs.append(uid)
    if len(cleaned_refs) > MAX_REFERENCE_IMAGES:
        raise ValueError(f"at most {MAX_REFERENCE_IMAGES} reference images")
    if len(set(cleaned_refs)) != len(cleaned_refs):
        raise ValueError("reference_image_asset_ids must not contain duplicates")
    if (first_frame_asset_id or last_frame_asset_id) and cleaned_refs:
        raise ValueError("first_frame/last_frame and reference images are mutually exclusive")
    if first_frame_asset_id:
        mode = "first_frame"
    elif cleaned_refs:
        mode = "reference"
    else:
        mode = "text"
    return {"prompt": prompt, "duration": duration, "resolution": resolution,
            "ratio": ratio, "audio": audio, "seed": seed,
            "watermark": watermark, "prompt_extend": prompt_extend,
            "mode": mode, "first_frame_asset_id": first_frame_asset_id,
            "last_frame_asset_id": last_frame_asset_id,
            "reference_image_asset_ids": cleaned_refs}


def build_wan_blueprint():
    """Synthesized blueprint for the one-project-per-generation row
    (same shape as merge's, recipe_name "wan_video"). Duration is
    unknown at enqueue time — the worker records it — so length is
    0; the render row and the job result carry the real duration."""
    return {
        "hook_type": "wan_video",
        "first_frame": "",
        "shot_list": [{"role": "clip", "duration": 0}],
        "length": 0,
        "cta": "",
        "music": "",
        "recipe_name": "wan_video",
    }


def build_create_body(cleaned, media):
    """The JSON body for the Wan create-task call, from a validated
    request and a media list of {"type", "url"} dicts (built by the
    worker from the caller's image assets)."""
    body = {"model": WAN_MODEL,
            "input": {"prompt": cleaned["prompt"]},
            "parameters": {"resolution": cleaned["resolution"],
                           "ratio": cleaned["ratio"],
                           "duration": cleaned["duration"],
                           "audio": cleaned["audio"],
                           "seed": cleaned["seed"],
                           "watermark": cleaned["watermark"],
                           "prompt_extend": cleaned["prompt_extend"]}}
    if media:
        body["input"]["media"] = media
    return body


# --- HTTP ---------------------------------------------------------------

def _default_http(method, url, headers=None, body=None):
    """One stdlib HTTP call. Returns (status, parsed_json_or_None, raw_bytes).
    Never raises for an HTTP error status — the caller maps it."""
    req = urllib.request.Request(url, data=body, method=method,
                                 headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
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


def _api_error(payload, status, default):
    """Pull (code, message) out of the Wan error shapes — top-level
    {"code", "message"} or nested {"output": {"code", "message"}} —
    and map to a WanError kind. 401/403 is a key/region problem
    (terminal — the key or WAN_BASE_URL is wrong, retrying cannot
    fix it). 429/5xx is transient. Any other 4xx on create means the
    request itself is bad (terminal)."""
    code, message = "", ""
    if isinstance(payload, dict):
        code = str(payload.get("code") or "")
        message = str(payload.get("message") or "")
        if (not code or not message) and isinstance(payload.get("output"), dict):
            out = payload["output"]
            code = code or str(out.get("code") or "")
            message = message or str(out.get("message") or "")
    message = message or default
    if status in (401, 403):
        detail = f" ({message})" if message != default else ""
        return WanError(KIND_NOT_CONFIGURED,
                        "Wan API rejected the key — check WAN_API_KEY and that "
                        f"its region matches WAN_BASE_URL.{detail}")
    if status == 429 or status >= 500:
        return WanError(KIND_API_ERROR, f"Wan API unavailable (HTTP {status}): {message}")
    return WanError(KIND_INVALID_REQUEST, f"Wan API refused the request (HTTP {status}): {message}")


class WanClient:
    """Thin Wan 3.0 client. `http` is injectable for tests:
    http(method, url, headers, body_bytes) -> (status, parsed_json, raw).
    `sleep` is injectable so tests never wait out a real poll interval.
    The API key is held only here and is never included in an error
    message, a log line, or a returned payload."""

    def __init__(self, api_key, base_url, http=None, sleep=None):
        self.api_key = api_key or ""
        self.base_url = (base_url or "").rstrip("/")
        self._http = http or _default_http
        self._sleep = sleep or time.sleep

    @property
    def configured(self):
        return bool(self.api_key and self.base_url)

    def require_configured(self):
        if not self.configured:
            raise WanError(KIND_NOT_CONFIGURED,
                           "Wan video is not configured on this server — "
                           "the API key still needs adding.")

    def _headers(self, async_enable=False):
        headers = {"Authorization": f"Bearer {self.api_key}",
                   "Content-Type": "application/json"}
        if async_enable:
            headers["X-DashScope-Async"] = "enable"
        return headers

    def create_task(self, cleaned, media):
        """POST the create-task call. Returns the task_id. The caller
        must persist it before polling — a retry resumes the stored
        task instead of creating a second (billable) one."""
        self.require_configured()
        url = f"{self.base_url}{WAN_CREATE_PATH}"
        status, payload, _ = self._http(
            "POST", url, self._headers(async_enable=True),
            json.dumps(build_create_body(cleaned, media)).encode())
        if status != 200 or not isinstance(payload, dict) \
                or not isinstance(payload.get("output"), dict):
            raise _api_error(payload, status, "Wan task creation failed")
        task_id = payload["output"].get("task_id")
        if not task_id:
            raise WanError(KIND_INVALID_REQUEST,
                           "Wan task creation failed: no task_id came back")
        return str(task_id)

    def get_task(self, task_id):
        """GET one task's current output dict. Raises WanError on an
        HTTP failure (401/403 -> not-configured, 5xx -> api-error)."""
        self.require_configured()
        url = f"{self.base_url}{WAN_TASK_PATH}/{task_id}"
        status, payload, _ = self._http(
            "GET", url, {"Authorization": f"Bearer {self.api_key}"}, None)
        if status != 200 or not isinstance(payload, dict) \
                or not isinstance(payload.get("output"), dict):
            raise _api_error(payload, status, "Wan task lookup failed")
        return payload["output"]

    def poll_task(self, task_id, timeout_sec=POLL_TIMEOUT_SEC,
                  interval_sec=POLL_INTERVAL_SEC):
        """Poll until the task succeeds or fails. Returns the success
        output dict (task_status SUCCEEDED, video_url, usage). A
        FAILED / CANCELED / UNKNOWN task raises task-failed with the
        API's code and message — the same inputs would fail again, so
        the worker must not retry it. A poll that runs out the clock
        raises timeout; the task may still be running server-side,
        and a worker retry resumes it by task_id."""
        self.require_configured()
        deadline = time.time() + timeout_sec
        while True:
            output = self.get_task(task_id)
            status = output.get("task_status")
            if status == "SUCCEEDED":
                if not output.get("video_url"):
                    raise WanError(KIND_TASK_FAILED,
                                   "Wan task succeeded but returned no video_url")
                return output
            if status in ("FAILED", "CANCELED", "UNKNOWN"):
                code = output.get("code") or ""
                message = output.get("message") or "task did not complete"
                raise WanError(KIND_TASK_FAILED,
                               f"Wan task {str(status).lower()}: {message}"
                               + (f" ({code})" if code else ""))
            if time.time() >= deadline:
                raise WanError(KIND_TIMEOUT,
                               "Wan task did not finish in time — it may "
                               "still be running; a retry resumes it by task_id")
            self._sleep(interval_sec)

    def generate(self, cleaned, media, timeout_sec=POLL_TIMEOUT_SEC,
                 interval_sec=POLL_INTERVAL_SEC):
        """Create + poll. Returns (task_id, success_output)."""
        task_id = self.create_task(cleaned, media)
        return task_id, self.poll_task(task_id, timeout_sec, interval_sec)

    def download_video(self, video_url, dest_path):
        """Download the finished MP4 (video_url is valid 24h) to
        dest_path. The URL is a plain public link — no auth header.
        Raises download-failed (transient) on any non-200 or empty
        body, so a worker retry re-downloads instead of re-creating
        the task."""
        status, _parsed, raw = self._http("GET", video_url, {}, None)
        if status != 200 or not raw:
            raise WanError(KIND_DOWNLOAD_FAILED,
                           f"Wan video download failed (HTTP {status})")
        with open(dest_path, "wb") as f:
            f.write(raw)
        return dest_path


# --- Worker: execute one wan_video job -----------------------------------

def _image_data_uri(local_path):
    """Read one image file and return a Base64 data URI for the Wan
    media array. Extension decides the MIME (jpg/jpeg/png/webp only);
    files over MAX_IMAGE_BYTES are refused — the API caps each
    reference image at 20 MB."""
    ext = (local_path.rsplit(".", 1)[-1].lower() if "." in local_path else "")
    mime = IMAGE_MIME_BY_EXT.get(ext)
    if not mime:
        raise WanError(KIND_INVALID_REQUEST,
                       f"reference image must be jpg, png or webp, got .{ext or '?'}")
    size = os.path.getsize(local_path)
    if size > MAX_IMAGE_BYTES:
        raise WanError(KIND_INVALID_REQUEST,
                       f"reference image is {size} bytes, "
                       f"v1 limit is {MAX_IMAGE_BYTES} bytes")
    with open(local_path, "rb") as f:
        encoded = base64.b64encode(f.read()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def _client_from_config(config, http=None, sleep=None):
    return WanClient(getattr(config, "wan_api_key", ""),
                     getattr(config, "wan_base_url", ""), http=http, sleep=sleep)


def _default_config():
    from app.config import CONFIG
    return CONFIG


def execute_wan_video(conn, storage, user_id, payload, job_id=None,
                      config=None, client=None, sleep=None):
    """Worker-side execution of one wan_video job. Re-validates
    everything server-side, resolves the caller's image assets into
    Base64 data URIs, creates the Wan task (or resumes the stored
    wan_task_id when this is a retry — never creates a second task
    for the same job), polls to completion, downloads the MP4, and
    stores it as a finished_video asset + render row exactly like
    /merge does. Returns the render dict for the job result. Raises
    on any failure; the worker marks the job failed and no partial
    render row is left behind (DB writes happen once, after the
    download)."""
    from app import step6 as s6
    from app import dub

    user_id = str(user_id)
    config = config or _default_config()
    client = client or _client_from_config(config, sleep=sleep)
    cleaned = validate_wan_request(payload)
    project_id = str(payload.get("project_id") or "")
    if not project_id:
        raise WanError(KIND_INVALID_REQUEST, "wan job missing project_id")
    brand_id = str(payload.get("brand_id") or "")
    if not brand_id:
        raise WanError(KIND_INVALID_REQUEST, "wan job missing brand_id")
    client.require_configured()

    # Resolve the image assets: owned by this user, active, and an
    # image kind. The files are read from storage here, in the
    # worker — never in the request handler.
    media = []
    asset_paths = []
    if cleaned["first_frame_asset_id"]:
        asset_paths.append(("first_frame", cleaned["first_frame_asset_id"]))
    if cleaned["last_frame_asset_id"]:
        asset_paths.append(("last_frame", cleaned["last_frame_asset_id"]))
    for rid in cleaned["reference_image_asset_ids"]:
        asset_paths.append(("reference_image", rid))
    with conn.cursor() as cur:
        s6.set_user_context(cur, user_id, False)
        for media_type, asset_id in asset_paths:
            row = s6._check_asset_owner(cur, asset_id, user_id)
            if not row:
                raise WanError(KIND_INVALID_REQUEST,
                               f"image asset not found or not owned: {asset_id}")
            if row[2] not in IMAGE_ASSET_KINDS:
                raise WanError(KIND_INVALID_REQUEST,
                               f"wan images need a photo or reference_image asset, "
                               f"got kind={row[2]} for asset {asset_id}")
            if row[7] != "active":
                raise WanError(KIND_INVALID_REQUEST,
                               f"image asset is not active (status={row[7]}): {asset_id}")
            media.append({"type": media_type,
                          "storage_path": row[8]})
    conn.rollback()

    for item in media:
        local_path = storage.get_path(item.pop("storage_path"))
        if not os.path.exists(local_path):
            raise WanError(KIND_INVALID_REQUEST,
                           "image asset file not found on backend storage")
        item["url"] = _image_data_uri(local_path)

    # Create once, resume on retry: the task_id is persisted into
    # the job payload before polling starts, so a worker retry after
    # a poll timeout or a download failure resumes this task instead
    # of creating (and billing) a second one.
    task_id = payload.get("wan_task_id")
    if task_id:
        output = client.poll_task(str(task_id))
    else:
        task_id, output = client.generate(cleaned, media)
        if job_id:
            import app.queue as queue
            queue.set_result(conn, job_id,
                             {"wan_task_id": task_id, "model": WAN_MODEL})
    video_url = output.get("video_url")
    usage = output.get("usage") or {}

    render_id = str(uuid.uuid4())
    with tempfile.TemporaryDirectory() as tmp:
        video_filename = f"wan-{uuid.uuid4().hex[:8]}.mp4"
        video_tmp = os.path.join(tmp, video_filename)
        client.download_video(video_url, video_tmp)
        with open(video_tmp, "rb") as f:
            video_hash = hashlib.sha256(f.read()).hexdigest()
        rel_path = storage.put(user_id, brand_id, "finished_video",
                               video_filename, video_tmp)
    duration = dub.probe_duration(storage.get_path(rel_path))
    if not duration:
        duration = float(usage.get("output_video_duration") or 0) \
            or float(cleaned["duration"])
    with conn.cursor() as cur:
        s6.set_user_context(cur, user_id, False)
        cur.execute("""INSERT INTO assets (user_id, brand_id, type, storage_path, kind, category,
                       source_origin, production_method, hash_sha256, mime, status,
                       generator_provider, generator_model)
                       VALUES (%s,%s,'finished_video',%s,'finished_video','finished_video',NULL,'assembled',%s,'video/mp4','active',%s,%s)
                       RETURNING id""",
                    (user_id, brand_id, rel_path, video_hash,
                     "qwencloud", WAN_MODEL))
        finished_asset_id = str(cur.fetchone()[0])
        cur.execute("""INSERT INTO renders (id, user_id, project_id, brand_id, asset_id,
                       origin_composition, aspect_ratio, file_path, time_to_render_sec)
                       VALUES (%s,%s,%s,%s,%s,%s::jsonb,%s,%s,%s) RETURNING id""",
                    (render_id, user_id, project_id, brand_id, finished_asset_id,
                     json.dumps({"wan_video": True, "model": WAN_MODEL,
                                 "task_id": task_id,
                                 "prompt": cleaned["prompt"],
                                 "mode": cleaned["mode"],
                                 "resolution": cleaned["resolution"],
                                 "duration_requested": cleaned["duration"]}),
                     "9:16" if cleaned["ratio"] in ("9:16", "adaptive") else cleaned["ratio"],
                     rel_path, 0))
    conn.commit()
    return {"render_id": render_id, "project_id": project_id,
            "asset_id": finished_asset_id, "file_path": rel_path,
            "duration_sec": round(float(duration), 2),
            "task_id": task_id, "model": WAN_MODEL,
            "usage": usage}
