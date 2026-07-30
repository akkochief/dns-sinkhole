import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

DNS_HOST = os.getenv("DNS_HOST", "0.0.0.0")
DNS_PORT = int(os.getenv("DNS_PORT", 5354))
WEB_HOST = os.getenv("WEB_HOST", "0.0.0.0")
WEB_PORT = int(os.getenv("WEB_PORT", 8053))

UPSTREAM_DNS_PRIMARY = os.getenv("UPSTREAM_DNS_PRIMARY", "1.1.1.1")
UPSTREAM_DNS_SECONDARY = os.getenv("UPSTREAM_DNS_SECONDARY", "8.8.8.8")
UPSTREAM_DNS_PORT = int(os.getenv("UPSTREAM_DNS_PORT", 53))
UPSTREAM_TIMEOUT = float(os.getenv("UPSTREAM_TIMEOUT", 2.0))

SINKHOLE_IPV4 = os.getenv("SINKHOLE_IPV4", "0.0.0.0")
SINKHOLE_IPV6 = os.getenv("SINKHOLE_IPV6", "::")
SINKHOLE_TTL = int(os.getenv("SINKHOLE_TTL", 300))

DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)
DATABASE_PATH = DATA_DIR / "dns_sinkhole.db"
BLOCKLIST_CACHE_DIR = DATA_DIR / "blocklists"
BLOCKLIST_CACHE_DIR.mkdir(exist_ok=True)

DEFAULT_BLOCKLIST_URLS = [
    "https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts",
    "https://adaway.org/hosts.txt",
]

SEED_BLOCKED_DOMAINS = [
    "ads.doubleclick.net",
    "adservice.google.com",
    "adserver.yahoo.com",
    "analytics.facebook.com",
    "telemetry.microsoft.com",
    "track.adform.net",
    "pixel.wp.com",
    "metrics.icloud.com",
    "bad-malware-site.test",
    "phishing-example.org",
]
