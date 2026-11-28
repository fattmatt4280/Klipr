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
import app.queue as queue

def get_conn():
    import psycopg2
    return psycopg2.connect(CONFIG.database_url)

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
            from app.storage import get_storage
            from app import step6 as s6
            pid = payload.get("project_id") or project_id
            if not pid:
                raise RuntimeError("render job missing project_id")
            out = s6.render_project(conn, get_storage(CONFIG), VideoAdapter(OpenRouterAdapter(CONFIG, CONFIG.crm_log_path)), user_id, pid)
            log_event(CONFIG.crm_log_path, "job_done", user_id=str(user_id), job_id=str(jid), kind=kind, output=out)
        elif kind == "ffmpeg_effect":
            from app import effects as ef
            from app.adapters import VideoAdapter
            from app.storage import get_storage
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
            from app.storage import get_storage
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
