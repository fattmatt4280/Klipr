"""Phase 0 worker: claims jobs, runs the proof handler, meters credits.
Proof handler for kind='analyze': runs VisionAdapter.analyze (no spend, no model).
Real pipeline handlers are Phase 1. Credit ledger entry is written ONLY when
a job completes with credit_cost > 0 and billing is on OR admin testing is off
— in Phase 0 billing is off, so entries are recorded as metered=0 with the
estimated cost in the CRM log, so real pricing data is collected without blocking.
Usage: KLIPR_DATABASE_URL=... python3 -m app.worker --once
"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.config import CONFIG
from app.adapters import OpenRouterAdapter, VisionAdapter
from app.crm import log_event
from app.storage import get_storage
import app.queue as queue

def get_conn():
    import psycopg2
    return psycopg2.connect(CONFIG.database_url)

def _fail_now(conn, job_id, error):
    """Mark a job failed immediately, without consuming its retries.
    For terminal errors only (see the tiktok_draft branch): the error
    cannot clear itself, so re-queueing would just burn attempts."""
    with conn.cursor() as cur:
        queue._set_admin(cur)
        cur.execute("UPDATE jobs SET status='failed', error=%s, updated_at=now() WHERE id=%s",
                    (error, job_id))
    conn.commit()


def run_once():
    conn = get_conn()
    row = queue.claim_next(conn)
    if not row: print("no queued jobs"); return False
    jid, kind, payload, attempts, max_attempts, credit_cost, user_id, brand_id, project_id = row
    try:
        if kind == "analyze":
            out = VisionAdapter(OpenRouterAdapter(CONFIG, CONFIG.crm_log_path)).analyze(payload, user_id=user_id, job_id=jid)
            log_event(CONFIG.crm_log_path, "job_done", user_id=str(user_id), job_id=str(jid), kind=kind, output=out)
        elif kind in ("render", "render_photo_motion"):
            from app.adapters import VideoAdapter
            from app import step6 as s6
            pid = payload.get("project_id") or project_id
            if not pid:
                raise RuntimeError("render job missing project_id")
            out = s6.render_project(conn, get_storage(CONFIG), VideoAdapter(OpenRouterAdapter(CONFIG, CONFIG.crm_log_path)), user_id, pid)
            log_event(CONFIG.crm_log_path, "job_done", user_id=str(user_id), job_id=str(jid), kind=kind, output=out)
        elif kind == "ffmpeg_effect":
            from app import effects as ef
            from app.adapters import VideoAdapter
            out = ef.execute_effect_render(conn, get_storage(CONFIG),
                                           VideoAdapter(OpenRouterAdapter(CONFIG, CONFIG.crm_log_path)),
                                           user_id, payload, job_id=jid)
            queue.set_result(conn, jid, {"render_id": out["render_id"], "project_id": out["project_id"],
                                         "effect": out["effect"], "file_path": out["file_path"],
                                         "asset_id": out["asset_id"], "duration_sec": out["duration_sec"]})
            log_event(CONFIG.crm_log_path, "effects_done", user_id=str(user_id), job_id=str(jid),
                      kind=kind, render_id=out["render_id"], effect=out["effect"])
            log_event(CONFIG.crm_log_path, "job_done", user_id=str(user_id), job_id=str(jid), kind=kind, output=out)
        elif kind == "media_fetch":
            from app import media_fetch as mf
            out = mf.execute_media_fetch(conn, get_storage(CONFIG), user_id, payload, job_id=jid)
            queue.set_result(conn, jid, {"asset_id": out["asset_id"], "source_url": out["source_url"],
                                         "platform": out["platform"], "uploader": out.get("uploader"),
                                         "duration": out.get("duration")})
            log_event(CONFIG.crm_log_path, "media_fetch_done", user_id=str(user_id), job_id=str(jid),
                      kind=kind, asset_id=out["asset_id"], source_url=out["source_url"],
                      platform=out["platform"], uploader=out.get("uploader"))
            log_event(CONFIG.crm_log_path, "job_done", user_id=str(user_id), job_id=str(jid), kind=kind, output=out)
        elif kind == "swap":
            from app import swap as sw
            out = sw.execute_swap(conn, get_storage(CONFIG), user_id, payload, job_id=jid)
            queue.set_result(conn, jid, {"render_id": out["render_id"], "project_id": out["project_id"],
                                         "kind": out["kind"], "lane": out["lane"],
                                         "file_path": out["file_path"], "asset_id": out["asset_id"],
                                         "duration_sec": out["duration_sec"], "chunks": out["chunks"],
                                         "dub": out.get("dub"),
                                         "source_asset_id": out["source_asset_id"]})
            log_event(CONFIG.crm_log_path, "job_done", user_id=str(user_id), job_id=str(jid), kind=kind, output=out)
        elif kind == "clip_cut":
            from app import clipcut as cc
            out = cc.execute_clip_cut(conn, get_storage(CONFIG), user_id, payload, job_id=jid)
            queue.set_result(conn, jid, {"project_id": out["project_id"],
                                         "source_asset_id": out["source_asset_id"],
                                         "source_url": out["source_url"],
                                         "source_duration_sec": out["source_duration_sec"],
                                         "count": out["count"], "shorts": out["shorts"]})
            log_event(CONFIG.crm_log_path, "job_done", user_id=str(user_id), job_id=str(jid), kind=kind, output=out)
        elif kind == "merge":
            from app import merge as mg
            out = mg.execute_merge(conn, get_storage(CONFIG), user_id, payload, job_id=jid)
            queue.set_result(conn, jid, {"render_id": out["render_id"], "project_id": out["project_id"],
                                         "asset_id": out["asset_id"], "file_path": out["file_path"],
                                         "duration_sec": out["duration_sec"],
                                         "video_render_id": out.get("video_render_id"),
                                         "video_asset_id": out.get("video_asset_id"),
                                         "audio_asset_id": out["audio_asset_id"], "mode": out["mode"],
                                         "pad_video": out.get("pad_video", False)})
            log_event(CONFIG.crm_log_path, "merge_done", user_id=str(user_id), job_id=str(jid),
                      kind=kind, render_id=out["render_id"])
            log_event(CONFIG.crm_log_path, "job_done", user_id=str(user_id), job_id=str(jid), kind=kind, output=out)
        elif kind == "prompt_edit":
            # Prompt-to-Edit reel: one plan, one ffmpeg render in the
            # worker, never in the request handler. Output is a new
            # finished_video + render row, same as /edit and /merge.
            from app import prompt_edit as pe
            out = pe.execute_prompt_edit(conn, get_storage(CONFIG), user_id, payload, job_id=jid)
            queue.set_result(conn, jid, {"render_id": out["render_id"], "project_id": out["project_id"],
                                         "asset_id": out["asset_id"], "file_path": out["file_path"],
                                         "duration_sec": out["duration_sec"],
                                         "download_path": out["download_path"], "url": out["url"],
                                         "title": out.get("title")})
            log_event(CONFIG.crm_log_path, "prompt_edit_done", user_id=str(user_id), job_id=str(jid),
                      kind=kind, render_id=out["render_id"], duration_sec=out["duration_sec"])
            log_event(CONFIG.crm_log_path, "job_done", user_id=str(user_id), job_id=str(jid), kind=kind, output=out)
        elif kind == "edit":
            # Composed edit job (trim + zoom + text + captions + music):
            # one ffmpeg pass in the worker, never in the handler.
            from app import edit_job as ej
            out = ej.execute_edit(conn, get_storage(CONFIG), user_id, payload, job_id=jid)
            queue.set_result(conn, jid, {"render_id": out["render_id"], "project_id": out["project_id"],
                                         "asset_id": out["asset_id"], "file_path": out["file_path"],
                                         "duration_sec": out["duration_sec"],
                                         "video_render_id": out.get("video_render_id"),
                                         "video_asset_id": out.get("video_asset_id"),
                                         "ops": out.get("ops")})
            log_event(CONFIG.crm_log_path, "edit_done", user_id=str(user_id), job_id=str(jid),
                      kind=kind, render_id=out["render_id"])
            log_event(CONFIG.crm_log_path, "job_done", user_id=str(user_id), job_id=str(jid), kind=kind, output=out)
        elif kind == "wan_video":
            # Wan 3.0 video generation (Qwen Cloud): create the async
            # task, poll to completion, download the MP4, store it as
            # a finished_video asset + render row. Terminal Wan
            # errors (not-configured / invalid-request / task-failed)
            # fail the job outright — retrying them is pointless, they
            # only change when Matt acts (adds the key, fixes the
            # request, changes the prompt/images). Transient errors
            # (api-error / timeout / download-failed) keep the normal
            # retry path via the outer except — a retry resumes the
            # stored wan_task_id instead of creating (and billing) a
            # second task.
            from app import wan as wn
            try:
                out = wn.execute_wan_video(conn, get_storage(CONFIG), user_id, payload, job_id=jid)
            except wn.WanError as e:
                queue.set_result(conn, jid, {"kind": e.kind, "error": e.message})
                if e.kind in (wn.KIND_NOT_CONFIGURED, wn.KIND_INVALID_REQUEST,
                              wn.KIND_TASK_FAILED):
                    _fail_now(conn, jid, e.message)
                    print(f"failed terminal {jid}: {e}"); return False
                raise
            queue.set_result(conn, jid, {"render_id": out["render_id"], "project_id": out["project_id"],
                                         "asset_id": out["asset_id"], "file_path": out["file_path"],
                                         "duration_sec": out["duration_sec"],
                                         "task_id": out["task_id"], "model": out["model"],
                                         "usage": out.get("usage")})
            log_event(CONFIG.crm_log_path, "wan_video_done", user_id=str(user_id), job_id=str(jid),
                      kind=kind, render_id=out["render_id"], task_id=out["task_id"],
                      model=out["model"], duration_sec=out["duration_sec"],
                      usage=out.get("usage"))
            log_event(CONFIG.crm_log_path, "job_done", user_id=str(user_id), job_id=str(jid), kind=kind, output=out)
        elif kind == "tiktok_draft":
            # TikTok Upload/draft: token refresh, optional hflip,
            # chunked upload to the creator's inbox, external_posts
            # log. Same job for swap_ugc, asset, and video_url. Terminal
            # errors (not-configured / not-connected / limit-reached /
            # token-expired / invalid-source) fail the job outright —
            # retrying them is pointless. Transient errors (tiktok-error
            # / upload-failed, including a blip downloading video_url)
            # keep the normal retry path via the outer except.
            from app import tiktok_draft as td
            try:
                out = td.execute_tiktok_draft(conn, get_storage(CONFIG), user_id, payload, job_id=jid)
            except td.TikTokDraftError as e:
                queue.set_result(conn, jid, {"kind": e.kind, "error": e.message})
                if e.kind in (td.KIND_NOT_CONFIGURED, td.KIND_NOT_CONNECTED,
                              td.KIND_LIMIT_REACHED, td.KIND_TOKEN_EXPIRED,
                              td.KIND_INVALID_SOURCE):
                    _fail_now(conn, jid, e.message)
                    print(f"failed terminal {jid}: {e}"); return False
                raise
            queue.set_result(conn, jid, {"publish_id": out["publish_id"],
                                         "external_post_id": out["external_post_id"],
                                         "render_id": out["render_id"],
                                         "asset_id": out.get("asset_id"),
                                         "source": out["source"],
                                         "flip": out["flip"], "status": "sent"})
            log_event(CONFIG.crm_log_path, "tiktok_draft_done", user_id=str(user_id), job_id=str(jid),
                      kind=kind, publish_id=out["publish_id"], external_post_id=out["external_post_id"],
                      source=out["source"], flip=out["flip"])
            log_event(CONFIG.crm_log_path, "job_done", user_id=str(user_id), job_id=str(jid), kind=kind, output=out)
        else:
            raise RuntimeError(f"unknown job kind: {kind}")
        queue.finish(conn, jid, True); print(f"done {jid} {kind}"); return True
    except Exception as e:
        import traceback
        traceback.print_exc()
        try:
            conn.rollback()
        except Exception:
            pass
        queue.finish(conn, jid, False, error=str(e)); print(f"failed {jid}: {e}"); return False

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--once", action="store_true"); ap.parse_args()
    run_once()
