"""Klipr Phase 0 config. No secrets in code. All secrets come from env only.
billing_enabled is OFF until Phase 7 (public launch) per spec. Admin bypasses
credits during testing, but every AI call is still metered and logged.
"""
import os
from dataclasses import dataclass

def _bool(v, default=False):
    return str(v).lower() in ("1", "true", "yes") if v is not None else default

@dataclass
class Config:
    env: str = os.environ.get("KLIPR_ENV", "production")  # production | staging
    database_url: str = os.environ.get("KLIPR_DATABASE_URL", "")
    # Storage: s3-compatible when KLIPR_STORAGE_DRIVER=s3 and endpoint/keys are set.
    # VM proof uses local driver, which implements the same interface/path layout
    # (user_id/brand_id/...) — it is NOT S3, and must not be presented as S3.
    storage_driver: str = os.environ.get("KLIPR_STORAGE_DRIVER", "local")
    storage_root: str = os.environ.get("KLIPR_STORAGE_ROOT", "storage")
    storage_endpoint: str = os.environ.get("KLIPR_STORAGE_ENDPOINT", "")
    storage_bucket: str = os.environ.get("KLIPR_STORAGE_BUCKET", "klipr")
    openrouter_api_key: str = os.environ.get("OPENROUTER_API_KEY", "")
    openrouter_base: str = os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
    # Swap worker: OpenRouter fetches the source clip from a public HTTPS URL,
    # so the worker stages each chunk under a signed URL on this API's own
    # public origin (Caddy reverse-proxies the whole domain to the API).
    # KLIPR_PUBLIC_BASE_URL e.g. https://klipr.dreamwebworkz.com — no trailing slash.
    # KLIPR_SWAP_SIGNING_SECRET signs those URLs (HMAC, 1h expiry); without it
    # swap jobs fail loudly instead of serving unsigned source clips.
    # KLIPR_SWAP_STAGING_DIR is shared by the API + worker processes on the VPS.
    public_base_url: str = os.environ.get("KLIPR_PUBLIC_BASE_URL", "").rstrip("/")
    swap_signing_secret: str = os.environ.get("KLIPR_SWAP_SIGNING_SECRET", "")
    swap_staging_dir: str = os.environ.get("KLIPR_SWAP_STAGING_DIR", "swap-staging")
    # Voice dub for swaps (app/dub.py): self-hosted Voicebox TTS
    # (https://voicebox.dreamwebworkz.com, POST /speak, free) + local
    # faster-whisper transcription ($0). VOICEBOX_SECRET is the Bearer
    # token for the Voicebox service; without it a dub fails gracefully
    # and the swap still completes. KLIPR_DUB_MODEL_DIR is the optional
    # faster-whisper model cache dir (defaults to ~/.cache).
    voicebox_url: str = os.environ.get("VOICEBOX_URL", "https://voicebox.dreamwebworkz.com")
    voicebox_secret: str = os.environ.get("VOICEBOX_SECRET", "")
    dub_model_dir: str = os.environ.get("KLIPR_DUB_MODEL_DIR", "") or None
    # TikTok Upload/draft (Shop Flow v1, app/tiktok_draft.py): Login Kit
    # + Content Posting API (video.upload scope, draft/inbox only — no
    # Direct Post). The developer app is created by Matt in the TikTok
    # developer portal; its client key/secret live in VPS env only and
    # are never returned to the browser. Without them the server
    # reports configured=false and the app shows the setup checklist.
    # TIKTOK_REDIRECT_URI must exactly match the URI registered in the
    # developer portal; default is the public API origin + the
    # callback path (see tiktok_draft._client_from_config).
    tiktok_client_key: str = os.environ.get("TIKTOK_CLIENT_KEY", "")
    tiktok_client_secret: str = os.environ.get("TIKTOK_CLIENT_SECRET", "")
    tiktok_redirect_uri: str = os.environ.get("TIKTOK_REDIRECT_URI", "")
    # Wan 3.0 video generation (app/wan.py, POST /wan/generate):
    # standard model wan3.0-video via a Qwen Cloud pay-as-you-go API
    # key (home.qwencloud.com). WAN_API_KEY lives in VPS env only and
    # is never returned to the browser or logged. WAN_BASE_URL is the
    # Qwen Cloud video API base for the key's region — the key only
    # works against its own region's host (Singapore default;
    # us-east-1.maas.qwencloudapi.com for a US-region key). Without
    # the key the server reports not-configured and /wan/generate
    # 400s instead of enqueueing. The model, endpoint and key must
    # all belong to the same region; cross-region calls 401.
    wan_api_key: str = os.environ.get("WAN_API_KEY", "")
    wan_base_url: str = os.environ.get(
        "WAN_BASE_URL", "https://ap-southeast-1.maas.qwencloudapi.com/api/v1")
    billing_enabled: bool = _bool(os.environ.get("KLIPR_BILLING_ENABLED"), False)
    crm_log_path: str = os.environ.get("KLIPR_CRM_LOG", "crm/events.jsonl")
    auth_token_file: str = os.environ.get("KLIPR_AUTH_TOKEN_FILE", ".klipr_admin_token")
    user_token_file: str = os.environ.get("KLIPR_USER_TOKEN_FILE", ".klipr_user_tokens")

CONFIG = Config()
