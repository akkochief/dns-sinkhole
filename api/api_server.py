from fastapi import FastAPI, HTTPException, Query, BackgroundTasks
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from pathlib import Path
import logging

from core.database import DatabaseManager
from services.blocklist_manager import BlocklistManager
from config import BASE_DIR

logger = logging.getLogger("APIServer")

class RuleRequest(BaseModel):
    domain: str
    rule_type: str
    comment: Optional[str] = ""

def create_api_app(db_manager: DatabaseManager, blocklist_manager: BlocklistManager) -> FastAPI:
    app = FastAPI(title="Mini Pi-hole DNS Sinkhole API", version="1.0.0")

    static_dir = BASE_DIR / "web" / "static"
    static_dir.mkdir(parents=True, exist_ok=True)

    @app.get("/api/stats")
    def get_stats():
        stats = db_manager.get_summary_stats()
        stats["active_blocklist_rules"] = len(blocklist_manager.blocked_domains)
        stats["custom_blacklists"] = len(blocklist_manager.custom_blocked_domains)
        stats["custom_whitelists"] = len(blocklist_manager.whitelisted_domains)
        return stats

    @app.get("/api/logs")
    def get_logs(limit: int = 50, status: Optional[str] = None):
        return db_manager.get_recent_logs(limit=limit, filter_status=status)

    @app.get("/api/top-blocked")
    def get_top_blocked(limit: int = 10):
        return db_manager.get_top_blocked_domains(limit=limit)

    @app.get("/api/top-requested")
    def get_top_requested(limit: int = 10):
        return db_manager.get_top_requested_domains(limit=limit)

    @app.get("/api/top-clients")
    def get_top_clients(limit: int = 10):
        return db_manager.get_top_clients(limit=limit)

    @app.get("/api/custom-rules")
    def list_custom_rules():
        return db_manager.get_custom_rules()

    @app.post("/api/custom-rules")
    def add_custom_rule(rule: RuleRequest):
        try:
            db_manager.add_custom_rule(rule.domain, rule.rule_type, rule.comment or "")
            blocklist_manager.reload_custom_rules()
            return {"success": True, "message": f"Rule added for {rule.domain}"}
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e))

    @app.delete("/api/custom-rules/{domain}")
    def delete_custom_rule(domain: str):
        try:
            db_manager.remove_custom_rule(domain)
            blocklist_manager.reload_custom_rules()
            return {"success": True, "message": f"Rule deleted for {domain}"}
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e))

    @app.post("/api/blocklists/sync")
    def sync_blocklists(background_tasks: BackgroundTasks):
        def do_sync():
            res = blocklist_manager.sync_remote_blocklists()
            logger.info(f"Blocklists synced: {res}")
        background_tasks.add_task(do_sync)
        return {"success": True, "message": "Blocklist sync triggered in background"}

    @app.get("/api/test-domain")
    def test_domain_lookup(domain: str = Query(...)):
        status, reason = blocklist_manager.check_domain(domain)
        return {
            "domain": domain,
            "status": status,
            "reason": reason,
            "would_return_ip": "0.0.0.0" if status == 'BLOCKED' else "Upstream IP"
        }

    @app.get("/")
    def read_root():
        index_file = static_dir / "index.html"
        if index_file.exists():
            return FileResponse(index_file)
        return {"message": "DNS Sinkhole API is running. Web UI missing index.html"}

    app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="static")

    return app
