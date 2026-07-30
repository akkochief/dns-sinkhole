import pytest
import os
import tempfile
from fastapi.testclient import TestClient

from core.database import DatabaseManager
from services.blocklist_manager import BlocklistManager
from api.api_server import create_api_app

@pytest.fixture
def temp_db():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    db = DatabaseManager(db_path=db_path)
    yield db
    if os.path.exists(db_path):
        os.remove(db_path)

@pytest.fixture
def blocklist_mgr(temp_db):
    bm = BlocklistManager(db_manager=temp_db)
    bm.blocked_domains = {"ads.doubleclick.net", "bad-ad.com"}
    bm.whitelisted_domains.clear()
    bm.custom_blocked_domains.clear()
    return bm

def test_blocklist_exact_and_subdomain_matching(blocklist_mgr):
    status, reason = blocklist_mgr.check_domain("ads.doubleclick.net")
    assert status == "BLOCKED"

    status, reason = blocklist_mgr.check_domain("sub.ads.doubleclick.net")
    assert status == "BLOCKED"

    status, reason = blocklist_mgr.check_domain("google.com")
    assert status == "ALLOWED"

def test_custom_rules_override(blocklist_mgr, temp_db):
    temp_db.add_custom_rule("ads.doubleclick.net", "ALLOW", "Whitelisted for testing")
    blocklist_mgr.reload_custom_rules()

    status, reason = blocklist_mgr.check_domain("ads.doubleclick.net")
    assert status == "WHITELISTED"

    temp_db.add_custom_rule("my-custom-tracker.com", "BLOCK", "Custom block")
    blocklist_mgr.reload_custom_rules()

    status, reason = blocklist_mgr.check_domain("my-custom-tracker.com")
    assert status == "BLOCKED"

def test_database_stats(temp_db):
    temp_db.log_query("127.0.0.1", "google.com", "A", "ALLOWED", "1.1.1.1:53", 12.5)
    temp_db.log_query("127.0.0.1", "ads.doubleclick.net", "A", "BLOCKED", None, 1.2)
    temp_db.log_query("192.168.1.50", "analytics.com", "AAAA", "BLOCKED", None, 0.9)

    stats = temp_db.get_summary_stats()
    assert stats["total_queries"] == 3
    assert stats["blocked_queries"] == 2
    assert stats["allowed_queries"] == 1
    assert stats["block_percentage"] == 66.67

    logs = temp_db.get_recent_logs(limit=10)
    assert len(logs) == 3

def test_api_endpoints(temp_db, blocklist_mgr):
    app = create_api_app(db_manager=temp_db, blocklist_manager=blocklist_mgr)
    client = TestClient(app)

    resp = client.get("/api/stats")
    assert resp.status_code == 200
    assert "total_queries" in resp.json()

    resp = client.get("/api/test-domain?domain=ads.doubleclick.net")
    assert resp.status_code == 200
    assert resp.json()["status"] == "BLOCKED"
    assert resp.json()["would_return_ip"] == "0.0.0.0"

    resp = client.post("/api/custom-rules", json={"domain": "api-blocked.com", "rule_type": "BLOCK", "comment": "test"})
    assert resp.status_code == 200
    assert resp.json()["success"] is True

    rules = client.get("/api/custom-rules").json()
    assert any(r["domain"] == "api-blocked.com" for r in rules)
