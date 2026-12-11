"""Klipr API server, Phase 0 + Step 6.
Stdlib only + psycopg2.
Endpoints: GET /health (public).
GET /terms and GET /privacy (public legal pages, app/legal.py).
Legacy Phase 0 (admin token or user token): GET /templates, GET /brands, GET /jobs, POST /jobs.
Step 6 (user token ONLY, never the admin token, never client-supplied user_id):
  POST /assets, POST /assets/<id>/activate, GET /assets,
  POST /projects, GET /projects, POST /projects/<id>/render, GET /renders,
  GET /renders/<id>/file (download the finished MP4, user token only),
  POST /effects/render (Contabo FFmpeg effects v1: collage / glitch,
  enqueues an ffmpeg_effect job; user token only),
  POST /media/fetch (import from link, own-content only, enqueues a
  media_fetch job; user token only, 60s / 100 MB caps),
  POST /swap (swap lanes: character / product / viral via FLUX Video
  Edit on OpenRouter; enqueues a swap job; user token only. source_url
  may be a library asset, a direct video-file URL, or a pasted TikTok /
  IG / YouTube link — third-party links are downloaded directly by the
  worker with yt-dlp, NO own-content attestation, per Matt 2026-11-28),
  POST /clip (clipping lane: cut moments into 9:16 shorts; enqueues a
  clip_cut job; user token only),
  POST /merge (server-side merge: put a voiceover audio asset onto a
  finished render or video asset; enqueues a merge job; user token
  only. Replaces the video's audio, video stream copied, source
  untouched — the dub's mux, exposed as an endpoint),
  GET /edit/options (read-only audited list of what the server's
  editor can actually do, for Lovable/MCP; user token only),
  GET /edit/video-info (read-only ffprobe info for one owned video
  render or asset; user token only),
  POST /edit (composed edit job: trim + zoom + text + captions +
  music in one ffmpeg pass; enqueues an edit job; user token only.
  Source never touched — output is a new finished_video asset +
  render row, same as /merge),
  POST /prompt-edit/analyze (inspect dropped photos/videos: duration,
  size, fps, audio, and a few JPEG keyframes for a vision model;
  user token only; runs in the request, no job),
  POST /prompt-edit/render (enqueue a prompt_edit job from a structured
  reel plan; the worker renders 1080x1920 H.264 + AAC; user token only.
  Poll GET /jobs/<id>, download GET /renders/<id>/file),
  GET /jobs/<id> (poll one job's status + result payload; user token
  sees own jobs, admin sees all),
  GET /swap-source/<job_id>/<chunk> (public, HMAC-signed + expiring —
  serves staged swap chunks to OpenRouter; no bearer token),
  POST /external_posts, GET /external_posts,
  POST /metric_snapshots, POST /inquiries, GET /weekly_report?brand_id=<uuid>
Protected endpoints require: Authorization: Bearer <token>
  User tokens are resolved via app/user_auth.py (hash file, mode 600).
  The legacy admin token still works for legacy routes (audit / system),
  but Step 6 routes reject it: library operations must run as a real user,
  with Postgres session variables set transaction-locally from the token.
CORS: only dreamwebworkz.com, *.lovable.app, *.lovableproject.com, and localhost (VM proof).
Worker must run separately on the same server (app/worker.py) — this server
enqueues jobs, it does not execute them inline.
Usage: KLIPR_DATABASE_URL=... KLIPR_USER_TOKEN_FILE=... python3 -m app.server --port 8890
"""
import argparse, json, os, sys, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.config import CONFIG
from app.auth import Auth
from app.user_auth import UserAuth
from app.storage import get_storage
import app.queue as queue
import app.step6 as s6

ALLOWED_SUFFIXES = (".dreamwebworkz.com", "dreamwebworkz.com", ".lovable.app", ".lovableproject.com", "localhost", "127.0.0.1")

def _allowed_origin(origin):
    if not origin: return None
    try:
        host = urlparse(origin).hostname or ""
    except Exception: return None
    if host == "dreamwebworkz.com" or host.endswith(".lovable.app") or host.endswith(".lovableproject.com") or host in ("localhost", "127.0.0.1"):
        return origin
    return None

def _conn():
    import psycopg2
    if not CONFIG.database_url: raise RuntimeError("KLIPR_DATABASE_URL not set")
    return psycopg2.connect(CONFIG.database_url)

def _upsert_brand_on_first_use(conn, brand_id, user_id, brand_name):
    """Create a Studio-created brand in the server's brands table on first
    use, so /media/fetch and /effects/render accept brand ids the app
    created in Supabase (2026-11-28 brand-not-found fix). /swap and /clip
    no longer use this helper — they resolve via _resolve_swap_brand
    (2026-11-28: brand requirement ditched from the swap path entirely).
    Runs in its own committed transaction BEFORE the ownership check — the
    check block ends in conn.rollback(), which would discard an upsert done
    inside it. Only runs when brand_name is a non-empty string; never
    invents a name. ON CONFLICT (id) DO NOTHING leaves another user's row
    untouched, so the ownership check still 400s for a foreign brand id.
    set_user_context is required inside this transaction: the brands RLS
    WITH CHECK policy requires user_id = app_user_id()."""
    if not isinstance(brand_name, str) or not brand_name.strip():
        return
    with conn.cursor() as cur:
        s6.set_user_context(cur, user_id, False)
        cur.execute(
            "INSERT INTO brands (id, user_id, name) VALUES (%s, %s, %s) "
            "ON CONFLICT (id) DO NOTHING",
            (brand_id, user_id, brand_name.strip()))
    conn.commit()

DEFAULT_SWAP_BRAND_NAME = "Default"

def _resolve_swap_brand(conn, user_id, brand_id):
    """Pick the brand a /swap or /clip job files under. Brand is filing
    only in these lanes — the caller never has to send one (2026-11-28:
    Matt asked to ditch the brand/owner requirement from the swap path
    entirely). A sent brand_id is used when it names a brand this user
    owns (backward compatible); missing, empty, malformed, unknown, or
    another user's all fall back to a per-user "Default" brand row,
    created once on first use. The row is server-side only: it never
    appears in any app picker (pickers read Supabase studio_brands) or
    in any error text. user_id, from the token, remains the only
    ownership boundary — every row the job touches is scoped to this
    user, so nothing cross-user becomes possible. No migration: plain
    SELECT-first + INSERT, in its own committed transaction like
    _upsert_brand_on_first_use (the handler's conn.rollback() after the
    check block would discard an uncommitted insert). A concurrent
    duplicate insert is harmless — no unique constraint on
    (user_id, name), both rows belong to this user, and the next lookup
    takes the earliest."""
    try:
        brand_uuid = str(uuid.UUID(str(brand_id))) if brand_id else None
    except (ValueError, AttributeError, TypeError):
        brand_uuid = None
    with conn.cursor() as cur:
        s6.set_user_context(cur, user_id, False)
        if brand_uuid:
            cur.execute("SELECT id FROM brands WHERE id=%s AND user_id=%s", (brand_uuid, user_id))
            row = cur.fetchone()
            if row:
                return str(row[0])
        cur.execute("SELECT id FROM brands WHERE user_id=%s AND name=%s ORDER BY created_at ASC LIMIT 1",
                    (user_id, DEFAULT_SWAP_BRAND_NAME))
        row = cur.fetchone()
        if row:
            return str(row[0])
        cur.execute("INSERT INTO brands (user_id, name) VALUES (%s, %s) RETURNING id",
                    (user_id, DEFAULT_SWAP_BRAND_NAME))
        bid = str(cur.fetchone()[0])
    conn.commit()
    return bid

