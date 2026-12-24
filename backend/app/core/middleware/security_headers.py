"""
Security Headers Middleware for NexaAI Workspace.

Implements comprehensive security headers per OWASP recommendations:
- Content Security Policy (CSP) with nonce support
- HTTP Strict Transport Security (HSTS)
- X-Frame-Options
- X-Content-Type-Options
- Referrer-Policy
- Permissions-Policy
- Cross-Origin-Opener-Policy (COOP)
- Cross-Origin-Resource-Policy (CORP)
- Cross-Origin-Embedder-Policy (COEP)
"""
import secrets
from typing import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from app.core.config import settings


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """
    Middleware to add security headers to all responses.

    Configurable per environment (development vs production).
    """

    def __init__(
        self,
        app: ASGIApp,
        *,
        enable_hsts: bool = True,
        hsts_max_age: int = 31536000,  # 1 year
        hsts_include_subdomains: bool = True,
        hsts_preload: bool = True,
        enable_csp: bool = True,
        csp_report_only: bool = False,
        enable_coop: bool = True,
        enable_corp: bool = True,
        enable_coep: bool = True,
    ):
        super().__init__(app)
        self.enable_hsts = enable_hsts and settings.FASTAPI_ENV == "production"
        self.hsts_max_age = hsts_max_age
        self.hsts_include_subdomains = hsts_include_subdomains
        self.hsts_preload = hsts_preload
        self.enable_csp = enable_csp
        self.csp_report_only = csp_report_only
        self.enable_coop = enable_coop
        self.enable_corp = enable_corp
        self.enable_coep = enable_coep

        # Generate CSP nonce for inline scripts (if needed)
        self._csp_nonce = secrets.token_urlsafe(16)

    @property
    def csp_nonce(self) -> str:
        """Get current CSP nonce for inline scripts."""
        return self._csp_nonce

    def _build_csp(self, nonce: str, is_api: bool = False) -> str:
        """Build Content Security Policy header value."""
        if is_api:
            # API endpoints: very restrictive CSP
            return (
                "default-src 'none'; "
                "frame-ancestors 'none'; "
                "base-uri 'none'; "
                "form-action 'none'"
            )

        # Frontend CSP - allows necessary resources
        csp_parts = [
            "default-src 'self'",
            f"script-src 'self' 'nonce-{nonce}' 'strict-dynamic' https://cdn.jsdelivr.net",
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
            "font-src 'self' https://fonts.gstatic.com data:",
            "img-src 'self' data: https: blob:",
            "connect-src 'self' wss: https://api.nexai.workspace https://*.nexai.workspace",
            "frame-src 'none'",
            "object-src 'none'",
            "base-uri 'self'",
            "form-action 'self'",
            "frame-ancestors 'none'",
            "upgrade-insecure-requests",
        ]

        # Add report-uri if configured
        if hasattr(settings, "CSP_REPORT_URI") and settings.CSP_REPORT_URI:
            csp_parts.append(f"report-uri {settings.CSP_REPORT_URI}")

        return "; ".join(csp_parts)

    def _build_permissions_policy(self) -> str:
        """Build Permissions-Policy header value."""
        return (
            "accelerometer=(), "
            "camera=(), "
            "geolocation=(), "
            "gyroscope=(), "
            "magnetometer=(), "
            "microphone=(), "
            "payment=(), "
            "usb=(), "
            "interest-cohort=()"
        )

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Generate new nonce per request for CSP
        nonce = secrets.token_urlsafe(16)
        request.state.csp_nonce = nonce

        # Determine if this is an API request
        is_api = request.url.path.startswith("/api/")

        response = await call_next(request)

        # Security headers
        headers = {}

        # HSTS - only in production and only on HTTPS
        if self.enable_hsts and request.url.scheme == "https":
            hsts_value = f"max-age={self.hsts_max_age}"
            if self.hsts_include_subdomains:
                hsts_value += "; includeSubDomains"
            if self.hsts_preload:
                hsts_value += "; preload"
            headers["Strict-Transport-Security"] = hsts_value

        # CSP
        if self.enable_csp:
            csp_header = "Content-Security-Policy-Report-Only" if self.csp_report_only else "Content-Security-Policy"
            headers[csp_header] = self._build_csp(nonce, is_api)

        # X-Frame-Options
        headers["X-Frame-Options"] = "DENY"

        # X-Content-Type-Options
        headers["X-Content-Type-Options"] = "nosniff"

        # Referrer-Policy
        headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

        # Permissions-Policy
        headers["Permissions-Policy"] = self._build_permissions_policy()

        # Cross-Origin policies (COOP, CORP, COEP)
        if self.enable_coop:
            headers["Cross-Origin-Opener-Policy"] = "same-origin"
        if self.enable_corp:
            headers["Cross-Origin-Resource-Policy"] = "same-origin"
        if self.enable_coep:
            headers["Cross-Origin-Embedder-Policy"] = "require-corp"

        # Additional security headers
        headers["X-Permitted-Cross-Domain-Policies"] = "none"
        headers["X-Download-Options"] = "noopen"
        headers["X-DNS-Prefetch-Control"] = "off"

        # Remove server header (information disclosure)
        if "server" in response.headers:
            del response.headers["server"]

        # Apply headers
        for key, value in headers.items():
            response.headers[key] = value

        return response


def get_csp_nonce(request: Request) -> str:
    """Get CSP nonce from request state (for template rendering)."""
    return getattr(request.state, "csp_nonce", secrets.token_urlsafe(16))