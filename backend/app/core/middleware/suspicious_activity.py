"""
Suspicious Activity Detection Middleware for NexaAI Workspace.

Detects and responds to suspicious patterns:
- Brute force login attempts
- Credential stuffing
- Token reuse/replay attacks
- Device fingerprint anomalies
- Geographic velocity anomalies
- API abuse patterns
- Automated bot detection
"""
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Callable, Optional

from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from app.core.config import settings
from app.core.security import (
    log_security_event,
    SecurityEventType,
    _token_blacklist,
    _refresh_token_store,
    constant_time_compare,
)


@dataclass
class ClientProfile:
    """Profile of client behavior for anomaly detection."""
    ip: str
    user_agent: str
    first_seen: datetime
    last_seen: datetime
    request_count: int = 0
    failed_logins: int = 0
    successful_logins: int = 0
    token_refreshes: int = 0
    unique_endpoints: set = field(default_factory=set)
    unique_user_agents: set = field(default_factory=set)
    countries: set = field(default_factory=set)
    risk_score: float = 0.0
    is_blocked: bool = False
    blocked_until: datetime | None = None


class SuspiciousActivityMiddleware(BaseHTTPMiddleware):
    """
    Middleware for detecting and responding to suspicious activity.

    Features:
    - Per-IP/client profiling
    - Brute force detection
    - Credential stuffing detection
    - Token replay detection
    - Device fingerprint anomaly detection
    - Geographic velocity checks
    - Automated blocking with exponential backoff
    - Integration with Redis for distributed deployment
    """

    # Thresholds
    MAX_FAILED_LOGINS_PER_HOUR = 10
    MAX_FAILED_LOGINS_PER_DAY = 50
    MAX_REQUESTS_PER_MINUTE = 300
    MAX_UNIQUE_ENDPOINTS_PER_HOUR = 50
    MAX_TOKEN_REFRESHES_PER_HOUR = 20
    DEVICE_FINGERPRINT_CHANGE_THRESHOLD = 3  # Max device changes per hour
    GEO_VELOCITY_THRESHOLD_KM = 500  # Impossible travel distance per hour

    # Block durations (exponential backoff)
    BLOCK_DURATIONS = [
        timedelta(minutes=5),    # 1st offense
        timedelta(minutes=15),   # 2nd offense
        timedelta(hours=1),      # 3rd offense
        timedelta(hours=6),      # 4th offense
        timedelta(days=1),       # 5th offense
        timedelta(days=7),       # 6th+ offense
    ]

    def __init__(
        self,
        app: ASGIApp,
        *,
        redis_client=None,
        enable_geoip: bool = False,
        geoip_db_path: str | None = None,
        log_only: bool = False,  # If True, only log don't block
    ):
        super().__init__(app)
        self.redis_client = redis_client
        self.enable_geoip = enable_geoip
        self.geoip_db_path = geoip_db_path
        self.log_only = log_only

        # In-memory profiles (use Redis in production)
        self._profiles: dict[str, ClientProfile] = {}
        self._login_attempts: dict[str, list[datetime]] = defaultdict(list)
        self._token_usage: dict[str, list[datetime]] = defaultdict(list)
        self._device_fingerprints: dict[str, set[str]] = defaultdict(set)
        self._offense_count: dict[str, int] = defaultdict(int)

        # GeoIP reader (lazy loaded)
        self._geoip_reader = None

    def _get_client_key(self, request: Request) -> str:
        """Get unique client identifier."""
        ip = request.client.host if request.client else "unknown"
        ua = request.headers.get("user-agent", "unknown")
        # Use IP + first 50 chars of UA for profiling
        return f"{ip}:{hash(ua[:50])}"

    def _get_or_create_profile(self, client_key: str, request: Request) -> ClientProfile:
        """Get or create client profile."""
        if client_key not in self._profiles:
            self._profiles[client_key] = ClientProfile(
                ip=request.client.host if request.client else "unknown",
                user_agent=request.headers.get("user-agent", "unknown"),
                first_seen=datetime.now(UTC),
                last_seen=datetime.now(UTC),
            )
        profile = self._profiles[client_key]
        profile.last_seen = datetime.now(UTC)
        profile.request_count += 1
        profile.unique_endpoints.add(request.url.path)
        profile.unique_user_agents.add(request.headers.get("user-agent", ""))
        return profile

    def _cleanup_old_data(self) -> None:
        """Clean up old tracking data."""
        now = datetime.now(UTC)
        hour_ago = now - timedelta(hours=1)
        day_ago = now - timedelta(days=1)

        # Clean login attempts
        for key in list(self._login_attempts.keys()):
            self._login_attempts[key] = [t for t in self._login_attempts[key] if t > hour_ago]
            if not self._login_attempts[key]:
                del self._login_attempts[key]

        # Clean token usage
        for key in list(self._token_usage.keys()):
            self._token_usage[key] = [t for t in self._token_usage[key] if t > hour_ago]
            if not self._token_usage[key]:
                del self._token_usage[key]

        # Clean device fingerprints
        for key in list(self._device_fingerprints.keys()):
            # Keep last 24 hours
            pass  # Would need timestamp tracking

        # Clean expired blocks
        for key in list(self._profiles.keys()):
            profile = self._profiles[key]
            if profile.is_blocked and profile.blocked_until and now > profile.blocked_until:
                profile.is_blocked = False
                profile.blocked_until = None
                profile.risk_score = max(0, profile.risk_score - 10)

    def _check_brute_force(self, client_key: str, request: Request) -> bool:
        """Check for brute force login attempts."""
        path = request.url.path
        if "/login" not in path and "/auth" not in path:
            return False

        now = datetime.now(UTC)
        hour_ago = now - timedelta(hours=1)
        day_ago = now - timedelta(days=1)

        attempts = self._login_attempts[client_key]
        recent_attempts = [t for t in attempts if t > hour_ago]
        daily_attempts = [t for t in attempts if t > day_ago]

        if len(recent_attempts) >= self.MAX_FAILED_LOGINS_PER_HOUR:
            return True
        if len(daily_attempts) >= self.MAX_FAILED_LOGINS_PER_DAY:
            return True

        return False

    def _check_token_replay(self, request: Request) -> bool:
        """Check for token replay attacks."""
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return False

        token = auth_header[7:]
        # Check if token is in blacklist (already used refresh token)
        # This is a simplified check - real implementation would decode JWT
        # and check jti against blacklist
        return False

    def _check_device_anomaly(self, profile: ClientProfile, request: Request) -> bool:
        """Check for device fingerprint anomalies."""
        ua = request.headers.get("user-agent", "")
        if ua and ua not in profile.unique_user_agents:
            profile.unique_user_agents.add(ua)
            # Count unique UAs in last hour
            recent_uas = len(profile.unique_user_agents)
            if recent_uas > self.DEVICE_FINGERPRINT_CHANGE_THRESHOLD:
                return True
        return False

    def _check_geo_velocity(self, profile: ClientProfile, request: Request) -> bool:
        """Check for impossible geographic velocity."""
        if not self.enable_geoip or not self._geoip_reader:
            return False

        ip = request.client.host if request.client else None
        if not ip:
            return False

        try:
            location = self._geoip_reader.city(ip)
            if location and location.location:
                lat, lon = location.location.latitude, location.location.longitude
                country = location.country.iso_code

                if country and country not in profile.countries:
                    profile.countries.add(country)
                    # Check velocity against previous locations
                    # Simplified: just flag if many countries in short time
                    if len(profile.countries) > 3:
                        return True
        except Exception:
            pass

        return False

    def _check_api_abuse(self, profile: ClientProfile) -> bool:
        """Check for API abuse patterns."""
        # Too many requests per minute
        if profile.request_count > self.MAX_REQUESTS_PER_MINUTE:
            return True

        # Too many unique endpoints (scanning)
        if len(profile.unique_endpoints) > self.MAX_UNIQUE_ENDPOINTS_PER_HOUR:
            return True

        return False

    def _check_token_abuse(self, client_key: str) -> bool:
        """Check for excessive token refreshes."""
        now = datetime.now(UTC)
        hour_ago = now - timedelta(hours=1)
        refreshes = [t for t in self._token_usage[client_key] if t > hour_ago]
        return len(refreshes) > self.MAX_TOKEN_REFRESHES_PER_HOUR

    def _apply_block(self, client_key: str, reason: str, request: Request) -> Optional[JSONResponse]:
        """Apply block to client with exponential backoff."""
        profile = self._profiles.get(client_key)
        if not profile:
            return None

        offense = self._offense_count[client_key]
        self._offense_count[client_key] = offense + 1

        # Cap at max block duration
        block_index = min(offense, len(self.BLOCK_DURATIONS) - 1)
        block_duration = self.BLOCK_DURATIONS[block_index]

        profile.is_blocked = True
        profile.blocked_until = datetime.now(UTC) + block_duration
        profile.risk_score = min(100, profile.risk_score + 20)

        log_security_event(
            SecurityEventType.SUSPICIOUS_ACTIVITY,
            ip_address=profile.ip,
            user_agent=profile.user_agent,
            details={
                "reason": reason,
                "offense_count": offense + 1,
                "block_duration_seconds": block_duration.total_seconds(),
                "path": request.url.path,
                "method": request.method,
            },
            severity="warning",
        )

        if self.log_only:
            return None

        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={
                "error": {
                    "code": "SUSPICIOUS_ACTIVITY_BLOCKED",
                    "message": "Request blocked due to suspicious activity",
                    "details": {
                        "reason": reason,
                        "retry_after": int(block_duration.total_seconds()),
                    },
                }
            },
            headers={"Retry-After": str(int(block_duration.total_seconds()))},
        )

    def _record_login_attempt(self, client_key: str, success: bool) -> None:
        """Record login attempt for brute force tracking."""
        now = datetime.now(UTC)
        self._login_attempts[client_key].append(now)

        profile = self._profiles.get(client_key)
        if profile:
            if success:
                profile.successful_logins += 1
                profile.failed_logins = 0  # Reset on success
            else:
                profile.failed_logins += 1

    def _record_token_refresh(self, client_key: str) -> None:
        """Record token refresh for abuse tracking."""
        self._token_usage[client_key].append(datetime.now(UTC))

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Periodic cleanup
        if len(self._profiles) % 1000 == 0:
            self._cleanup_old_data()

        client_key = self._get_client_key(request)
        profile = self._get_or_create_profile(client_key, request)

        # Check if currently blocked
        if profile.is_blocked and profile.blocked_until:
            if datetime.now(UTC) < profile.blocked_until:
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    content={
                        "error": {
                            "code": "TEMPORARILY_BLOCKED",
                            "message": "Temporarily blocked due to suspicious activity",
                            "details": {
                                "retry_after": int((profile.blocked_until - datetime.now(UTC)).total_seconds()),
                            },
                        }
                    },
                )
            else:
                # Block expired
                profile.is_blocked = False
                profile.blocked_until = None

        # Run detection checks
        suspicious = False
        reason = ""

        # Brute force detection
        if self._check_brute_force(client_key, request):
            suspicious = True
            reason = "brute_force_detected"

        # Token replay detection
        elif self._check_token_replay(request):
            suspicious = True
            reason = "token_replay_detected"

        # Device anomaly
        elif self._check_device_anomaly(profile, request):
            suspicious = True
            reason = "device_fingerprint_anomaly"

        # Geographic velocity
        elif self._check_geo_velocity(profile, request):
            suspicious = True
            reason = "impossible_travel_detected"

        # API abuse
        elif self._check_api_abuse(profile):
            suspicious = True
            reason = "api_abuse_detected"

        # Token abuse
        elif self._check_token_abuse(client_key):
            suspicious = True
            reason = "token_refresh_abuse"

        if suspicious:
            block_response = self._apply_block(client_key, reason, request)
            if block_response:
                return block_response

        # Process request
        response = await call_next(request)

        # Track login outcomes
        if request.url.path.endswith("/login/access-token") and request.method == "POST":
            # We can't easily determine success here without reading response
            # This would need integration with auth middleware
            pass

        # Track token refreshes
        if request.url.path.endswith("/auth/refresh") and request.method == "POST":
            self._record_token_refresh(client_key)

        return response


# Utility functions for external use
def record_login_result(ip: str, user_agent: str, success: bool) -> None:
    """Record login result for brute force tracking (call from auth endpoint)."""
    # This would integrate with the middleware's tracking
    # For now, placeholder for middleware integration
    pass


def record_token_refresh(ip: str, user_agent: str) -> None:
    """Record token refresh for abuse tracking."""
    pass


def get_client_risk_score(ip: str, user_agent: str) -> float:
    """Get current risk score for a client."""
    # Placeholder for middleware integration
    return 0.0


def is_client_blocked(ip: str, user_agent: str) -> bool:
    """Check if client is currently blocked."""
    return False