class H(BaseHTTPRequestHandler):
    def _cors(self):
        o = _allowed_origin(self.headers.get("Origin"))
        if o: self.send_header("Access-Control-Allow-Origin", o)
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, OPTIONS")
    def _send(self, code, obj):
        b = json.dumps(obj, default=str).encode()
        self.send_response(code); self._cors(); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def _send_html(self, code, html):
        b = html.encode()
        self.send_response(code); self._cors(); self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def _token(self):
        return (self.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
    def _auth_user(self):
        """Return (user_id, is_admin) for a user token, or None."""
        return UserAuth(CONFIG.user_token_file).resolve(self._token())
    def _auth_admin(self):
        return Auth(CONFIG.auth_token_file).check_token(self._token())
    def _auth_any(self):
        u = self._auth_user()
        if u: return u
        if self._auth_admin(): return (None, True)
        return None
    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")
    def _send_file(self, file_path, filename):
        with open(file_path, "rb") as f:
            data = f.read()
        self.send_response(200); self._cors(); self.send_header("Content-Type", "video/mp4")
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def _send_inline_file(self, file_path, mime):
        with open(file_path, "rb") as f:
            data = f.read()
        self.send_response(200); self._cors(); self.send_header("Content-Type", mime)
        self.send_header("Content-Disposition", "inline")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_OPTIONS(self):
        self.send_response(204); self._cors(); self.end_headers()
    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)
        if path == "/health":
            return self._send(200, {"status": "ok", "env": CONFIG.env, "billing_enabled": CONFIG.billing_enabled, "phase": "6", "dww_mount": True})
        # Public legal pages: no login, no JavaScript. The TikTok
        # developer portal links here for the Dajavue app's Terms of
        # Service and Privacy Policy URLs.
        if path == "/terms":
            from app import legal
            return self._send_html(200, legal.terms_html())
        if path == "/privacy":
            from app import legal
            return self._send_html(200, legal.privacy_html())
        # Swap source chunks: public, HMAC-signed + expiring. OpenRouter
        # fetches the staged chunk from this URL, so no bearer token can
        # be presented — the signed URL itself is the credential. The
        # worker deletes the staging dir when the job ends.
        if path.startswith("/swap-source/"):
            parts = [p for p in path.split("/") if p]
            if len(parts) != 3:
                return self._send(404, {"error": "not found"})
            _, job_id, chunk_name = parts
            exp = qs.get("exp", [None])[0]
            sig = qs.get("sig", [None])[0]
            from app import swap as sw
            if not sw.verify_source_token(CONFIG.swap_signing_secret, job_id, chunk_name, exp, sig):
                return self._send(403, {"error": "invalid or expired swap source link"})
            try:
                full = sw.staging_path(CONFIG.swap_staging_dir, job_id, chunk_name)
            except ValueError:
                return self._send(404, {"error": "not found"})
            import os as _os
            if not _os.path.exists(full):
                return self._send(404, {"error": "swap source chunk not found (job may have finished)"})
            return self._send_inline_file(full, "video/mp4")
        # TikTok OAuth callback: public — TikTok redirects the browser
        # here after consent. The state (HMAC-signed, expiring) is the
        # credential: it names the user and is verified before the code
        # is exchanged. No bearer token can be presented on a redirect.
        # On success the tokens are stored server-side and the user is
        # told to return to Dajavue; on failure the page says so plainly.
        # No secret ever appears in the page.
        if path == "/tiktok/oauth/callback":
            from app import tiktok_draft as td
            err = qs.get("error", [None])[0]
            code = qs.get("code", [None])[0]
            state = qs.get("state", [None])[0]
            if err:
                return self._send_html(400, "<html><body><h1>TikTok connect failed</h1>"
                                       "<p>TikTok did not approve the connection. Return to Dajavue and try again.</p></body></html>")
            user_id = td.TikTokClient.state_user_id(state) if state else None
            if (not code or not state or not user_id
                    or not CONFIG.swap_signing_secret
                    or not td.TikTokClient.verify_state(state, CONFIG.swap_signing_secret, user_id)):
                return self._send_html(400, "<html><body><h1>TikTok connect failed</h1>"
                                       "<p>The connection request could not be verified (it may have expired). Return to Dajavue and connect again.</p></body></html>")
            try:
                client = td._client_from_config(CONFIG)
                tokens = client.exchange_code(code)
                try:
                    info = client.get_user_info(tokens["access_token"])
                except Exception:
                    info = {}
                conn = _conn()
                td.save_connection(conn, user_id, tokens, display_name=info.get("display_name"))
            except td.TikTokDraftError as e:
                return self._send_html(400, "<html><body><h1>TikTok connect failed</h1>"
                                       f"<p>{e.message}</p><p>Return to Dajavue and try again.</p></body></html>")
            except Exception as e:
                return self._send_html(500, "<html><body><h1>TikTok connect failed</h1>"
                                       "<p>The connection could not be saved. Return to Dajavue and try again.</p></body></html>")
            return self._send_html(200, "<html><body><h1>TikTok connected</h1>"
                                   "<p>Your TikTok account is connected. Return to Dajavue and send the draft.</p></body></html>")
        # TikTok connection status: user token only. The frontend reads
        # deployed/configured/connected/handle/drafts_used_today/
        # drafts_remaining and degrades to its setup checklist when the
        # endpoints are not live (404) or not configured.
        if path == "/tiktok/status":
            auth = self._auth_user()
            if not auth: return self._send(401, {"error": "unauthorized: user token required"})
            user_id, is_admin = auth
            if is_admin: return self._send(403, {"error": "admin token cannot check another user's TikTok connection via Step 6 endpoints"})
            from app import tiktok_draft as td
            try:
                conn = _conn()
                return self._send(200, td.connection_status(conn, user_id, CONFIG))
            except Exception:
                # Never leak a raw Python repr to the app (2026-12-09:
                # the Post screen showed "tuple index out of range").
                # The traceback goes to the server log, where the real
                # cause can be found; the app gets a plain message.
                import traceback
                traceback.print_exc()
                return self._send(500, {"error": "TikTok status check failed"})
        # Read-only editor info (Step 6, user token only): what the
        # server's editor can actually do, and video info for one
        # owned video. Info only — no jobs, no writes, no rendering.
        # The frontend degrades to its own defaults when these 404
        # (not deployed yet).
        if path == "/edit/options":
            auth = self._auth_user()
            if not auth: return self._send(401, {"error": "unauthorized: user token required"})
            user_id, is_admin = auth
            if is_admin: return self._send(403, {"error": "admin token cannot use Step 6 endpoints"})
            from app import edit_info as ei
            return self._send(200, ei.get_edit_options())
        if path == "/edit/video-info":
            auth = self._auth_user()
            if not auth: return self._send(401, {"error": "unauthorized: user token required"})
            user_id, is_admin = auth
            if is_admin: return self._send(403, {"error": "admin token cannot use Step 6 endpoints"})
            from app import edit_info as ei
            try:
                cleaned = ei.validate_video_info_request(qs)
                conn = _conn()
                kind, vid, local_path = ei.resolve_video_source(conn, get_storage(CONFIG), user_id, cleaned)
                return self._send(200, ei.video_info_for_path(kind, vid, local_path))
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            except ei.EditInfoError as e:
                # Ownership / missing-file failures are client errors
                # (same shapes as /merge); only a failed probe is 500.
                if str(e) == "could not probe video file":
                    return self._send(500, {"error": str(e)})
                return self._send(400, {"error": str(e)})
            except Exception as e:
                return self._send(500, {"error": str(e)})
        # Step 6 render download: user token only, render must belong to the token user.
        if path.startswith("/renders/") and path.endswith("/file"):
            auth = self._auth_user()
            if not auth: return self._send(401, {"error": "unauthorized: user token required"})
            user_id, is_admin = auth
            if is_admin: return self._send(403, {"error": "admin token cannot download another user's private renders via Step 6 endpoints"})
            render_id = path.split("/")[2]
            try:
                conn = _conn()
                with conn.cursor() as cur:
                    s6.set_user_context(cur, user_id, False)
                    cur.execute("SELECT file_path FROM renders WHERE id=%s AND user_id=%s", (render_id, user_id))
                    row = cur.fetchone()
                    if not row or not row[0]: return self._send(404, {"error": "render not found"})
                    full = get_storage(CONFIG).get_path(row[0])
                import os as _os
                if not _os.path.exists(full): return self._send(404, {"error": "render file not found on backend storage"})
                return self._send_file(full, f"render-{render_id}.mp4")
            except Exception as e:
                return self._send(500, {"error": str(e)})
        # Step 6 asset file: user token only, asset must belong to the token user.
        # Serves the original photo/video inline so the app can show thumbnails
        # and previews. Archived (deleted) assets are not served.
        if path.startswith("/assets/") and path.endswith("/file"):
            auth = self._auth_user()
            if not auth: return self._send(401, {"error": "unauthorized: user token required"})
            user_id, is_admin = auth
            if is_admin: return self._send(403, {"error": "admin token cannot download another user's private assets via Step 6 endpoints"})
            asset_id = path.split("/")[2]
            try:
                conn = _conn()
                with conn.cursor() as cur:
                    s6.set_user_context(cur, user_id, False)
                    cur.execute("SELECT storage_path, mime FROM assets WHERE id=%s AND user_id=%s AND status != 'archived'", (asset_id, user_id))
                    row = cur.fetchone()
                    if not row: return self._send(404, {"error": "asset not found"})
                    storage_path, mime = row
                    full = get_storage(CONFIG).get_path(storage_path)
                import os as _os
                if not _os.path.exists(full): return self._send(404, {"error": "asset file not found on backend storage"})
                if not mime:
                    mime = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "mp4": "video/mp4", "mov": "video/quicktime"}.get(full.rsplit(".", 1)[-1].lower() if "." in full else "", "application/octet-stream")
                return self._send_inline_file(full, mime)
            except Exception as e:
                return self._send(500, {"error": str(e)})
        # Step 6 reads: user token only
        if path in ("/assets", "/projects", "/renders", "/external_posts", "/weekly_report"):
            auth = self._auth_user()
            if not auth: return self._send(401, {"error": "unauthorized: user token required"})
            user_id, is_admin = auth
            try:
                conn = _conn()
                with conn.cursor() as cur:
                    s6.set_user_context(cur, user_id, is_admin)
                    if path == "/assets":
                        cur.execute("SELECT id, brand_id, kind, category, source_origin, production_method, hash_sha256, status, storage_path FROM assets WHERE user_id=%s AND status != 'archived' ORDER BY created_at DESC LIMIT 100", (user_id,))
                        rows = [{"id": str(r[0]), "brand_id": str(r[1]), "kind": r[2], "category": r[3], "source_origin": r[4], "production_method": r[5], "hash_sha256": r[6], "status": r[7], "storage_path": r[8]} for r in cur.fetchall()]
                        return self._send(200, {"assets": rows})
                    if path == "/projects":
                        cur.execute("SELECT id, brand_id, blueprint FROM projects WHERE user_id=%s ORDER BY created_at DESC LIMIT 50", (user_id,))
                        return self._send(200, {"projects": [{"id": str(r[0]), "brand_id": str(r[1]), "blueprint": r[2]} for r in cur.fetchall()]})
                    if path == "/renders":
                        cur.execute("SELECT id, project_id, brand_id, asset_id, origin_composition, file_path FROM renders WHERE user_id=%s ORDER BY created_at DESC LIMIT 50", (user_id,))
                        return self._send(200, {"renders": [{"id": str(r[0]), "project_id": str(r[1]), "brand_id": str(r[2]), "asset_id": str(r[3]), "origin_composition": r[4], "file_path": r[5]} for r in cur.fetchall()]})
                    if path == "/external_posts":
                        cur.execute("SELECT id, brand_id, render_id, platform, platform_post_id, cta_keyword, posted_at, posted_by, acqr_tag FROM external_posts WHERE user_id=%s ORDER BY posted_at DESC LIMIT 50", (user_id,))
                        return self._send(200, {"external_posts": [{"id": str(r[0]), "brand_id": str(r[1]), "render_id": str(r[2]) if r[2] else None, "platform": r[3], "platform_post_id": r[4], "cta_keyword": r[5], "posted_at": str(r[6]), "posted_by": r[7], "acqr_tag": r[8]} for r in cur.fetchall()]})
                    if path == "/weekly_report":
                        brand_id = (qs.get("brand_id") or [None])[0]
                        if not brand_id: return self._send(400, {"error": "brand_id query param required"})
                        return self._send(200, s6.weekly_report(conn, user_id, brand_id))
            except Exception as e:
                return self._send(500, {"error": str(e)})
        # Legacy reads: user token (own rows) or admin token (all rows)
        auth = self._auth_any()
        if not auth: return self._send(401, {"error": "unauthorized"})
        user_id, is_admin = auth
        try:
            conn = _conn()
            with conn.cursor() as cur:
                if is_admin and user_id is None:
                    queue._set_admin(cur)
                else:
                    s6.set_user_context(cur, user_id, is_admin)
                if path.startswith("/templates"):
                    if user_id:
                        cur.execute("SELECT id, content_type, version, recipe FROM templates WHERE user_id=%s ORDER BY id LIMIT 50", (user_id,))
                    else:
                        cur.execute("SELECT id, content_type, version, recipe FROM templates ORDER BY id LIMIT 50")
                    rows = [{"id": r[0], "content_type": r[1], "version": r[2], "recipe": r[3]} for r in cur.fetchall()]
                    return self._send(200, {"templates": rows})
                if path.startswith("/brands"):
                    if user_id:
                        cur.execute("SELECT id, name FROM brands WHERE user_id=%s ORDER BY created_at DESC LIMIT 50", (user_id,))
                    else:
                        cur.execute("SELECT id, name FROM brands ORDER BY created_at DESC LIMIT 50")
                    return self._send(200, {"brands": [{"id": str(r[0]), "name": r[1]} for r in cur.fetchall()]})
                if path.startswith("/jobs"):
                    # Single job: GET /jobs/<id> (poll one job's status +
                    # result payload). User token sees own jobs only;
                    # admin token sees all. The list shape below is
                    # unchanged.
                    parts = [p for p in path.split("/") if p]
                    if len(parts) == 2:
                        job_id = parts[1]
                        if user_id:
                            cur.execute("SELECT id, kind, status, attempts, credit_cost, created_at, error, payload FROM jobs WHERE id=%s AND user_id=%s", (job_id, user_id))
                        else:
                            cur.execute("SELECT id, kind, status, attempts, credit_cost, created_at, error, payload FROM jobs WHERE id=%s", (job_id,))
                        r = cur.fetchone()
                        if not r: return self._send(404, {"error": "job not found"})
                        return self._send(200, {"job": {"id": str(r[0]), "kind": r[1], "status": r[2], "attempts": r[3], "credit_cost": r[4], "created_at": str(r[5]), "error": r[6], "payload": r[7]}})
                    if user_id:
                        cur.execute("SELECT id, kind, status, attempts, credit_cost, created_at, error, payload FROM jobs WHERE user_id=%s ORDER BY created_at DESC LIMIT 50", (user_id,))
                    else:
                        cur.execute("SELECT id, kind, status, attempts, credit_cost, created_at, error, payload FROM jobs ORDER BY created_at DESC LIMIT 50")
                    return self._send(200, {"jobs": [{"id": str(r[0]), "kind": r[1], "status": r[2], "attempts": r[3], "credit_cost": r[4], "created_at": str(r[5]), "error": r[6], "payload": r[7]} for r in cur.fetchall()]})
            return self._send(404, {"error": "not found"})
        except Exception as e: return self._send(500, {"error": str(e)})
    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        # Step 6 writes: user token only
        if path in ("/assets", "/projects", "/external_posts", "/metric_snapshots", "/inquiries", "/media/fetch", "/effects/render", "/swap", "/clip", "/merge", "/edit", "/prompt-edit/analyze", "/prompt-edit/render", "/wan/generate", "/tiktok/draft", "/tiktok/oauth/authorize") or path.startswith("/assets/") and path.endswith("/activate") or path.startswith("/assets/") and path.endswith("/archive") or path.startswith("/projects/") and path.endswith("/render"):
            auth = self._auth_user()
            if not auth: return self._send(401, {"error": "unauthorized: user token required"})
            user_id, is_admin = auth
            if is_admin:
                return self._send(403, {"error": "admin token cannot write another user's private assets via Step 6 endpoints"})
            try:
                body = self._body() if path not in ("/assets/",) else {}
                conn = _conn()
                if path == "/prompt-edit/analyze":
                    # Inspect dropped photos/videos for the Director.
                    # ffprobe + a few JPEG keyframes run here (same idea
                    # as GET /edit/video-info): nothing is enqueued, and
                    # one bad file is an error on that item, not a 500.
                    from app import prompt_edit as pe
                    try:
                        report = pe.analyze_assets(conn, get_storage(CONFIG), user_id, body)
                    except ValueError as e:
                        return self._send(400, {"error": str(e)})
                    return self._send(200, report)
                if path == "/prompt-edit/render":
                    # Batch reel from a structured edit plan. Enqueue
                    # only — ffmpeg runs in the worker. One fresh project
                    # per request. Poll GET /jobs/<id>; the worker merges
                    # render_id, file_path, and a download url into the
                    # payload. Download via GET /renders/<id>/file.
                    from app import prompt_edit as pe
                    try:
                        cleaned = pe.validate_render_request(body)
                        owned = pe.check_scene_assets(conn, user_id, cleaned)
                    except (ValueError, pe.PromptEditError) as e:
                        return self._send(400, {"error": str(e)})
                    brand_id = _resolve_swap_brand(conn, user_id, body.get("brand_id"))
                    blueprint = pe.build_prompt_edit_blueprint(cleaned)
                    proj = s6.create_project(conn, user_id, brand_id, blueprint, owned)
                    project_id = proj["project_id"]
                    payload = {"plan": cleaned, "project_id": project_id, "brand_id": str(brand_id)}
                    jid = queue.enqueue(conn, user_id, "prompt_edit", payload,
                                        brand_id=str(brand_id), project_id=project_id, is_admin=False)
                    return self._send(201, {"job_id": str(jid), "status": "queued",
                                            "project_id": project_id})
                if path == "/media/fetch":
                    # Import from link, v1 own-content only. Enqueue only —
                    # the download runs in the worker, never in this handler.
                    from app import media_fetch as mf
                    brand_id = body.get("brand_id")
                    url = body.get("url")
                    fmt = body.get("format")
                    if body.get("attest_own_content") is not True:
                        return self._send(400, {"error": "attest_own_content must be true (own-content only in v1)"})
                    if fmt not in ("audio", "video"):
                        return self._send(400, {"error": "format must be 'audio' or 'video'"})
                    if not brand_id or not url:
                        return self._send(400, {"error": "brand_id and url are required"})
                    try:
                        platform, canonical = mf.validate_media_url(url)
                    except ValueError as e:
                        return self._send(400, {"error": str(e)})
                    _upsert_brand_on_first_use(conn, brand_id, user_id, body.get("brand_name"))
                    with conn.cursor() as cur:
                        s6.set_user_context(cur, user_id, False)
                        cur.execute("SELECT id FROM brands WHERE id=%s AND user_id=%s", (brand_id, user_id))
                        if not cur.fetchone():
                            return self._send(400, {"error": "brand not found or not owned by this user"})
                        cur.execute("SELECT id FROM jobs WHERE user_id=%s AND kind='media_fetch' AND status IN ('queued','running') LIMIT 1", (user_id,))
                        if cur.fetchone():
                            return self._send(409, {"error": "a media fetch is already queued or running for this user"})
                    conn.rollback()
                    jid = queue.enqueue(conn, user_id, "media_fetch",
                                        {"brand_id": str(brand_id), "url": canonical, "format": fmt,
                                         "attest_own_content": True, "platform": platform,
                                         "source_host": urlparse(canonical).hostname},
                                        brand_id=str(brand_id), is_admin=False)
                    return self._send(201, {"job_id": str(jid), "status": "queued", "format": fmt})
                if path == "/effects/render":
                    # Contabo FFmpeg effects v1. Enqueue only — ffmpeg runs
                    # in the worker, never in this handler. One fresh project
                    # per request (synthesized blueprint) so the render row
                    # has a project_id and the freeze rule can never block
                    # a re-run. Poll GET /jobs for the job payload, which
                    # the worker merges render_id into on completion;
                    # download via GET /renders/<render_id>/file.
                    from app import effects as ef
                    brand_id = body.get("brand_id")
                    effect = body.get("effect")
                    asset_ids = body.get("asset_ids")
                    try:
                        params = ef.validate_effect_request(effect, body.get("params"), asset_ids)
                    except ValueError as e:
                        return self._send(400, {"error": str(e)})
                    if not brand_id:
                        return self._send(400, {"error": "brand_id is required"})
                    _upsert_brand_on_first_use(conn, brand_id, user_id, body.get("brand_name"))
                    with conn.cursor() as cur:
                        s6.set_user_context(cur, user_id, False)
                        cur.execute("SELECT id FROM brands WHERE id=%s AND user_id=%s", (brand_id, user_id))
                        if not cur.fetchone():
                            return self._send(400, {"error": "brand not found or not owned by this user"})
                        for aid in asset_ids:
                            row = s6._check_asset_owner(cur, aid, user_id)
                            if not row:
                                return self._send(400, {"error": f"asset not found or not owned: {aid}"})
                            if str(row[1]) != str(brand_id):
                                return self._send(400, {"error": f"asset belongs to a different brand: {aid}"})
                            if row[2] != "video_clip":
                                return self._send(400, {"error": f"effects v1 only handles video_clip assets, got kind={row[2]} for asset {aid}"})
                            if row[7] != "active":
                                return self._send(400, {"error": f"asset is not active (status={row[7]}): {aid}"})
                    conn.rollback()
                    blueprint = ef.build_effect_blueprint(effect, params, asset_ids)
                    proj = s6.create_project(conn, user_id, brand_id, blueprint, [str(a) for a in asset_ids])
                    project_id = proj["project_id"]
                    jid = queue.enqueue(conn, user_id, "ffmpeg_effect",
                                        {"project_id": project_id, "effect": effect,
                                         "params": params, "asset_ids": [str(a) for a in asset_ids],
                                         "brand_id": str(brand_id)},
                                        brand_id=str(brand_id), project_id=project_id, is_admin=False)
                    return self._send(201, {"job_id": str(jid), "status": "queued",
                                            "effect": effect, "project_id": project_id})
                if path == "/swap":
                    # Swap lanes (UGC / Product Swap / Viral): FLUX Video
                    # Edit via OpenRouter. Enqueue only — the submit /
                    # poll / download runs in the worker, never in this
                    # handler. One fresh project per request (synthesized
                    # blueprint) so the render row has a project_id and
                    # the freeze rule can never block a re-run. Poll
                    # GET /jobs for the job payload, which the worker
                    # merges render_id into on completion; download via
                    # GET /renders/<render_id>/file.
                    # Source: an asset_id (library clip) OR a source_url
                    # — a direct video-file URL or a pasted TikTok / IG /
                    # YouTube link. Third-party links are downloaded by
                    # the worker with yt-dlp, NO own-content attestation
                    # (Matt 2026-11-28: third-party clips ARE the model
                    # for swap; the swap is the transformation).
                    from app import swap as sw
                    try:
                        cleaned = sw.validate_swap_request(
                            body.get("kind"), body.get("lane"),
                            asset_id=body.get("asset_id"), source_url=body.get("source_url"),
                            character=body.get("character"), product=body.get("product"),
                            edit_prompt=body.get("edit_prompt"),
                            voice=body.get("voice"))
                    except ValueError as e:
                        return self._send(400, {"error": str(e)})
                    asset_ids = [cleaned["asset_id"]] if cleaned.get("asset_id") else []
                    # No brand requirement in this lane (2026-11-28: Matt —
                    # ditch the brand/owner wall from the swap path). The
                    # only ownership boundary is user_id, from the token:
                    # every row below is scoped to this user. brand_id is
                    # filing only: a library source asset files under its
                    # own brand; anything else files under the caller's
                    # owned brand when one was sent, else the per-user
                    # "Default" brand from _resolve_swap_brand. Nothing
                    # about brands is user-visible here.
                    asset_brand_id = None
                    with conn.cursor() as cur:
                        s6.set_user_context(cur, user_id, False)
                        for aid in asset_ids:
                            row = s6._check_asset_owner(cur, aid, user_id)
                            if not row:
                                return self._send(400, {"error": f"asset not found or not owned: {aid}"})
                            if row[2] != "video_clip":
                                return self._send(400, {"error": f"swap needs a video_clip source asset, got kind={row[2]} for asset {aid}"})
                            if row[7] != "active":
                                return self._send(400, {"error": f"asset is not active (status={row[7]}): {aid}"})
                            asset_brand_id = str(row[1])
                    conn.rollback()
                    brand_id = asset_brand_id or _resolve_swap_brand(conn, user_id, body.get("brand_id"))
                    blueprint = sw.build_swap_blueprint(cleaned["kind"], cleaned["lane"], asset_ids)
                    proj = s6.create_project(conn, user_id, brand_id, blueprint, asset_ids)
                    project_id = proj["project_id"]
                    payload = dict(cleaned)
                    payload.update({"project_id": project_id, "brand_id": str(brand_id)})
                    jid = queue.enqueue(conn, user_id, "swap", payload,
                                        brand_id=str(brand_id), project_id=project_id, is_admin=False)
                    return self._send(201, {"job_id": str(jid), "status": "queued",
                                            "kind": cleaned["kind"], "lane": cleaned["lane"],
                                            "project_id": project_id})
                if path == "/clip":
                    # Clipping lane: cut moments into vertical 9:16
                    # shorts. Enqueue only — ffmpeg runs in the worker,
                    # never in this handler. One fresh project per
                    # request (recipe_name "clip_cut"). Poll GET /jobs
                    # for the job payload, which the worker merges the
                    # shorts list into on completion; each short is a
                    # normal video_clip asset, listed via GET /assets
                    # and served via GET /assets/<id>/file.
                    # Moment DETECTION is not part of v1: moments are
                    # supplied by the caller (app or user). No
                    # transcription / scoring pipeline is invented here.
                    from app import clipcut as cc
                    try:
                        moments = cc.validate_clip_request(body.get("moments"))
                    except ValueError as e:
                        return self._send(400, {"error": str(e)})
                    asset_id = body.get("asset_id")
                    source_url = body.get("source_url")
                    if bool(asset_id) == bool(source_url):
                        return self._send(400, {"error": "exactly one of asset_id or source_url is required"})
                    if source_url is not None:
                        from urllib.parse import urlparse as _urlparse
                        _p = _urlparse(str(source_url))
                        if _p.scheme not in ("http", "https") or not _p.hostname:
                            return self._send(400, {"error": "source_url must be an http(s) URL"})
                    asset_ids = [asset_id] if asset_id else []
                    # No brand requirement in this lane either — same rule
                    # as /swap (see its comment): user_id from the token
                    # is the only ownership boundary; brand_id is filing
                    # only, resolved from the source asset or
                    # _resolve_swap_brand.
                    asset_brand_id = None
                    with conn.cursor() as cur:
                        s6.set_user_context(cur, user_id, False)
                        for aid in asset_ids:
                            row = s6._check_asset_owner(cur, aid, user_id)
                            if not row:
                                return self._send(400, {"error": f"asset not found or not owned: {aid}"})
                            if row[2] != "video_clip":
                                return self._send(400, {"error": f"clip_cut needs a video_clip source asset, got kind={row[2]} for asset {aid}"})
                            if row[7] != "active":
                                return self._send(400, {"error": f"asset is not active (status={row[7]}): {aid}"})
                            asset_brand_id = str(row[1])
                    conn.rollback()
                    brand_id = asset_brand_id or _resolve_swap_brand(conn, user_id, body.get("brand_id"))
                    blueprint = cc.build_clip_blueprint(asset_ids)
                    proj = s6.create_project(conn, user_id, brand_id, blueprint, asset_ids)
                    project_id = proj["project_id"]
                    payload = {"project_id": project_id, "brand_id": str(brand_id),
                               "moments": moments}
                    if asset_id:
                        payload["asset_id"] = str(asset_id)
                    else:
                        payload["source_url"] = str(source_url)
                    jid = queue.enqueue(conn, user_id, "clip_cut", payload,
                                        brand_id=str(brand_id), project_id=project_id, is_admin=False)
                    return self._send(201, {"job_id": str(jid), "status": "queued",
                                            "project_id": project_id,
                                            "shorts": len(moments)})
                if path == "/merge":
                    # Server-side merge (voice + video): enqueue only —
                    # ffmpeg runs in the worker, never in this handler.
                    # The editor uploads the voiceover once as an audio
                    # asset (POST /assets, kind="audio", then activate),
                    # then names the video (a finished render_id or a
                    # video asset_id) and the audio_asset_id here. The
                    # worker fits the audio to the target duration and
                    # muxes through the dub's mux_dub (mode="replace":
                    # the new audio REPLACES the video's original audio)
                    # or mux_mix (mode="mix": voiceover at full volume,
                    # original ducked to 0.25). pad_video=true freezes
                    # the last frame to extend the video when the
                    # voiceover outlasts it (capped at 120s output);
                    # otherwise longer audio is trimmed to the video.
                    # The video stream is copied (except a padded
                    # video, which is re-encoded), and the source is
                    # never touched. Poll GET /jobs for the job payload,
                    # which the worker merges render_id into on
                    # completion; download via
                    # GET /renders/<render_id>/file.
                    # A render-sourced merge reuses the source render's
                    # project/brand (dub-style); an asset-sourced merge
                    # gets one fresh project (synthesized blueprint).
                    from app import merge as mg
                    try:
                        cleaned = mg.validate_merge_request(body)
                    except ValueError as e:
                        return self._send(400, {"error": str(e)})
                    project_id = None
                    brand_id = None
                    with conn.cursor() as cur:
                        s6.set_user_context(cur, user_id, False)
                        if cleaned.get("video_render_id"):
                            cur.execute("""SELECT project_id, brand_id FROM renders
                                           WHERE id=%s AND user_id=%s""",
                                        (cleaned["video_render_id"], user_id))
                            row = cur.fetchone()
                            if not row:
                                return self._send(400, {"error": "video render not found for this user"})
                            project_id, brand_id = str(row[0]), str(row[1])
                        else:
                            row = s6._check_asset_owner(cur, cleaned["video_asset_id"], user_id)
                            if not row:
                                return self._send(400, {"error": "video asset not found or not owned"})
                            if row[2] not in ("video_clip", "finished_video"):
                                return self._send(400, {"error": f"merge needs a video_clip or finished_video source asset, got kind={row[2]}"})
                            if row[7] != "active":
                                return self._send(400, {"error": f"video asset is not active (status={row[7]})"})
                            brand_id = str(row[1])
                        row = s6._check_asset_owner(cur, cleaned["audio_asset_id"], user_id)
                        if not row:
                            return self._send(400, {"error": "audio asset not found or not owned"})
                        if row[2] != "audio":
                            return self._send(400, {"error": f"merge needs an audio asset, got kind={row[2]}"})
                        if row[7] != "active":
                            return self._send(400, {"error": f"audio asset is not active (status={row[7]}) — activate it via POST /assets/<id>/activate first"})
                    conn.rollback()
                    if project_id is None:
                        brand_id = brand_id or _resolve_swap_brand(conn, user_id, body.get("brand_id"))
                        blueprint = mg.build_merge_blueprint()
                        proj = s6.create_project(conn, user_id, brand_id, blueprint,
                                                 [cleaned["video_asset_id"], cleaned["audio_asset_id"]])
                        project_id = proj["project_id"]
                    payload = dict(cleaned)
                    payload.update({"project_id": project_id, "brand_id": str(brand_id)})
                    jid = queue.enqueue(conn, user_id, "merge", payload,
                                        brand_id=str(brand_id), project_id=project_id, is_admin=False)
                    return self._send(201, {"job_id": str(jid), "status": "queued",
                                            "project_id": project_id})
                if path == "/edit":
                    # Composed edit job (trim + zoom + text + captions +
                    # music): enqueue only — ffmpeg runs in the worker,
                    # never in this handler. One edit spec renders in a
                    # single ffmpeg pass; ops apply in canonical order
                    # (trim -> zoom -> text/captions -> music). The
                    # source is never touched; output is a new
                    # finished_video asset + render row. Poll GET /jobs
                    # for the job payload, which the worker merges
                    # render_id into on completion; download via
                    # GET /renders/<render_id>/file. A render-sourced
                    # edit reuses the source render's project/brand
                    # (dub-style); an asset-sourced edit gets one fresh
                    # project (synthesized blueprint).
                    from app import edit_job as ej
                    try:
                        cleaned = ej.validate_edit_request(body)
                    except ValueError as e:
                        return self._send(400, {"error": str(e)})
                    project_id = None
                    brand_id = None
                    with conn.cursor() as cur:
                        s6.set_user_context(cur, user_id, False)
                        if cleaned.get("video_render_id"):
                            cur.execute("""SELECT project_id, brand_id FROM renders
                                           WHERE id=%s AND user_id=%s""",
                                        (cleaned["video_render_id"], user_id))
                            row = cur.fetchone()
                            if not row:
                                return self._send(400, {"error": "video render not found for this user"})
                            project_id, brand_id = str(row[0]), str(row[1])
                        else:
                            row = s6._check_asset_owner(cur, cleaned["video_asset_id"], user_id)
                            if not row:
                                return self._send(400, {"error": "video asset not found or not owned"})
                            if row[2] not in ("video_clip", "finished_video"):
                                return self._send(400, {"error": f"edit needs a video_clip or finished_video source asset, got kind={row[2]}"})
                            if row[7] != "active":
                                return self._send(400, {"error": f"video asset is not active (status={row[7]})"})
                            brand_id = str(row[1])
                        music_op = next((o for o in cleaned["ops"] if o["op"] == "music"), None)
                        if music_op:
                            row = s6._check_asset_owner(cur, music_op["music_asset_id"], user_id)
                            if not row:
                                return self._send(400, {"error": "music asset not found or not owned"})
                            if row[2] != "audio":
                                return self._send(400, {"error": f"edit music needs an audio asset, got kind={row[2]}"})
                            if row[7] != "active":
                                return self._send(400, {"error": f"music asset is not active (status={row[7]}) — activate it via POST /assets/<id>/activate first"})
                    conn.rollback()
                    if project_id is None:
                        brand_id = brand_id or _resolve_swap_brand(conn, user_id, body.get("brand_id"))
                        blueprint = ej.build_edit_blueprint()
                        proj = s6.create_project(conn, user_id, brand_id, blueprint,
                                                 [cleaned.get("video_asset_id")])
                        project_id = proj["project_id"]
                    payload = dict(cleaned)
                    payload.update({"project_id": project_id, "brand_id": str(brand_id)})
                    jid = queue.enqueue(conn, user_id, "edit", payload,
                                        brand_id=str(brand_id), project_id=project_id, is_admin=False)
                    return self._send(201, {"job_id": str(jid), "status": "queued",
                                            "project_id": project_id})
                if path == "/wan/generate":
                    # Wan 3.0 video generation (standard wan3.0-video
                    # via Qwen Cloud): enqueue only — the create /
                    # poll / download runs in the worker, never in
                    # this handler. One fresh project per request
                    # (synthesized blueprint) so the render row has a
                    # project_id. Prompt + optional first-frame /
                    # reference images from the caller's own library
                    # assets (photo or reference_image, active). Poll
                    # GET /jobs for the job payload, which the worker
                    # merges render_id into on completion; download
                    # via GET /renders/<render_id>/file. 400 "not
                    # configured" when the API key is missing — never
                    # 404 (the frontend reads 404 as "not deployed").
                    from app import wan as wn
                    try:
                        cleaned = wn.validate_wan_request(body)
                    except ValueError as e:
                        return self._send(400, {"error": str(e)})
                    if not CONFIG.wan_api_key:
                        return self._send(400, {"error": "Wan video is not configured on this server — the API key still needs adding."})
                    with conn.cursor() as cur:
                        s6.set_user_context(cur, user_id, False)
                        for aid in ([cleaned["first_frame_asset_id"], cleaned["last_frame_asset_id"]]
                                    + cleaned["reference_image_asset_ids"]):
                            if not aid:
                                continue
                            row = s6._check_asset_owner(cur, aid, user_id)
                            if not row:
                                return self._send(400, {"error": f"image asset not found or not owned: {aid}"})
                            if row[2] not in wn.IMAGE_ASSET_KINDS:
                                return self._send(400, {"error": f"wan images need a photo or reference_image asset, got kind={row[2]} for asset {aid}"})
                            if row[7] != "active":
                                return self._send(400, {"error": f"image asset is not active (status={row[7]}): {aid}"})
                    conn.rollback()
                    brand_id = _resolve_swap_brand(conn, user_id, body.get("brand_id"))
                    image_asset_ids = [a for a in ([cleaned["first_frame_asset_id"], cleaned["last_frame_asset_id"]]
                                                   + cleaned["reference_image_asset_ids"]) if a]
                    blueprint = wn.build_wan_blueprint()
                    proj = s6.create_project(conn, user_id, brand_id, blueprint, image_asset_ids)
                    project_id = proj["project_id"]
                    payload = dict(cleaned)
                    payload.update({"project_id": project_id, "brand_id": str(brand_id)})
                    jid = queue.enqueue(conn, user_id, "wan_video", payload,
                                        brand_id=str(brand_id), project_id=project_id, is_admin=False)
                    return self._send(201, {"job_id": str(jid), "status": "queued",
                                            "project_id": project_id, "model": wn.WAN_MODEL})
                if path == "/tiktok/oauth/authorize":
                    # Login Kit authorize URL (video.upload scope). The
                    # VPS builds it from its own env (client_key +
                    # redirect URI) and signs the state; the browser
                    # only ever sees the finished URL. 400 "not
                    # configured" is what the frontend maps to its
                    # setup checklist — never a 404 here, which the
                    # frontend reads as "not deployed".
                    from app import tiktok_draft as td
                    client = td._client_from_config(CONFIG)
                    if not client.configured or not CONFIG.swap_signing_secret:
                        return self._send(400, {"error": "TikTok is not configured on this server — the developer app still needs creating."})
                    return self._send(200, {"authorize_url": client.authorize_url(user_id, CONFIG.swap_signing_secret)})
                if path == "/tiktok/draft":
                    # TikTok Upload/draft: enqueue only — token refresh,
                    # optional hflip, chunked upload and the
                    # external_posts log all run in the worker, never in
                    # this handler. Poll GET /jobs for the terminal
                    # state (publish_id + external_post_id merged into
                    # the job payload on success). Free — the swap
                    # itself was the charged action. Sources: swap_ugc
                    # (render_id), asset (asset_id), video_url (the
                    # worker downloads it). Errors use the shapes the
                    # frontend maps: 400 "not configured" / "not
                    # connected" / "render not found" / "asset not
                    # found", 409 limit, never 404 (the frontend reads
                    # 404 as "not deployed", which is only true when
                    # this code is not on the server at all).
                    from app import tiktok_draft as td
                    try:
                        cleaned = td.validate_draft_request(body)
                    except ValueError as e:
                        return self._send(400, {"error": str(e)})
                    client = td._client_from_config(CONFIG)
                    if not client.configured:
                        return self._send(400, {"error": "TikTok is not configured on this server — the developer app still needs creating."})
                    if cleaned["source"] == "video_url":
                        # Resolve before enqueue so a private or
                        # unresolvable host is a 400, not a queued job.
                        # The worker resolves again at download time.
                        try:
                            td.validate_draft_video_url(cleaned["video_url"], resolve=True)
                        except ValueError as e:
                            return self._send(400, {"error": str(e)})
                    with conn.cursor() as cur:
                        s6.set_user_context(cur, user_id, False)
                        if cleaned["source"] == "swap_ugc":
                            cur.execute("SELECT id FROM renders WHERE id=%s AND user_id=%s",
                                        (cleaned["render_id"], user_id))
                            if not cur.fetchone():
                                return self._send(400, {"error": "render not found for this user"})
                        elif cleaned["source"] == "asset":
                            row = s6._check_asset_owner(cur, cleaned["asset_id"], user_id)
                            err = td.asset_row_error(row)
                            if err:
                                return self._send(400, {"error": err})
                    conn.rollback()
                    conn_row = td.load_connection(conn, user_id)
                    if not conn_row or not conn_row.get("refresh_token"):
                        return self._send(400, {"error": "TikTok is not connected — connect it once and drafts will send from here."})
                    if td.drafts_used_today(conn, user_id) >= td.TIKTOK_DRAFT_DAILY_LIMIT:
                        return self._send(409, {"error": "Draft limit reached — TikTok allows at most 5 pending inbox drafts in 24 hours. Finish a pending draft in the TikTok app first, then send another."})
                    brand_id = _resolve_swap_brand(conn, user_id, None)
                    jid = queue.enqueue(conn, user_id, "tiktok_draft", cleaned,
                                        brand_id=str(brand_id), is_admin=False)
                    return self._send(201, {"job_id": str(jid), "status": "queued"})
                if path == "/assets":
                    out = s6.upload_asset(conn, get_storage(CONFIG), user_id, body["brand_id"], body["kind"], body["category"],
                                          body.get("source_origin"), body.get("production_method"), body["filename"],
                                          body["content_base64"], body.get("generator_provider"), body.get("generator_model"), body.get("mime"))
                    return self._send(201, out)
                if path.startswith("/assets/") and path.endswith("/activate"):
                    asset_id = path.split("/")[2]
                    out = s6.activate_asset(conn, user_id, asset_id)
                    return self._send(200, out)
                if path.startswith("/assets/") and path.endswith("/archive"):
                    asset_id = path.split("/")[2]
                    out = s6.archive_asset(conn, user_id, asset_id)
                    return self._send(200, out)
                if path == "/projects":
                    out = s6.create_project(conn, user_id, body["brand_id"], body["blueprint"], body.get("asset_ids", []))
                    return self._send(201, out)
                if path.startswith("/projects/") and path.endswith("/render"):
                    project_id = path.split("/")[2]
                    # Validate ownership + blueprint freeze before enqueueing, as the user.
                    with conn.cursor() as cur:
                        s6.set_user_context(cur, user_id, False)
                        cur.execute("SELECT brand_id FROM projects WHERE id=%s AND user_id=%s", (project_id, user_id))
                        row = cur.fetchone()
                        if not row: return self._send(404, {"error": "project not found"})
                        cur.execute("SELECT id FROM renders WHERE project_id=%s AND file_path IS NOT NULL", (project_id,))
                        if cur.fetchone(): return self._send(409, {"error": "blueprint frozen: project already has a completed render"})
                    conn.rollback()
                    jid = queue.enqueue(conn, user_id, "render_photo_motion", {"project_id": project_id},
                                        brand_id=str(row[0]), project_id=project_id, is_admin=False)
                    return self._send(201, {"job_id": str(jid), "status": "queued", "project_id": project_id})
                if path == "/external_posts":
                    out = s6.record_external_post(conn, user_id, body.get("brand_id"), body["render_id"], body["platform"],
                                                  body["platform_post_id"], body["cta_keyword"], body.get("posted_by", "manual"),
                                                  acqr_tag=body.get("acqr_tag"), source=body.get("source"))
                    return self._send(201, out)
                if path == "/metric_snapshots":
                    out = s6.record_metric_snapshot(conn, user_id, body["external_post_id"], **{k: v for k, v in body.items() if k != "external_post_id"})
                    return self._send(201, out)
                if path == "/inquiries":
                    out = s6.record_inquiry(conn, user_id, body["brand_id"], body["channel"], body.get("cta_keyword"),
                                            body.get("external_post_id"), body.get("qualified", False), body.get("deposit_taken", False), body.get("notes"))
                    return self._send(201, out)
            except Exception as e:
                return self._send(400, {"error": str(e)})
            return self._send(404, {"error": "not found"})
        # Legacy POST /jobs
        auth = self._auth_any()
        if not auth: return self._send(401, {"error": "unauthorized"})
        if path != "/jobs": return self._send(404, {"error": "not found"})
        try:
            body = self._body()
            conn = _conn()
            uid, is_admin = auth
            # Legacy jobs: if a user token is used, the job user_id must match the token.
            job_user = body["user_id"]
            if uid and str(job_user) != str(uid):
                return self._send(403, {"error": "job user_id must match token user_id"})
            jid = queue.enqueue(conn, job_user, body["kind"], body.get("payload", {}),
                                credit_cost=int(body.get("credit_cost", 0)),
                                brand_id=body.get("brand_id"), project_id=body.get("project_id"), is_admin=is_admin)
            return self._send(201, {"job_id": str(jid), "status": "queued"})
        except Exception as e: return self._send(400, {"error": str(e)})
    def do_PATCH(self):
        parsed = urlparse(self.path)
        path = parsed.path
        # Attach the live TikTok link to a draft-logged external_posts
        # row (PATCH /external_posts/<id>). Owner-checked server-side;
        # only platform_post_id changes. Lets Matt close the loop after
        # he publishes the draft in the TikTok app: the row starts with
        # platform_post_id = TikTok publish_id, and the PATCH replaces
        # it with the real tiktok.com link — which is also what stops
        # the draft counting against the 5-pending daily limit.
        if path.startswith("/external_posts/"):
            auth = self._auth_user()
            if not auth: return self._send(401, {"error": "unauthorized: user token required"})
            user_id, is_admin = auth
            if is_admin: return self._send(403, {"error": "admin token cannot edit another user's posts via Step 6 endpoints"})
            post_id = path.split("/")[2]
            try:
                body = self._body()
                platform_post_id = body.get("platform_post_id")
                if (not isinstance(platform_post_id, str) or not platform_post_id.strip()
                        or len(platform_post_id) > 500):
                    return self._send(400, {"error": "platform_post_id is required (max 500 characters)"})
                conn = _conn()
                with conn.cursor() as cur:
                    s6.set_user_context(cur, user_id, False)
                    cur.execute("UPDATE external_posts SET platform_post_id=%s WHERE id=%s AND user_id=%s RETURNING id",
                                (platform_post_id.strip(), post_id, user_id))
                    row = cur.fetchone()
                if not row:
                    return self._send(404, {"error": "external_post not found"})
                conn.commit()
                return self._send(200, {"ok": True})
            except Exception as e:
                return self._send(500, {"error": str(e)})
        return self._send(404, {"error": "not found"})
    def log_message(self, *a): pass

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--port", type=int, default=8890); ap.add_argument("--host", default="127.0.0.1"); a = ap.parse_args()
    print(f"Dajavue API (Step 6) on {a.host}:{a.port} env={CONFIG.env} billing={CONFIG.billing_enabled}")
    ThreadingHTTPServer((a.host, a.port), H).serve_forever()
