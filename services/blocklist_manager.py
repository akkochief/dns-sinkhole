import re
import requests
from pathlib import Path
from typing import Set, Tuple, List, Dict, Any
import logging
from config import BLOCKLIST_CACHE_DIR, DEFAULT_BLOCKLIST_URLS, SEED_BLOCKED_DOMAINS

logger = logging.getLogger("BlocklistManager")

class BlocklistManager:
    def __init__(self, db_manager=None):
        self.db_manager = db_manager
        self.blocked_domains: Set[str] = set()
        self.whitelisted_domains: Set[str] = set()
        self.custom_blocked_domains: Set[str] = set()
        self.load_initial_seed()
        self.reload_custom_rules()

    def sanitize_domain(self, domain: str) -> str:
        return domain.strip().lower().rstrip('.')

    def load_initial_seed(self):
        for d in SEED_BLOCKED_DOMAINS:
            self.blocked_domains.add(self.sanitize_domain(d))
        logger.info(f"Loaded {len(self.blocked_domains)} seed domains into blocklist.")

    def reload_custom_rules(self):
        if not self.db_manager:
            return
        self.whitelisted_domains.clear()
        self.custom_blocked_domains.clear()
        rules = self.db_manager.get_custom_rules()
        for rule in rules:
            domain = self.sanitize_domain(rule["domain"])
            if rule["rule_type"] == "ALLOW":
                self.whitelisted_domains.add(domain)
            elif rule["rule_type"] == "BLOCK":
                self.custom_blocked_domains.add(domain)

    def parse_hosts_file_content(self, content: str) -> Set[str]:
        domains = set()
        for line in content.splitlines():
            line = line.strip()
            if not line or line.startswith("#") or line.startswith("!"):
                continue
            if " #" in line:
                line = line.split(" #")[0].strip()
            parts = line.split()
            if len(parts) >= 2:
                ip, domain = parts[0], parts[1]
                if domain not in ("localhost", "localhost.localdomain", "local", "broadcasthost"):
                    domains.add(self.sanitize_domain(domain))
            elif len(parts) == 1:
                domain = parts[0]
                if re.match(r'^[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$', domain):
                    domains.add(self.sanitize_domain(domain))
        return domains

    def sync_remote_blocklists(self, urls: List[str] = DEFAULT_BLOCKLIST_URLS) -> Dict[str, Any]:
        total_added = 0
        sources_status = []
        for url in urls:
            try:
                resp = requests.get(url, timeout=5.0)
                if resp.status_code == 200:
                    domains = self.parse_hosts_file_content(resp.text)
                    self.blocked_domains.update(domains)
                    total_added += len(domains)
                    filename = re.sub(r'[^a-zA-Z0-9]', '_', url) + ".txt"
                    cache_file = BLOCKLIST_CACHE_DIR / filename
                    cache_file.write_text(resp.text, encoding='utf-8')
                    sources_status.append({"url": url, "success": True, "count": len(domains)})
                else:
                    sources_status.append({"url": url, "success": False, "error": f"HTTP {resp.status_code}"})
            except Exception as e:
                logger.warning(f"Failed to fetch blocklist from {url}: {e}")
                filename = re.sub(r'[^a-zA-Z0-9]', '_', url) + ".txt"
                cache_file = BLOCKLIST_CACHE_DIR / filename
                if cache_file.exists():
                    domains = self.parse_hosts_file_content(cache_file.read_text(encoding='utf-8'))
                    self.blocked_domains.update(domains)
                    sources_status.append({"url": url, "success": True, "count": len(domains), "cached": True})
                else:
                    sources_status.append({"url": url, "success": False, "error": str(e)})
        return {
            "total_blocked_rules": len(self.blocked_domains),
            "newly_synced": total_added,
            "sources": sources_status
        }

    def check_domain(self, domain: str) -> Tuple[str, str]:
        clean_domain = self.sanitize_domain(domain)
        parts = clean_domain.split('.')
        for i in range(len(parts)):
            subdomain = '.'.join(parts[i:])
            if subdomain in self.whitelisted_domains:
                return ('WHITELISTED', f"Whitelisted by rule '{subdomain}'")
        for i in range(len(parts)):
            subdomain = '.'.join(parts[i:])
            if subdomain in self.custom_blocked_domains:
                return ('BLOCKED', f"Blocked by custom rule '{subdomain}'")
        for i in range(len(parts)):
            subdomain = '.'.join(parts[i:])
            if subdomain in self.blocked_domains:
                return ('BLOCKED', f"Blocked by list rule '{subdomain}'")
        return ('ALLOWED', 'Not in blocklists')
