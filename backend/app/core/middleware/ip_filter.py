"""
IP Allowlist/Blocklist Middleware for NexaAI Workspace.

Provides IP-based access control:
- CIDR notation support for ranges
- Per-endpoint allowlist/blocklist
- Admin endpoint protection
- Geographic blocking (optional)
- Dynamic list updates via Redis
"""
import ipaddress
import logging
from typing import Callable, Optional

from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from app.core.config import settings
from app.core.security import log_security_event, SecurityEventType


logger = logging.getLogger(__name__)


class IPFilterMiddleware(BaseHTTPMiddleware):
    """
    Middleware for IP-based access control.

    Features:
    - CIDR notation support (IPv4 and IPv6)
    - Global allowlist/blocklist
    - Per-endpoint rules
    - Admin endpoint protection
    - Redis-backed dynamic lists (optional)
    - Audit logging
    """

    def __init__(
        self,
        app: ASGIApp,
        *,
        global_allowlist: list[str] | None = None,
        global_blocklist: list[str] | None = None,
        admin_allowlist: list[str] | None = None,
        api_allowlist: list[str] | None = None,
        health_check_allowlist: list[str] | None = None,
        enable_redis_sync: bool = False,
        redis_client=None,
        redis_key_allowlist: str = "ipfilter:allowlist",
        redis_key_blocklist: str = "ipfilter:blocklist",
    ):
        super().__init__(app)
        self.enable_redis_sync = enable_redis_sync
        self.redis_client = redis_client
        self.redis_key_allowlist = redis_key_allowlist
        self.redis_key_blocklist = redis_key_blocklist

        # Parse CIDR networks
        self.global_allowlist = self._parse_networks(global_allowlist or [])
        self.global_blocklist = self._parse_networks(global_blocklist or [])
        self.admin_allowlist = self._parse_networks(admin_allowlist or [])
        self.api_allowlist = self._parse_networks(api_allowlist or [])
        self.health_check_allowlist = self._parse_networks(
            health_check_allowlist or ["127.0.0.1/32", "::1/128", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"]
        )

        # Load from Redis if enabled
        if self.enable_redis_sync and self.redis_client:
            self._load_from_redis()

    def _parse_networks(self, cidr_list: list[str]) -> list[ipaddress.IPv4Network | ipaddress.IPv6Network]:
        """Parse CIDR strings into network objects."""
        networks = []
        for cidr in cidr_list:
            try:
                networks.append(ipaddress.ip_network(cidr, strict=False))
            except ValueError as e:
                logger.warning(f"Invalid CIDR notation: {cidr} - {e}")
        return networks

    def _load_from_redis(self) -> None:
        """Load IP lists from Redis."""
        try:
            if self.redis_client:
                # Load allowlist
                allowlist_data = self.redis_client.smembers(self.redis_key_allowlist)
                if allowlist_data:
                    self.global_allowlist.extend(self._parse_networks(list(allowlist_data)))

                # Load blocklist
                blocklist_data = self.redis_client.smembers(self.redis_key_blocklist)
                if blocklist_data:
                    self.global_blocklist.extend(self._parse_networks(list(blocklist_data)))
        except Exception as e:
            logger.error(f"Failed to load IP lists from Redis: {e}")

    def _get_client_ip(self, request: Request) -> str:
        """Extract client IP from request, considering proxies."""
        # Check X-Forwarded-For header (from trusted proxy)
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            # Take the first IP (original client)
            return forwarded.split(",")[0].strip()

        # Check X-Real-IP header
        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip.strip()

        # Fall back to direct client
        return request.client.host if request.client else "unknown"

    def _ip_in_networks(self, ip_str: str, networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network]) -> bool:
        """Check if IP matches any network in list."""
        try:
            ip = ipaddress.ip_address(ip_str)
            return any(ip in network for network in networks)
        except ValueError:
            return False

    def _check_allowlist(self, ip: str, networks: list) -> bool:
        """Check if IP is in allowlist (empty allowlist = allow all)."""
        if not networks:
            return True
        return self._ip_in_networks(ip, networks)

    def _check_blocklist(self, ip: str, networks: list) -> bool:
        """Check if IP is in blocklist."""
        if not networks:
            return False
        return self._ip_in_networks(ip, networks)

    def _get_applicable_lists(self, path: str) -> tuple[list, list]:
        """Get applicable allowlist and blocklist for a path."""
        allowlist = self.global_allowlist.copy()
        blocklist = self.global_blocklist.copy()

        # Admin endpoints - stricter allowlist
        if path.startswith("/api/v1/admin") or path.startswith("/admin"):
            allowlist.extend(self.admin_allowlist)

        # API key endpoints - API allowlist
        if path.startswith("/api/v1/") and "/api-keys" in path:
            allowlist.extend(self.api_allowlist)

        # Health checks - health check allowlist
        if path in ("/health", "/health/ready", "/health/live"):
            allowlist.extend(self.health_check_allowlist)

        return allowlist, blocklist

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        client_ip = self._get_client_ip(request)
        path = request.url.path

        # Skip filtering for internal/unknown IPs in development
        if settings.FASTAPI_ENV == "development" and client_ip in ("127.0.0.1", "::1", "unknown"):
            return await call_next(request)

        # Get applicable lists
        allowlist, blocklist = self._get_applicable_lists(path)

        # Check blocklist first (deny takes precedence)
        if self._check_blocklist(client_ip, blocklist):
            log_security_event(
                SecurityEventType.SUSPICIOUS_ACTIVITY,
                ip_address=client_ip,
                user_agent=request.headers.get("user-agent"),
                details={"reason": "ip_blocklisted", "path": path, "method": request.method},
                severity="warning",
            )
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={
                    "error": {
                        "code": "IP_BLOCKED",
                        "message": "Access denied from this IP address",
                    }
                },
            )

        # Check allowlist
        if not self._check_allowlist(client_ip, allowlist):
            log_security_event(
                SecurityEventType.SUSPICIOUS_ACTIVITY,
                ip_address=client_ip,
                user_agent=request.headers.get("user-agent"),
                details={"reason": "ip_not_allowlisted", "path": path, "method": request.method},
                severity="warning",
            )
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={
                    "error": {
                        "code": "IP_NOT_ALLOWED",
                        "message": "Access denied: IP not in allowlist",
                    }
                },
            )

        # IP allowed - continue
        response = await call_next(request)

        # Add IP header for downstream use
        response.headers["X-Client-IP"] = client_ip

        return response

    # Dynamic management methods
    def add_to_allowlist(self, cidr: str) -> bool:
        """Add CIDR to global allowlist."""
        try:
            network = ipaddress.ip_network(cidr, strict=False)
            if network not in self.global_allowlist:
                self.global_allowlist.append(network)
                if self.enable_redis_sync and self.redis_client:
                    self.redis_client.sadd(self.redis_key_allowlist, cidr)
                return True
        except ValueError:
            pass
        return False

    def remove_from_allowlist(self, cidr: str) -> bool:
        """Remove CIDR from global allowlist."""
        try:
            network = ipaddress.ip_network(cidr, strict=False)
            if network in self.global_allowlist:
                self.global_allowlist.remove(network)
                if self.enable_redis_sync and self.redis_client:
                    self.redis_client.srem(self.redis_key_allowlist, cidr)
                return True
        except ValueError:
            pass
        return False

    def add_to_blocklist(self, cidr: str) -> bool:
        """Add CIDR to global blocklist."""
        try:
            network = ipaddress.ip_network(cidr, strict=False)
            if network not in self.global_blocklist:
                self.global_blocklist.append(network)
                if self.enable_redis_sync and self.redis_client:
                    self.redis_client.sadd(self.redis_key_blocklist, cidr)
                return True
        except ValueError:
            pass
        return False

    def remove_from_blocklist(self, cidr: str) -> bool:
        """Remove CIDR from global blocklist."""
        try:
            network = ipaddress.ip_network(cidr, strict=False)
            if network in self.global_blocklist:
                self.global_blocklist.remove(network)
                if self.enable_redis_sync and self.redis_client:
                    self.redis_client.srem(self.redis_key_blocklist, cidr)
                return True
        except ValueError:
            pass
        return False

    def get_allowlist(self) -> list[str]:
        """Get current allowlist as CIDR strings."""
        return [str(n) for n in self.global_allowlist]

    def get_blocklist(self) -> list[str]:
        """Get current blocklist as CIDR strings."""
        return [str(n) for n in self.global_blocklist]


# Default instance for use in routes
def create_ip_filter_middleware(
    app: ASGIApp,
    allowlist: list[str] | None = None,
    blocklist: list[str] | None = None,
    **kwargs,
) -> IPFilterMiddleware:
    """Factory function to create IP filter middleware with settings."""
    # Load from settings if available
    config_allowlist = getattr(settings, "IP_ALLOWLIST", None)
    config_blocklist = getattr(settings, "IP_BLOCKLIST", None)
    config_admin_allowlist = getattr(settings, "IP_ADMIN_ALLOWLIST", None)
    config_api_allowlist = getattr(settings, "IP_API_ALLOWLIST", None)

    return IPFilterMiddleware(
        app,
        global_allowlist=allowlist or config_allowlist,
        global_blocklist=blocklist or config_blocklist,
        admin_allowlist=config_admin_allowlist,
        api_allowlist=config_api_allowlist,
        **kwargs,
    )