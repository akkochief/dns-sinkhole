import argparse
import asyncio
import logging
import sys
import uvicorn

from config import DNS_HOST, DNS_PORT, WEB_HOST, WEB_PORT, UPSTREAM_DNS_PRIMARY
from core.database import DatabaseManager
from services.blocklist_manager import BlocklistManager
from core.dns_server import LocalDNSServer
from api.api_server import create_api_app

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("Main")

async def main():
    parser = argparse.ArgumentParser(description="Mini Pi-hole Local DNS Sinkhole")
    parser.add_argument("--dns-host", default=DNS_HOST)
    parser.add_argument("--dns-port", type=int, default=DNS_PORT)
    parser.add_argument("--web-host", default=WEB_HOST)
    parser.add_argument("--web-port", type=int, default=WEB_PORT)
    parser.add_argument("--upstream", default=UPSTREAM_DNS_PRIMARY)
    parser.add_argument("--sync-lists", action="store_true")

    args = parser.parse_args()

    logger.info("Initializing Mini Pi-hole Local DNS Sinkhole Engine...")

    db_manager = DatabaseManager()
    blocklist_manager = BlocklistManager(db_manager=db_manager)

    if args.sync_lists:
        logger.info("Syncing remote blocklists on startup...")
        res = blocklist_manager.sync_remote_blocklists()
        logger.info(f"Blocklists synced: {res['total_blocked_rules']} domains active.")

    dns_server = LocalDNSServer(
        host=args.dns_host,
        port=args.dns_port,
        upstream_ip=args.upstream,
        blocklist_manager=blocklist_manager,
        db_manager=db_manager
    )

    await dns_server.start()

    api_app = create_api_app(db_manager=db_manager, blocklist_manager=blocklist_manager)

    config = uvicorn.Config(app=api_app, host=args.web_host, port=args.web_port, log_level="info")
    web_server = uvicorn.Server(config)

    logger.info(f"Web Dashboard & REST API available at http://{args.web_host}:{args.web_port}")
    logger.info(f"DNS Server active on UDP {args.dns_host}:{args.dns_port}")
    logger.info("Press Ctrl+C to stop.")

    try:
        await web_server.serve()
    except asyncio.CancelledError:
        logger.info("Shutdown signal received.")
    finally:
        dns_server.stop()
        logger.info("Mini Pi-hole DNS Sinkhole cleanly stopped.")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Exiting on Ctrl+C.")
