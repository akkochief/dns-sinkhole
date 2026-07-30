import sqlite3
import time
from typing import List, Dict, Any, Optional
from config import DATABASE_PATH

class DatabaseManager:
    def __init__(self, db_path=DATABASE_PATH):
        self.db_path = str(db_path)
        self.init_db()

    def get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def init_db(self):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS query_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp REAL NOT NULL,
                    client_ip TEXT NOT NULL,
                    domain TEXT NOT NULL,
                    qtype TEXT NOT NULL,
                    status TEXT NOT NULL,
                    upstream TEXT,
                    response_time_ms REAL NOT NULL
                )
            """)
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_logs_timestamp ON query_logs(timestamp);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_logs_status ON query_logs(status);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_logs_domain ON query_logs(domain);")
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS blocklist_sources (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url TEXT UNIQUE NOT NULL,
                    enabled INTEGER DEFAULT 1,
                    last_updated REAL,
                    rule_count INTEGER DEFAULT 0
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS custom_rules (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    domain TEXT UNIQUE NOT NULL,
                    rule_type TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    comment TEXT
                )
            """)
            conn.commit()

    def log_query(self, client_ip: str, domain: str, qtype: str, status: str, upstream: Optional[str], response_time_ms: float):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO query_logs (timestamp, client_ip, domain, qtype, status, upstream, response_time_ms) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (time.time(), client_ip, domain.lower().rstrip('.'), qtype, status, upstream, round(response_time_ms, 2))
            )
            conn.commit()

    def get_summary_stats(self) -> Dict[str, Any]:
        with self.get_connection() as conn:
            cursor = conn.cursor()
            total = cursor.execute("SELECT COUNT(*) FROM query_logs").fetchone()[0]
            blocked = cursor.execute("SELECT COUNT(*) FROM query_logs WHERE status = 'BLOCKED'").fetchone()[0]
            whitelisted = cursor.execute("SELECT COUNT(*) FROM query_logs WHERE status = 'WHITELISTED'").fetchone()[0]
            allowed = cursor.execute("SELECT COUNT(*) FROM query_logs WHERE status = 'ALLOWED'").fetchone()[0]
            avg_resp = cursor.execute("SELECT AVG(response_time_ms) FROM query_logs").fetchone()[0] or 0.0
            block_percentage = round((blocked / total * 100), 2) if total > 0 else 0.0
            return {
                "total_queries": total,
                "blocked_queries": blocked,
                "whitelisted_queries": whitelisted,
                "allowed_queries": allowed,
                "block_percentage": block_percentage,
                "avg_response_time_ms": round(avg_resp, 2)
            }

    def get_recent_logs(self, limit: int = 50, filter_status: Optional[str] = None) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            cursor = conn.cursor()
            if filter_status and filter_status.upper() != 'ALL':
                cursor.execute(
                    "SELECT * FROM query_logs WHERE status = ? ORDER BY id DESC LIMIT ?",
                    (filter_status.upper(), limit)
                )
            else:
                cursor.execute("SELECT * FROM query_logs ORDER BY id DESC LIMIT ?", (limit,))
            return [dict(row) for row in cursor.fetchall()]

    def get_top_blocked_domains(self, limit: int = 10) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT domain, COUNT(*) as count FROM query_logs WHERE status = 'BLOCKED' GROUP BY domain ORDER BY count DESC LIMIT ?",
                (limit,)
            )
            return [dict(row) for row in cursor.fetchall()]

    def get_top_requested_domains(self, limit: int = 10) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT domain, COUNT(*) as count FROM query_logs GROUP BY domain ORDER BY count DESC LIMIT ?",
                (limit,)
            )
            return [dict(row) for row in cursor.fetchall()]

    def get_top_clients(self, limit: int = 10) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT client_ip, COUNT(*) as count FROM query_logs GROUP BY client_ip ORDER BY count DESC LIMIT ?",
                (limit,)
            )
            return [dict(row) for row in cursor.fetchall()]

    def add_custom_rule(self, domain: str, rule_type: str, comment: str = ""):
        rule_type = rule_type.upper()
        if rule_type not in ("BLOCK", "ALLOW"):
            raise ValueError("rule_type must be BLOCK or ALLOW")
        domain = domain.lower().strip().rstrip('.')
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO custom_rules (domain, rule_type, created_at, comment) VALUES (?, ?, ?, ?) ON CONFLICT(domain) DO UPDATE SET rule_type = excluded.rule_type, comment = excluded.comment",
                (domain, rule_type, time.time(), comment)
            )
            conn.commit()

    def remove_custom_rule(self, domain: str):
        domain = domain.lower().strip().rstrip('.')
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM custom_rules WHERE domain = ?", (domain,))
            conn.commit()

    def get_custom_rules(self) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM custom_rules ORDER BY created_at DESC")
            return [dict(row) for row in cursor.fetchall()]
