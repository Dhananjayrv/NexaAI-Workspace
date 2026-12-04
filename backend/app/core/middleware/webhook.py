"""
Webhook Signature Verification Middleware for NexaAI Workspace.

Provides secure webhook signature verification for:
- Stripe webhooks
- GitHub webhooks
- Generic HMAC-based webhooks
- Custom provider webhooks

Features:
- Constant-time signature verification
- Replay attack prevention (timestamp validation)
- Multiple signature algorithms support
- Configurable tolerance for clock skew
- Audit logging
"""
import hashlib
import hmac
import json
import logging
import time
from typing import Callable, Optional

from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from app.core.config import settings
from app.core.security import (
    constant_time_compare,
    log_security_event,
    SecurityEventType,
)

logger = logging.getLogger(__name__)


class WebhookProvider:
    """Configuration for a webhook provider."""

    def __init__(
        self,
        name: str,
        secret: str,
        header_name: str,
        algorithm: str = "hmac-sha256",
        timestamp_header: str | None = None,
        timestamp_tolerance: int = 300,  # 5 minutes
        signature_format: str = "{signature}",  # Format: prefix + signature
    ):
        self.name = name
        self.secret = secret.encode() if isinstance(secret, str) else secret
        self.header_name = header_name
        self.algorithm = algorithm
        self.timestamp_header = timestamp_header
        self.timestamp_tolerance = timestamp_tolerance
        self.signature_format = signature_format

    def verify(self, payload: bytes, signature_header: str, timestamp_header: str | None = None) -> bool:
        """Verify webhook signature."""
        try:
            # Extract signature from header
            expected_sig = self._extract_signature(signature_header)
            if not expected_sig:
                return False

            # Check timestamp if configured
            if self.timestamp_header and timestamp_header:
                if not self._verify_timestamp(timestamp_header):
                    return False

            # Compute expected signature
            computed_sig = self._compute_signature(payload)

            # Constant-time comparison
            return constant_time_compare(computed_sig, expected_sig)

        except Exception as e:
            logger.error(f"Webhook verification error for {self.name}: {e}")
            return False

    def _extract_signature(self, header_value: str) -> str | None:
        """Extract signature from header value."""
        # Handle different formats: "sig=...", "sha256=...", or just the signature
        if "=" in header_value:
            parts = header_value.split("=", 1)
            if len(parts) == 2:
                return parts[1].strip()
        return header_value.strip()

    def _verify_timestamp(self, timestamp_str: str) -> bool:
        """Verify timestamp is within tolerance."""
        try:
            timestamp = int(timestamp_str)
            now = int(time.time())
            return abs(now - timestamp) <= self.timestamp_tolerance
        except (ValueError, TypeError):
            return False

    def _compute_signature(self, payload: bytes) -> str:
        """Compute HMAC signature for payload."""
        if self.algorithm == "hmac-sha256":
            return hmac.new(self.secret, payload, hashlib.sha256).hexdigest()
        elif self.algorithm == "hmac-sha1":
            return hmac.new(self.secret, payload, hashlib.sha1).hexdigest()
        elif self.algorithm == "hmac-sha512":
            return hmac.new(self.secret, payload, hashlib.sha512).hexdigest()
        else:
            raise ValueError(f"Unsupported algorithm: {self.algorithm}")


# Pre-configured providers
STRIPE_PROVIDER = WebhookProvider(
    name="stripe",
    secret=getattr(settings, "STRIPE_WEBHOOK_SECRET", ""),
    header_name="stripe-signature",
    algorithm="hmac-sha256",
    timestamp_header=None,  # Stripe includes timestamp in signature
    signature_format="v1={signature}",
)

GITHUB_PROVIDER = WebhookProvider(
    name="github",
    secret=getattr(settings, "GITHUB_WEBHOOK_SECRET", ""),
    header_name="x-hub-signature-256",
    algorithm="hmac-sha256",
    signature_format="sha256={signature}",
)

GENERIC_HMAC_PROVIDER = WebhookProvider(
    name="generic",
    secret=getattr(settings, "WEBHOOK_HMAC_SECRET", ""),
    header_name="x-webhook-signature",
    algorithm="hmac-sha256",
    timestamp_header="x-webhook-timestamp",
    timestamp_tolerance=300,
)


