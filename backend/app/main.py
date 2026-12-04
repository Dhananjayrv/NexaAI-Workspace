"""
NexaAI Workspace - Main FastAPI Application Entry Point.

Unified FastAPI application with comprehensive security hardening:
- Security headers (CSP, HSTS, X-Frame-Options, etc.)
- Request validation and size limits
- IP allowlist/blocklist
- Suspicious activity detection
- API key validation
- Webhook signature verification
- Rate limiting with tiered limits
- Structured logging and audit trails
"""
import logging
from contextlib import asynccontextmanager

import sentry_sdk
import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.routing import APIRoute
from starlette.middleware.sessions import SessionMiddleware
from starlette.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.db_async import close_db_async, init_db_async
from app.core.exceptions import register_exception_handlers
from app.core.middleware import (
    SecurityHeadersMiddleware,
    RequestValidationMiddleware,
    IPFilterMiddleware,
    SuspiciousActivityMiddleware,
    APIKeyValidationMiddleware,
    WebhookSignatureMiddleware,
)
from app.core.rate_limiter import rate_limit_middleware, rate_limiter_lifespan

# Configure structured logging
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer() if settings.LOG_FORMAT == "json" else structlog.dev.ConsoleRenderer(),
    ],
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    wrapper_class=structlog.stdlib.BoundLogger,
    cache_logger_on_first_use=True,
)

# Set standard library logging to use structlog
logging.basicConfig(
    format="%(message)s",
    level=getattr(logging, settings.LOG_LEVEL),
    handlers=[logging.StreamHandler()],
)

logger = structlog.get_logger(__name__)


def custom_generate_unique_id(route: APIRoute) -> str:
    """Generate unique operation IDs for OpenAPI based on tags and route name."""
    tag = route.tags[0] if route.tags else "default"
    return f"{tag}-{route.name}"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager for startup/shutdown events."""
    # Startup
    logger.info("starting_application", environment=settings.FASTAPI_ENV)

    # Initialize Sentry
    if settings.SENTRY_DSN and settings.FASTAPI_ENV != "development":
        sentry_sdk.init(
            dsn=str(settings.SENTRY_DSN),
            enable_tracing=True,
            traces_sample_rate=settings.SENTRY_TRACES_SAMPLE_RATE,
            profiles_sample_rate=settings.SENTRY_PROFILES_SAMPLE_RATE,
            environment=settings.FASTAPI_ENV,
        )
        logger.info("sentry_initialized")

    # Initialize database
    await init_db_async()
    logger.info("database_initialized")

    # Initialize rate limiter
    async with rate_limiter_lifespan(app):
        logger.info("rate_limiter_initialized")
        yield

    # Shutdown
    logger.info("shutting_down_application")
    await close_db_async()
    logger.info("database_closed")


# Create FastAPI application
app = FastAPI(
    title=settings.PROJECT_NAME,
    description="""
# NexaAI Workspace API

Unified AI-powered workspace platform with:
- **Multi-tenant workspaces** with role-based access control
- **AI chat** with streaming SSE responses
- **RAG (Retrieval-Augmented Generation)** with document processing
- **Multi-provider AI support** (OpenAI, Anthropic, Google, Groq, Ollama, etc.)
- **File storage & processing** with pgvector embeddings
- **Billing & subscriptions** via Stripe
- **API keys** for programmatic access
- **Audit logging** for compliance

## Authentication

Most endpoints require authentication via JWT Bearer token:
```
Authorization: Bearer <access_token>
```

## Rate Limiting

API endpoints are rate limited. Response headers include:
- `X-RateLimit-Limit`: Maximum requests allowed
- `X-RateLimit-Remaining`: Requests remaining in window
- `X-RateLimit-Reset`: Unix timestamp when limit resets

## Versioning

