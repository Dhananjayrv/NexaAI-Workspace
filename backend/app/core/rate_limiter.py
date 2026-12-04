"""
Redis-based rate limiting for NexaAI Workspace.

Provides distributed rate limiting using Redis with sliding window
and token bucket algorithms. Supports per-user, per-IP, per-API-key,
and global rate limits.
"""
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Optional

import redis.asyncio as redis
from fastapi import Request, HTTPException, status

from app.core.config import settings
from app.core.exceptions import RateLimitError, ErrorCode


@dataclass
class RateLimitConfig:
    """Rate limit configuration."""

    requests: int
    window_seconds: int
    key_prefix: str = "ratelimit"

    @classmethod
    def from_string(cls, rate_string: str, key_prefix: str = "ratelimit") -> "RateLimitConfig":
        """Parse rate limit string like '100/minute' or '1000/hour'."""
        try:
            requests_str, window_str = rate_string.split("/")
            requests = int(requests_str)

            window_map = {
                "second": 1,
                "minute": 60,
                "hour": 3600,
                "day": 86400,
                "week": 604800,
                "month": 2592000,
            }
            window_seconds = window_map.get(window_str.rstrip("s"), 60)

            return cls(requests=requests, window_seconds=window_seconds, key_prefix=key_prefix)
        except (ValueError, AttributeError):
            return cls(requests=100, window_seconds=60, key_prefix=key_prefix)


class RateLimiter:
    """Redis-based rate limiter with sliding window algorithm."""

    def __init__(self, redis_client: redis.Redis | None = None):
        self.redis = redis_client
        self._local_cache: dict[str, tuple[int, float]] = {}  # Fallback for when Redis is unavailable

    async def initialize(self) -> None:
        """Initialize Redis connection if not provided."""
        if self.redis is None:
            self.redis = redis.from_url(
                str(settings.REDIS_URL),
                max_connections=settings.REDIS_MAX_CONNECTIONS,
                socket_timeout=settings.REDIS_SOCKET_TIMEOUT,
                socket_connect_timeout=settings.REDIS_SOCKET_CONNECT_TIMEOUT,
                decode_responses=True,
            )

    async def close(self) -> None:
        """Close Redis connection."""
        if self.redis:
            await self.redis.close()
            self.redis = None

    async def check_rate_limit(
        self,
        key: str,
        config: RateLimitConfig,
        increment: bool = True,
    ) -> tuple[bool, dict[str, int]]:
        """
        Check if request is within rate limit.

        Returns:
            Tuple of (allowed, rate_limit_info)
            rate_limit_info contains: limit, remaining, reset_time, retry_after
        """
        if not settings.RATE_LIMIT_ENABLED:
            return True, {"limit": config.requests, "remaining": config.requests, "reset": 0, "retry_after": 0}

        if not self.redis:
            await self.initialize()

        now = time.time()
        window_start = now - config.window_seconds
        redis_key = f"{config.key_prefix}:{key}"

        try:
            # Use Redis sorted set for sliding window
            pipe = self.redis.pipeline()

            # Remove expired entries
            pipe.zremrangebyscore(redis_key, 0, window_start)

            # Count current requests in window
            pipe.zcard(redis_key)

            # Get oldest entry for reset time calculation
            pipe.zrange(redis_key, 0, 0, withscores=True)

            results = await pipe.execute()

            current_count = results[1]
            oldest_entry = results[2]

            # Calculate reset time
            if oldest_entry:
                reset_time = int(oldest_entry[0][1] + config.window_seconds)
            else:
                reset_time = int(now + config.window_seconds)

            remaining = max(0, config.requests - current_count)
            allowed = current_count < config.requests

            if allowed and increment:
                # Add current request
                await self.redis.zadd(redis_key, {f"{now}:{time.time_ns()}": now})
                # Set expiry on the key
                await self.redis.expire(redis_key, config.window_seconds + 1)
                remaining -= 1

            retry_after = 0
            if not allowed and oldest_entry:
                retry_after = max(1, int(oldest_entry[0][1] + config.window_seconds - now))

            return allowed, {
                "limit": config.requests,
                "remaining": remaining,
                "reset": reset_time,
                "retry_after": retry_after,
            }

        except Exception as e:
            # Fallback to local in-memory rate limiting if Redis fails
            return await self._local_fallback(key, config, increment)

    async def _local_fallback(
        self,
        key: str,
        config: RateLimitConfig,
        increment: bool,
    ) -> tuple[bool, dict[str, int]]:
        """Local in-memory fallback when Redis is unavailable."""
        now = time.time()
        window_start = now - config.window_seconds

        if key not in self._local_cache:
            self._local_cache[key] = (0, now)

        count, first_request = self._local_cache[key]

        # Reset if window expired
        if now - first_request > config.window_seconds:
            count = 0
            first_request = now

        allowed = count < config.requests
        remaining = max(0, config.requests - count)
        reset_time = int(first_request + config.window_seconds)

        if allowed and increment:
            count += 1
            self._local_cache[key] = (count, first_request)
            remaining -= 1

        retry_after = 0
        if not allowed:
            retry_after = max(1, int(first_request + config.window_seconds - now))

        # Cleanup old entries periodically
        if len(self._local_cache) > 10000:
            self._cleanup_local_cache(now)

        return allowed, {
            "limit": config.requests,
            "remaining": remaining,
            "reset": reset_time,
            "retry_after": retry_after,
        }

    def _cleanup_local_cache(self, now: float) -> None:
        """Remove expired entries from local cache."""
        keys_to_remove = []
        for key, (_, first_request) in self._local_cache.items():
            if now - first_request > 3600:  # Remove entries older than 1 hour
                keys_to_remove.append(key)
        for key in keys_to_remove:
            del self._local_cache[key]

    async def reset(self, key: str, config: RateLimitConfig) -> None:
        """Reset rate limit for a key."""
        redis_key = f"{config.key_prefix}:{key}"
        if self.redis:
            await self.redis.delete(redis_key)
        if key in self._local_cache:
            del self._local_cache[key]

    async def get_current_usage(self, key: str, config: RateLimitConfig) -> dict[str, int]:
        """Get current usage without incrementing."""
        return (await self.check_rate_limit(key, config, increment=False))[1]