class WebhookSignatureMiddleware(BaseHTTPMiddleware):
    """
    Middleware for webhook signature verification.

    Automatically verifies signatures for configured webhook endpoints.
    Failed verifications are logged and rejected with 401.
    """

    def __init__(
        self,
        app: ASGIApp,
        *,
        providers: dict[str, WebhookProvider] | None = None,
        webhook_paths: dict[str, str] | None = None,  # path -> provider_name
        require_signature: bool = True,
        log_failures: bool = True,
    ):
        super().__init__(app)
        self.providers = providers or {
            "stripe": STRIPE_PROVIDER,
            "github": GITHUB_PROVIDER,
            "generic": GENERIC_HMAC_PROVIDER,
        }
        self.webhook_paths = webhook_paths or {
            "/api/v1/billing/webhook/stripe": "stripe",
            "/api/v1/webhooks/github": "github",
            "/api/v1/webhooks/generic": "generic",
        }
        self.require_signature = require_signature
        self.log_failures = log_failures

    def _get_provider_for_path(self, path: str) -> WebhookProvider | None:
        """Get webhook provider for a path."""
        for webhook_path, provider_name in self.webhook_paths.items():
            if path.startswith(webhook_path):
                return self.providers.get(provider_name)
        return None

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        path = request.url.path
        provider = self._get_provider_for_path(path)

        # Skip if not a webhook endpoint
        if not provider:
            return await call_next(request)

        # Only verify POST/PUT requests
        if request.method not in ("POST", "PUT"):
            if self.require_signature:
                return JSONResponse(
                    status_code=status.HTTP_405_METHOD_NOT_ALLOWED,
                    content={"error": {"code": "METHOD_NOT_ALLOWED", "message": "Webhooks only accept POST/PUT"}},
                )
            return await call_next(request)

        # Read body
        body = await request.body()

        # Get signature header
        signature_header = request.headers.get(provider.header_name)
        if not signature_header:
            if self.log_failures:
                log_security_event(
                    SecurityEventType.SUSPICIOUS_ACTIVITY,
                    ip_address=request.client.host if request.client else None,
                    user_agent=request.headers.get("user-agent"),
                    details={
                        "reason": "missing_webhook_signature",
                        "provider": provider.name,
                        "path": path,
                        "expected_header": provider.header_name,
                    },
                    severity="warning",
                )
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"error": {"code": "MISSING_SIGNATURE", "message": "Missing webhook signature"}},
            )

        # Get timestamp header if needed
        timestamp_header = None
        if provider.timestamp_header:
            timestamp_header = request.headers.get(provider.timestamp_header)

        # Verify signature
        if not provider.verify(body, signature_header, timestamp_header):
            if self.log_failures:
                log_security_event(
                    SecurityEventType.SUSPICIOUS_ACTIVITY,
                    ip_address=request.client.host if request.client else None,
                    user_agent=request.headers.get("user-agent"),
                    details={
                        "reason": "invalid_webhook_signature",
                        "provider": provider.name,
                        "path": path,
                        "signature_header": provider.header_name,
                    },
                    severity="warning",
                )
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"error": {"code": "INVALID_SIGNATURE", "message": "Invalid webhook signature"}},
            )

        # Signature valid - restore body for downstream handlers
        # Store body in request state so it can be read again
        request._body = body

        # Parse JSON for convenience
        try:
            request.state.webhook_payload = json.loads(body)
        except json.JSONDecodeError:
            request.state.webhook_payload = None

        # Log successful verification
        log_security_event(
            SecurityEventType.SUSPICIOUS_ACTIVITY,  # Using this for webhook events too
            ip_address=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
            details={
                "event": "webhook_verified",
                "provider": provider.name,
                "path": path,
            },
            severity="info",
        )

        # Continue with verified request
        response = await call_next(request)
        return response


# Utility functions for manual verification
def verify_stripe_signature(payload: bytes, signature_header: str, secret: str | None = None) -> bool:
    """Verify Stripe webhook signature."""
    secret = secret or getattr(settings, "STRIPE_WEBHOOK_SECRET", "")
    provider = WebhookProvider(
        name="stripe",
        secret=secret,
        header_name="stripe-signature",
        algorithm="hmac-sha256",
    )
    return provider.verify(payload, signature_header)


def verify_github_signature(payload: bytes, signature_header: str, secret: str | None = None) -> bool:
    """Verify GitHub webhook signature."""
    secret = secret or getattr(settings, "GITHUB_WEBHOOK_SECRET", "")
    provider = WebhookProvider(
        name="github",
        secret=secret,
        header_name="x-hub-signature-256",
        algorithm="hmac-sha256",
    )
    return provider.verify(payload, signature_header)


def verify_generic_hmac(
    payload: bytes,
    signature_header: str,
    timestamp_header: str | None,
    secret: str | None = None,
    tolerance: int = 300,
) -> bool:
    """Verify generic HMAC webhook signature."""
    secret = secret or getattr(settings, "WEBHOOK_HMAC_SECRET", "")
    provider = WebhookProvider(
        name="generic",
        secret=secret,
        header_name="x-webhook-signature",
        algorithm="hmac-sha256",
        timestamp_header="x-webhook-timestamp",
        timestamp_tolerance=tolerance,
    )
    return provider.verify(payload, signature_header, timestamp_header)


# Dependency for FastAPI routes
async def get_webhook_payload(request: Request) -> dict | None:
    """Get parsed webhook payload from request state."""
    return getattr(request.state, "webhook_payload", None)