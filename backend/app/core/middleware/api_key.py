"""
API Key Validation Middleware for NexaAI Workspace.

Provides comprehensive API key authentication and validation:
- API key format validation
- Rate limiting per API key
- Scope/permission checking
- Key rotation support
- Usage tracking and analytics
- Integration with suspicious activity detection
"""
import hashlib
import logging
from typing import Callable, Optional

from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db_async import async_session_factory
from app.core.security import (
    verify_api_key,
    log_security_event,
    SecurityEventType,
    get_rate_limit_tier,
)
from app.models import APIKey, User

logger = logging.getLogger(__name__)


class APIKeyValidationMiddleware(BaseHTTPMiddleware):
    """
    Middleware for API key authentication and validation.

    Features:
    - API key extraction from header or query param
    - Secure key verification (Argon2id + pepper)
    - Rate limiting per key
    - Scope-based authorization
    - Usage tracking
    - Automatic key expiration handling
    - Integration with audit logging
    """

    # Header and query parameter names
    API_KEY_HEADER = "X-API-Key"
    API_KEY_QUERY_PARAM = "api_key"

    # Paths that require API key authentication
    API_KEY_PATHS = [
        "/api/v1/ai/",
        "/api/v1/chat/",
        "/api/v1/files/",
        "/api/v1/usage/",
        "/api/v1/workspaces/",
        "/api/v1/projects/",
    ]

    # Paths that are excluded from API key auth (use JWT instead)
    EXCLUDED_PATHS = [
        "/api/v1/auth/",
        "/api/v1/health",
        "/api/v1/admin/",
        "/docs",
        "/redoc",
        "/openapi.json",
    ]

    def __init__(
        self,
        app: ASGIApp,
        *,
        require_api_key_for_paths: list[str] | None = None,
        excluded_paths: list[str] | None = None,
        rate_limit_enabled: bool = True,
        track_usage: bool = True,
    ):
        super().__init__(app)
        self.require_api_key_for_paths = require_api_key_for_paths or self.API_KEY_PATHS
        self.excluded_paths = excluded_paths or self.EXCLUDED_PATHS
        self.rate_limit_enabled = rate_limit_enabled
        self.track_usage = track_usage

        # In-memory rate limit tracking (use Redis in production)
        self._rate_limit_store: dict[str, list[float]] = {}

    def _is_api_key_path(self, path: str) -> bool:
        """Check if path requires API key authentication."""
        # Check exclusions first
        for excluded in self.excluded_paths:
            if path.startswith(excluded):
                return False

        # Check required paths
        for required in self.require_api_key_for_paths:
            if path.startswith(required):
                return True

        return False

    def _extract_api_key(self, request: Request) -> Optional[str]:
        """Extract API key from request."""
        # Check header
        api_key = request.headers.get(self.API_KEY_HEADER)
        if api_key:
            return api_key.strip()

        # Check query parameter (less secure, for convenience only)
        api_key = request.query_params.get(self.API_KEY_QUERY_PARAM)
        if api_key:
            return api_key.strip()

        return None

    def _get_rate_limit_key(self, api_key_id: str, tier: str) -> str:
        """Generate rate limit key for API key."""
        return f"ratelimit:apikey:{tier}:{api_key_id}"

    async def _check_rate_limit(self, api_key_id: str, tier: str, limit: int, window: int) -> bool:
        """Check rate limit for API key."""
        if not self.rate_limit_enabled:
            return True

        now = time.time()
        key = self._get_rate_limit_key(api_key_id, tier)

        if key not in self._rate_limit_store:
            self._rate_limit_store[key] = []

        # Clean old entries
        window_start = now - window
        self._rate_limit_store[key] = [t for t in self._rate_limit_store[key] if t > window_start]

        # Check limit
        if len(self._rate_limit_store[key]) >= limit:
            return False

        # Add current request
        self._rate_limit_store[key].append(now)
        return True

    async def _validate_api_key(self, api_key: str) -> tuple[Optional[APIKey], Optional[User]]:
        """
        Validate API key against database.

        Returns:
            Tuple of (APIKey, User) if valid, (None, None) if invalid
        """
        # Extract prefix for lookup
        prefix = api_key[:12] if len(api_key) >= 12 else api_key

        async with async_session_factory() as session:
            # Find candidate keys by prefix
            result = await session.execute(
                select(APIKey).where(
                    APIKey.key_prefix == prefix,
                    APIKey.is_active == True,
                )
            )
            api_keys = result.scalars().all()

            # Verify against each candidate (constant time per key)
            for key_record in api_keys:
                if verify_api_key(api_key, key_record.key_hash):
                    # Check expiration
                    if key_record.expires_at and key_record.expires_at < datetime.now(UTC):
                        return None, None

                    # Get associated user
                    user_result = await session.execute(
                        select(User).where(User.id == key_record.user_id)
                    )
                    user = user_result.scalar_one_or_none()

                    if user and user.is_active:
                        return key_record, user

        return None, None

    async def _update_usage_stats(self, api_key: APIKey, request: Request) -> None:
        """Update API key usage statistics."""
        if not self.track_usage:
            return

        try:
            async with async_session_factory() as session:
                api_key.last_used_at = datetime.now(UTC)
                api_key.use_count += 1
                session.add(api_key)
                await session.commit()
        except Exception as e:
            logger.error(f"Failed to update API key usage stats: {e}")

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        path = request.url.path

        # Skip if not an API key path
        if not self._is_api_key_path(path):
            return await call_next(request)

        # Extract API key
        api_key = self._extract_api_key(request)
        if not api_key:
            # No API key provided - let other auth handle it
            return await call_next(request)

        # Validate API key
        api_key_record, user = await self._validate_api_key(api_key)

        if not api_key_record or not user:
            log_security_event(
                SecurityEventType.SUSPICIOUS_ACTIVITY,
                ip_address=request.client.host if request.client else None,
                user_agent=request.headers.get("user-agent"),
                details={
                    "reason": "invalid_api_key",
                    "path": path,
                    "prefix": api_key[:12] if len(api_key) >= 12 else api_key,
                },
                severity="warning",
            )
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={
                    "error": {
                        "code": "INVALID_API_KEY",
                        "message": "Invalid or expired API key",
                    }
                },
                headers={"WWW-Authenticate": 'Bearer realm="api"'},
            )

        # Check rate limit
        tier_config = get_rate_limit_tier(path)
        allowed = await self._check_rate_limit(
            str(api_key_record.id),
            "api",
            tier_config["requests"],
            tier_config["window"],
        )

        if not allowed:
            log_security_event(
                SecurityEventType.SUSPICIOUS_ACTIVITY,
                user_id=user.id,
                ip_address=request.client.host if request.client else None,
                user_agent=request.headers.get("user-agent"),
                details={
                    "reason": "api_key_rate_limit_exceeded",
                    "api_key_id": str(api_key_record.id),
                    "path": path,
                },
                severity="warning",
            )
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "error": {
                        "code": "RATE_LIMIT_EXCEEDED",
                        "message": "API key rate limit exceeded",
                        "details": {"retry_after": tier_config["window"]},
                    }
                },
                headers={
                    "Retry-After": str(tier_config["window"]),
                    "X-RateLimit-Limit": str(tier_config["requests"]),
                    "X-RateLimit-Remaining": "0",
                },
            )

        # Update usage stats
        await self._update_usage_stats(api_key_record, request)

        # Attach API key info to request state for downstream use
        request.state.api_key = api_key_record
        request.state.api_key_user = user
        request.state.auth_method = "api_key"

        # Log successful API key usage
        log_security_event(
            SecurityEventType.API_KEY_USE,
            user_id=user.id,
            ip_address=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
            details={
                "api_key_id": str(api_key_record.id),
                "api_key_name": api_key_record.name,
                "path": path,
                "method": request.method,
            },
            severity="info",
        )

        # Continue with request
        response = await call_next(request)

        # Add rate limit headers
        tier_config = get_rate_limit_tier(path)
        current_usage = len(self._rate_limit_store.get(
            self._get_rate_limit_key(str(api_key_record.id), "api"), []
        ))
        response.headers["X-RateLimit-Limit"] = str(tier_config["requests"])
        response.headers["X-RateLimit-Remaining"] = str(max(0, tier_config["requests"] - current_usage))
        response.headers["X-RateLimit-Reset"] = str(int(time.time() + tier_config["window"]))

        return response


# Dependency for FastAPI routes to get API key info
async def get_current_api_key(request: Request) -> Optional[APIKey]:
    """Get current API key from request state."""
    return getattr(request.state, "api_key", None)


async def get_current_api_key_user(request: Request) -> Optional[User]:
    """Get user associated with current API key."""
    return getattr(request.state, "api_key_user", None)


def require_api_key_scopes(*required_scopes: str):
    """Dependency factory for requiring specific API key scopes."""
    async def check_scopes(request: Request) -> APIKey:
        api_key = getattr(request.state, "api_key", None)
        if not api_key:
            from app.core.exceptions import UnauthorizedError, ErrorCode
            raise UnauthorizedError(
                message="API key required",
                error_code=ErrorCode.INVALID_API_KEY,
            )

        # Check scopes (assuming APIKey model has scopes field)
        key_scopes = getattr(api_key, "scopes", [])
        if not all(scope in key_scopes for scope in required_scopes):
            from app.core.exceptions import ForbiddenError, ErrorCode
            raise ForbiddenError(
                message=f"API key missing required scopes: {required_scopes}",
                error_code=ErrorCode.INSUFFICIENT_PERMISSIONS,
            )

        return api_key

    return check_scopes