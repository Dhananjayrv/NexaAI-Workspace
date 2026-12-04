"""
Core package for NexaAI Workspace.

Exposes core configuration, security, database, exceptions, and rate limiting.
"""
from app.core.config import settings
from app.core.security import (
    get_password_hash,
    verify_password,
    create_access_token,
    create_refresh_token,
    verify_token,
    ALGORITHM,
)
from app.core.db_async import (
    async_engine,
    async_session_factory,
    get_async_session,
    get_async_session_context,
    init_db_async,
    close_db_async,
)
from app.core.exceptions import (
    NexaAIException,
    ValidationError,
    NotFoundError,
    ConflictError,
    UnauthorizedError,
    ForbiddenError,
    RateLimitError,
    AIProviderError,
    AIProviderRateLimitedError,
    AIContentFilteredError,
    BillingError,
    StorageError,
    ServiceUnavailableError,
    ErrorCode,
    register_exception_handlers,
)
from app.core.rate_limiter import (
    RateLimiter,
    RateLimitConfig,
    RateLimitDependency,
    rate_limiter,
    rate_limiter_lifespan,
    get_login_rate_limiter,
    get_register_rate_limiter,
    get_password_reset_rate_limiter,
    get_api_rate_limiter,
    get_chat_rate_limiter,
    get_file_upload_rate_limiter,
    get_default_rate_limiter,
)

__all__ = [
    # Config
    "settings",
    # Security
    "get_password_hash",
    "verify_password",
    "create_access_token",
    "create_refresh_token",
    "verify_token",
    "ALGORITHM",
    # Database
    "async_engine",
    "async_session_factory",
    "get_async_session",
    "get_async_session_context",
    "init_db_async",
    "close_db_async",
    # Exceptions
    "NexaAIException",
    "ValidationError",
    "NotFoundError",
    "ConflictError",
    "UnauthorizedError",
    "ForbiddenError",
    "RateLimitError",
    "AIProviderError",
    "AIProviderRateLimitedError",
    "AIContentFilteredError",
    "BillingError",
    "StorageError",
    "ServiceUnavailableError",
    "ErrorCode",
    "register_exception_handlers",
    # Rate Limiting
    "RateLimiter",
    "RateLimitConfig",
    "RateLimitDependency",
    "rate_limiter",
    "rate_limiter_lifespan",
    "get_login_rate_limiter",
    "get_register_rate_limiter",
    "get_password_reset_rate_limiter",
    "get_api_rate_limiter",
    "get_chat_rate_limiter",
    "get_file_upload_rate_limiter",
    "get_default_rate_limiter",
]