API version is in the URL path: `/api/v1/`
""",
    version="0.1.0",
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url=f"{settings.API_V1_STR}/docs",
    redoc_url=f"{settings.API_V1_STR}/redoc",
    generate_unique_id_function=custom_generate_unique_id,
    lifespan=lifespan,
    contact={
        "name": "Dhananjay Kumar Singh",
        "url": "https://github.com/Dhananjayrv",
        "email": "kdhananjay444@gmail.com",
    },
    license_info={
        "name": "MIT",
        "url": "https://opensource.org/licenses/MIT",
    },
    servers=[
        {"url": "http://localhost:8000", "description": "Development server"},
        {"url": "https://api.nexai.workspace", "description": "Production server"},
    ],
)

# ============================================================
# SECURITY MIDDLEWARE (Order matters - first added = outermost)
# ============================================================

# 1. Security Headers (outermost - applies to all responses)
app.add_middleware(
    SecurityHeadersMiddleware,
    enable_hsts=settings.FASTAPI_ENV == "production",
    hsts_max_age=31536000,
    hsts_include_subdomains=True,
    hsts_preload=True,
    enable_csp=True,
    csp_report_only=settings.FASTAPI_ENV == "development",
    enable_coop=True,
    enable_corp=True,
    enable_coep=True,
)

# 2. Request Validation (validates size, content-type, sanitizes input)
app.add_middleware(
    RequestValidationMiddleware,
    max_request_size=settings.STORAGE_MAX_FILE_SIZE,
    enable_sanitization=True,
    enable_attack_detection=True,
    log_attacks=True,
)

# 3. IP Filter (allowlist/blocklist)
if hasattr(settings, "IP_ALLOWLIST") or hasattr(settings, "IP_BLOCKLIST"):
    app.add_middleware(
        IPFilterMiddleware,
        global_allowlist=getattr(settings, "IP_ALLOWLIST", None),
        global_blocklist=getattr(settings, "IP_BLOCKLIST", None),
        admin_allowlist=getattr(settings, "IP_ADMIN_ALLOWLIST", None),
        api_allowlist=getattr(settings, "IP_API_ALLOWLIST", None),
        enable_redis_sync=False,  # Enable when Redis is configured
    )

# 4. Suspicious Activity Detection
app.add_middleware(
    SuspiciousActivityMiddleware,
    redis_client=None,  # Set when Redis is configured
    enable_geoip=False,  # Enable with GeoIP database
    log_only=settings.FASTAPI_ENV == "development",
)

# 5. API Key Validation
app.add_middleware(
    APIKeyValidationMiddleware,
    require_api_key_for_paths=[
        "/api/v1/ai/",
        "/api/v1/chat/",
        "/api/v1/files/",
        "/api/v1/usage/",
        "/api/v1/workspaces/",
        "/api/v1/projects/",
    ],
    excluded_paths=[
        "/api/v1/auth/",
        "/api/v1/health",
        "/docs",
        "/redoc",
        "/openapi.json",
    ],
    rate_limit_enabled=True,
    track_usage=True,
)

# 6. Webhook Signature Verification
app.add_middleware(
    WebhookSignatureMiddleware,
    providers={
        "stripe": {
            "secret": getattr(settings, "STRIPE_WEBHOOK_SECRET", ""),
            "header": "stripe-signature",
        },
        "github": {
            "secret": getattr(settings, "GITHUB_WEBHOOK_SECRET", ""),
            "header": "x-hub-signature-256",
        },
    },
    webhook_paths={
        "/api/v1/billing/webhook/stripe": "stripe",
        "/api/v1/webhooks/github": "github",
    },
    require_signature=True,
    log_failures=True,
)

# 7. CORS Middleware (restrictive configuration)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "X-API-Key",
        "X-CSRF-Token",
        "X-Requested-With",
    ],
    expose_headers=[
        "X-RateLimit-Limit",
        "X-RateLimit-Remaining",
        "X-RateLimit-Reset",
        "X-CSRF-Token",
    ],
    max_age=3600,
)

# 8. Session Middleware (for OAuth flows)
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.SECRET_KEY,
    max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    same_site="strict",
    https_only=settings.FASTAPI_ENV == "production",
)

# 9. Rate Limiting Middleware (innermost - adds headers to responses)
app.middleware("http")(rate_limit_middleware)

# Register exception handlers
register_exception_handlers(app)

# Include API router
app.include_router(api_router, prefix=settings.API_V1_STR)


# Health check endpoint (outside API versioning for load balancers)
@app.get("/health", tags=["health"])
async def health_check():
    """Basic health check for load balancers."""
    return {"status": "healthy", "service": "nexaai-workspace"}


@app.get("/health/ready", tags=["health"])
async def readiness_check(request: Request):
    """Readiness check including database connectivity."""
    from app.core.db_async import async_engine
    from sqlalchemy import text

    try:
        async with async_engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return {"status": "ready", "database": "connected"}
    except Exception as e:
        logger.error("readiness_check_failed", error=str(e))
        return JSONResponse(
            status_code=503,
            content={"status": "not ready", "database": "disconnected", "error": str(e)},
        )


@app.get("/health/live", tags=["health"])
async def liveness_check():
    """Liveness check for Kubernetes."""
    return {"status": "alive"}


# Root endpoint
@app.get("/", tags=["root"])
async def root():
    """API root endpoint with basic info."""
    return {
        "name": settings.PROJECT_NAME,
        "version": "0.1.0",
        "description": "NexaAI Workspace API",
        "docs_url": f"{settings.API_V1_STR}/docs",
        "health_url": "/health",
        "contact": {
            "email": "kdhananjay444@gmail.com",
            "github": "https://github.com/Dhananjayrv",
            "linkedin": "https://www.linkedin.com/in/dhananjay-kumar-singh-1b2688236/",
        },
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.FASTAPI_ENV == "development",
        log_config=None,  # Use structlog instead
    )