# ============================================================
# RATE LIMIT DEPENDENCIES
# ============================================================
class RateLimitDependency:
    """FastAPI dependency for rate limiting."""

    def __init__(
        self,
        config: RateLimitConfig | str,
        key_func: callable = None,
        exempt_when: callable = None,
    ):
        if isinstance(config, str):
            self.config = RateLimitConfig.from_string(config)
        else:
            self.config = config
        self.key_func = key_func or self._default_key_func
        self.exempt_when = exempt_when
        self.limiter = RateLimiter()

    @staticmethod
    async def _default_key_func(request: Request) -> str:
        """Default key function using client IP."""
        # Check for forwarded IP
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            ip = forwarded.split(",")[0].strip()
        else:
            ip = request.client.host if request.client else "unknown"
        return f"ip:{ip}"

    async def __call__(self, request: Request) -> dict[str, int]:
        # Check exemption
        if self.exempt_when and await self.exempt_when(request):
            return {"limit": self.config.requests, "remaining": self.config.requests, "reset": 0, "retry_after": 0}

        # Generate rate limit key
        key = await self.key_func(request)

        # Check rate limit
        allowed, info = await self.limiter.check_rate_limit(key, self.config)

        # Add rate limit headers
        request.state.rate_limit = info

        if not allowed:
            raise RateLimitError(
                message="Rate limit exceeded",
                retry_after=info["retry_after"],
                details={"limit": info["limit"], "reset": info["reset"]},
            )

        return info


# ============================================================
# PREDEFINED RATE LIMITERS
# ============================================================
# Global rate limiter instance
rate_limiter = RateLimiter()


# Predefined rate limit dependencies
def get_login_rate_limiter() -> RateLimitDependency:
    """Rate limiter for login endpoints."""
    return RateLimitDependency(
        config=RateLimitConfig.from_string(settings.RATE_LIMIT_LOGIN, "ratelimit:login"),
        key_func=lambda r: f"ip:{r.client.host if r.client else 'unknown'}",
    )


def get_register_rate_limiter() -> RateLimitDependency:
    """Rate limiter for registration endpoints."""
    return RateLimitDependency(
        config=RateLimitConfig.from_string(settings.RATE_LIMIT_REGISTER, "ratelimit:register"),
        key_func=lambda r: f"ip:{r.client.host if r.client else 'unknown'}",
    )


def get_password_reset_rate_limiter() -> RateLimitDependency:
    """Rate limiter for password reset endpoints."""
    return RateLimitDependency(
        config=RateLimitConfig.from_string(settings.RATE_LIMIT_PASSWORD_RESET, "ratelimit:password_reset"),
        key_func=lambda r: f"ip:{r.client.host if r.client else 'unknown'}",
    )


def get_api_rate_limiter() -> RateLimitDependency:
    """Rate limiter for API key endpoints."""
    return RateLimitDependency(
        config=RateLimitConfig.from_string(settings.RATE_LIMIT_API_KEY, "ratelimit:api"),
        key_func=lambda r: f"api_key:{getattr(r.state, 'api_key_id', 'unknown')}",
    )


def get_chat_rate_limiter() -> RateLimitDependency:
    """Rate limiter for chat endpoints."""
    return RateLimitDependency(
        config=RateLimitConfig.from_string(settings.RATE_LIMIT_CHAT, "ratelimit:chat"),
        key_func=lambda r: f"user:{getattr(r.state, 'user_id', 'unknown')}",
    )


def get_file_upload_rate_limiter() -> RateLimitDependency:
    """Rate limiter for file upload endpoints."""
    return RateLimitDependency(
        config=RateLimitConfig.from_string(settings.RATE_LIMIT_FILE_UPLOAD, "ratelimit:file_upload"),
        key_func=lambda r: f"user:{getattr(r.state, 'user_id', 'unknown')}",
    )


def get_default_rate_limiter() -> RateLimitDependency:
    """Default rate limiter for general API endpoints."""
    return RateLimitDependency(
        config=RateLimitConfig.from_string(settings.RATE_LIMIT_DEFAULT, "ratelimit:default"),
        key_func=lambda r: f"user:{getattr(r.state, 'user_id', r.client.host if r.client else 'unknown')}",
    )


# ============================================================
# MIDDLEWARE
# ============================================================
async def rate_limit_middleware(request: Request, call_next):
    """Middleware to add rate limit headers to all responses."""
    response = await call_next(request)

    # Add rate limit headers if available
    if hasattr(request.state, "rate_limit"):
        info = request.state.rate_limit
        response.headers["X-RateLimit-Limit"] = str(info["limit"])
        response.headers["X-RateLimit-Remaining"] = str(info["remaining"])
        response.headers["X-RateLimit-Reset"] = str(info["reset"])

    return response


@asynccontextmanager
async def rate_limiter_lifespan(app):
    """Lifespan context manager for rate limiter."""
    await rate_limiter.initialize()
    yield
    await rate_limiter.close()