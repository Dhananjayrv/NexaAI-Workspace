"""
Security Middleware Package for NexaAI Workspace.

Provides comprehensive security middleware for FastAPI:
- Security headers (CSP, HSTS, X-Frame-Options, etc.)
- Request validation and size limits
- IP allowlist/blocklist
- Suspicious activity detection
- API key validation
- Webhook signature verification
"""
from app.core.middleware.security_headers import SecurityHeadersMiddleware
from app.core.middleware.validation import RequestValidationMiddleware
from app.core.middleware.ip_filter import IPFilterMiddleware
from app.core.middleware.suspicious_activity import SuspiciousActivityMiddleware
from app.core.middleware.api_key import APIKeyValidationMiddleware
from app.core.middleware.webhook import WebhookSignatureMiddleware

__all__ = [
    "SecurityHeadersMiddleware",
    "RequestValidationMiddleware",
    "IPFilterMiddleware",
    "SuspiciousActivityMiddleware",
    "APIKeyValidationMiddleware",
    "WebhookSignatureMiddleware",
]