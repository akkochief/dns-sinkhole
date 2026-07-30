import asyncio
import time
import socket
import logging
from typing import Optional
from dnslib import DNSRecord, RR, A, AAAA, QTYPE, RCODE
from config import (
    DNS_HOST, DNS_PORT, UPSTREAM_DNS_PRIMARY, UPSTREAM_DNS_PORT,
    UPSTREAM_TIMEOUT, SINKHOLE_IPV4, SINKHOLE_IPV6, SINKHOLE_TTL
)
from services.blocklist_manager import BlocklistManager
from core.database import DatabaseManager

logger = logging.getLogger("DNSServer")

class DNSServerProtocol(asyncio.DatagramProtocol):
    def __init__(self, blocklist_manager: BlocklistManager, db_manager: DatabaseManager, upstream_ip: str = UPSTREAM_DNS_PRIMARY, upstream_port: int = UPSTREAM_DNS_PORT):
        self.blocklist_manager = blocklist_manager
        self.db_manager = db_manager
        self.upstream_ip = upstream_ip
        self.upstream_port = upstream_port
        self.transport: Optional[asyncio.DatagramTransport] = None

    def connection_made(self, transport: asyncio.DatagramTransport):
        self.transport = transport
        logger.info("DNS Server DatagramProtocol connection established.")

    def datagram_received(self, data: bytes, addr: tuple):
        asyncio.create_task(self.handle_dns_query(data, addr))

    async def handle_dns_query(self, data: bytes, client_addr: tuple):
        start_time = time.time()
        client_ip = client_addr[0]
        try:
            request = DNSRecord.parse(data)
            qname = str(request.q.qname).rstrip('.')
            qtype_num = request.q.qtype
            qtype_str = QTYPE.get(qtype_num, f"TYPE{qtype_num}")
            status, reason = self.blocklist_manager.check_domain(qname)
            if status == 'BLOCKED':
                reply = request.reply()
                if qtype_str == 'A':
                    reply.add_answer(RR(request.q.qname, QTYPE.A, rdata=A(SINKHOLE_IPV4), ttl=SINKHOLE_TTL))
                elif qtype_str == 'AAAA':
                    reply.add_answer(RR(request.q.qname, QTYPE.AAAA, rdata=AAAA(SINKHOLE_IPV6), ttl=SINKHOLE_TTL))
                else:
                    reply.header.rcode = RCODE.NXDOMAIN
                response_bytes = reply.pack()
                self.transport.sendto(response_bytes, client_addr)
                elapsed_ms = (time.time() - start_time) * 1000
                self.db_manager.log_query(client_ip=client_ip, domain=qname, qtype=qtype_str, status='BLOCKED', upstream=None, response_time_ms=elapsed_ms)
                logger.debug(f"[BLOCKED] {client_ip} queried {qname} ({qtype_str}) -> 0.0.0.0 ({elapsed_ms:.1f}ms)")
            else:
                upstream_response, response_time = await self.forward_to_upstream(data)
                if upstream_response:
                    self.transport.sendto(upstream_response, client_addr)
                    self.db_manager.log_query(client_ip=client_ip, domain=qname, qtype=qtype_str, status=status, upstream=f"{self.upstream_ip}:{self.upstream_port}", response_time_ms=response_time)
                    logger.debug(f"[{status}] {client_ip} queried {qname} ({qtype_str}) via {self.upstream_ip} ({response_time:.1f}ms)")
                else:
                    reply = request.reply()
                    reply.header.rcode = RCODE.SERVFAIL
                    self.transport.sendto(reply.pack(), client_addr)
                    elapsed_ms = (time.time() - start_time) * 1000
                    self.db_manager.log_query(client_ip=client_ip, domain=qname, qtype=qtype_str, status='ERROR', upstream=f"{self.upstream_ip}:{self.upstream_port}", response_time_ms=elapsed_ms)
        except Exception as e:
            logger.error(f"Error handling DNS query from {client_ip}: {e}", exc_info=True)

    async def forward_to_upstream(self, raw_data: bytes) -> tuple[Optional[bytes], float]:
        start_t = time.time()
        loop = asyncio.get_running_loop()
        try:
            def send_udp():
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.settimeout(UPSTREAM_TIMEOUT)
                try:
                    sock.sendto(raw_data, (self.upstream_ip, self.upstream_port))
                    resp, _ = sock.recvfrom(4096)
                    return resp
                finally:
                    sock.close()
            response = await loop.run_in_executor(None, send_udp)
            elapsed_ms = (time.time() - start_t) * 1000
            return response, elapsed_ms
        except Exception as e:
            logger.warning(f"Upstream DNS query failed ({self.upstream_ip}): {e}")
            return None, (time.time() - start_t) * 1000


class LocalDNSServer:
    def __init__(self, host: str = DNS_HOST, port: int = DNS_PORT, upstream_ip: str = UPSTREAM_DNS_PRIMARY, blocklist_manager: Optional[BlocklistManager] = None, db_manager: Optional[DatabaseManager] = None):
        self.host = host
        self.port = port
        self.upstream_ip = upstream_ip
        self.db_manager = db_manager or DatabaseManager()
        self.blocklist_manager = blocklist_manager or BlocklistManager(db_manager=self.db_manager)
        self.transport = None
        self.protocol = None

    async def start(self):
        loop = asyncio.get_running_loop()
        logger.info(f"Starting DNS Sinkhole Server on UDP {self.host}:{self.port} (Upstream: {self.upstream_ip})...")
        self.transport, self.protocol = await loop.create_datagram_endpoint(
            lambda: DNSServerProtocol(
                blocklist_manager=self.blocklist_manager,
                db_manager=self.db_manager,
                upstream_ip=self.upstream_ip
            ),
            local_addr=(self.host, self.port)
        )
        logger.info(f"DNS Server is actively listening on UDP {self.host}:{self.port}")

    def stop(self):
        if self.transport:
            self.transport.close()
            logger.info("DNS Server stopped.")
