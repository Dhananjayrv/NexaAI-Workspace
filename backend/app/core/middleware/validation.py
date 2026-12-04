"""
Request Validation Middleware for NexaAI Workspace.

Provides comprehensive request validation:
- Request size limits per endpoint tier
- Content-Type validation
- Input sanitization
- Malformed request detection
- SQL/NoSQL injection pattern detection
- XSS pattern detection
"""
import json
import re
from typing import Callable, Optional

from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from app.core.config import settings
from app.core.security import (
    get_request_size_limit,
    InputValidator,
    log_security_event,
    SecurityEventType,
)


class RequestValidationMiddleware(BaseHTTPMiddleware):
    """
    Middleware for request validation and sanitization.

    Features:
    - Configurable request size limits per endpoint
    - Content-Type enforcement
    - Input sanitization for JSON bodies
    - Injection attack detection
    - Suspicious pattern logging
    """

    # Maximum request sizes per endpoint pattern (bytes)
    SIZE_LIMITS = {
        "/api/v1/auth/login": 10 * 1024,           # 10KB for login
        "/api/v1/auth/register": 50 * 1024,        # 50KB for registration
        "/api/v1/chat": 1 * 1024 * 1024,           # 1MB for chat
        "/api/v1/files/upload": 100 * 1024 * 1024, # 100MB for uploads
        "/api/v1/files": 100 * 1024 * 1024,        # 100MB for files
        "default": 10 * 1024 * 1024,               # 10MB default
    }

    # Allowed content types per endpoint pattern
    ALLOWED_CONTENT_TYPES = {
        "/api/v1/auth/": ["application/x-www-form-urlencoded", "application/json"],
        "/api/v1/chat": ["application/json"],
        "/api/v1/files/upload": ["multipart/form-data"],
        "/api/v1/files": ["multipart/form-data", "application/json"],
        "/api/v1/ai": ["application/json"],
        "default": ["application/json"],
    }

    # Patterns that indicate potential attacks
    ATTACK_PATTERNS = {
        "sql_injection": [
            r"(\bunion\b.*\bselect\b)|(\bselect\b.*\bunion\b)",
            r"\bdrop\s+table\b",
            r"\binsert\s+into\b",
            r"\bdelete\s+from\b",
            r"\bupdate\s+\w+\s+set\b",
            r";\s*--",
            r"';\s*--",
            r"'\s*or\s*'1'\s*=\s*'1",
            r"'\s*;\s*--",
            r"1=1",
            r"'\s*or\s*1\s*=\s*1",
        ],
        "xss": [
            r"<script\b[^>]*>.*?</script>",
            r"javascript:",
            r"on\w+\s*=",
            r"data:text/html",
            r"vbscript:",
            r"expression\s*\(",
            r"@import",
            r"eval\s*\(",
            r"Function\s*\(",
            r"setTimeout\s*\(",
            r"setInterval\s*\(",
            r"document\.(cookie|write|location)",
            r"window\.(location|open)",
        ],
        "path_traversal": [
            r"\.\./",
            r"\.\.\\",
            r"%2e%2e%2f",
            r"%2e%2e/",
            r"..%2f",
            r"..%5c",
        ],
        "command_injection": [
            r";\s*(ls|cat|rm|wget|curl|nc|netcat|bash|sh|python|perl)\b",
            r"\|\s*(ls|cat|rm|wget|curl|nc|netcat|bash|sh|python|perl)\b",
            r"`.*`",
            r"\$\(.*\)",
        ],
        "ldap_injection": [
            r"\(\|\(.*\)\)",
            r"&\(",
            r"!\(",
            r"=\*",
        ],
        "nosql_injection": [
            r'\$\w+:',  # MongoDB operators
            r'\{"\$\w+":',
        ],
    }

    def __init__(
        self,
        app: ASGIApp,
        *,
        max_request_size: int = 10 * 1024 * 1024,
        enable_sanitization: bool = True,
        enable_attack_detection: bool = True,
        log_attacks: bool = True,
    ):
        super().__init__(app)
        self.max_request_size = max_request_size
        self.enable_sanitization = enable_sanitization
        self.enable_attack_detection = enable_attack_detection
        self.log_attacks = log_attacks

        # Compile regex patterns
        self._compiled_patterns = {}
        for category, patterns in self.ATTACK_PATTERNS.items():
            self._compiled_patterns[category] = [
                re.compile(p, re.IGNORECASE | re.DOTALL) for p in patterns
            ]

    def _get_size_limit(self, path: str) -> int:
        """Get size limit for a path."""
        for pattern, limit in self.SIZE_LIMITS.items():
            if path.startswith(pattern):
                return limit
        return self.SIZE_LIMITS["default"]

    def _get_allowed_content_types(self, path: str) -> list[str]:
        """Get allowed content types for a path."""
        for pattern, types in self.ALLOWED_CONTENT_TYPES.items():
            if path.startswith(pattern):
                return types
        return self.ALLOWED_CONTENT_TYPES["default"]

    def _check_content_length(self, request: Request, limit: int) -> Optional[JSONResponse]:
        """Check request content length."""
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                length = int(content_length)
                if length > limit:
                    return JSONResponse(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        content={
                            "error": {
                                "code": "PAYLOAD_TOO_LARGE",
                                "message": f"Request body too large. Maximum size: {limit} bytes",
                                "details": {"max_size": limit, "received": length},
                            }
                        },
                    )
            except ValueError:
                pass
        return None

    def _check_content_type(self, request: Request, allowed_types: list[str]) -> Optional[JSONResponse]:
        """Check request content type."""
        content_type = request.headers.get("content-type", "").split(";")[0].strip()
        if content_type and content_type not in allowed_types:
            # Allow empty content-type for GET/HEAD/OPTIONS
            if request.method in ("GET", "HEAD", "OPTIONS"):
                return None
            return JSONResponse(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                content={
                    "error": {
                        "code": "UNSUPPORTED_MEDIA_TYPE",
                        "message": f"Unsupported content type: {content_type}",
                        "details": {"allowed_types": allowed_types, "received": content_type},
                    }
                },
            )
        return None

    async def _scan_for_attacks(self, request: Request, body: bytes) -> list[dict]:
        """Scan request body for attack patterns."""
        attacks = []
        if not body:
            return attacks

        try:
            # Try to decode as text
            text = body.decode("utf-8", errors="ignore")

            for category, patterns in self._compiled_patterns.items():
                for pattern in patterns:
                    matches = pattern.findall(text)
                    if matches:
                        attacks.append({
                            "category": category,
                            "pattern": pattern.pattern,
                            "matches": matches[:5],  # Limit matches
                            "location": "body",
                        })
        except Exception:
            pass

        # Also check query parameters
        query_string = str(request.url.query)
        if query_string:
            for category, patterns in self._compiled_patterns.items():
                for pattern in patterns:
                    matches = pattern.findall(query_string)
                    if matches:
                        attacks.append({
                            "category": category,
                            "pattern": pattern.pattern,
                            "matches": matches[:5],
                            "location": "query",
                        })

        return attacks

    def _sanitize_json(self, data: dict) -> dict:
        """Recursively sanitize JSON data."""
        if isinstance(data, dict):
            return {k: self._sanitize_json(v) for k, v in data.items()}
        elif isinstance(data, list):
            return [self._sanitize_json(item) for item in data]
        elif isinstance(data, str):
            return InputValidator.sanitize_html(data)
        return data

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        path = request.url.path
        client_ip = request.client.host if request.client else "unknown"

        # 1. Check request size limit
        size_limit = self._get_size_limit(path)
        size_error = self._check_content_length(request, size_limit)
        if size_error:
            if self.log_attacks:
                log_security_event(
                    SecurityEventType.SUSPICIOUS_ACTIVITY,
                    ip_address=client_ip,
                    user_agent=request.headers.get("user-agent"),
                    details={"reason": "payload_too_large", "path": path, "limit": size_limit},
                    severity="warning",
                )
            return size_error

        # 2. Check content type
        allowed_types = self._get_allowed_content_types(path)
        type_error = self._check_content_type(request, allowed_types)
        if type_error:
            return type_error

        # 3. Read and validate body for non-GET requests
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            body = await request.body()

            # 4. Attack detection
            if self.enable_attack_detection:
                attacks = await self._scan_for_attacks(request, body)
                if attacks:
                    if self.log_attacks:
                        log_security_event(
                            SecurityEventType.SUSPICIOUS_ACTIVITY,
                            ip_address=client_ip,
                            user_agent=request.headers.get("user-agent"),
                            details={"attacks": attacks, "path": path, "method": request.method},
                            severity="warning",
                        )
                    # In production, you might want to block these requests
                    # For now, we log and continue (fail open for usability)

            # 5. Sanitize JSON body
            if self.enable_sanitization and body:
                content_type = request.headers.get("content-type", "")
                if "application/json" in content_type:
                    try:
                        json_data = json.loads(body)
                        sanitized = self._sanitize_json(json_data)
                        # Replace request body with sanitized version
                        request._body = json.dumps(sanitized, ensure_ascii=False).encode()
                    except json.JSONDecodeError:
                        # Invalid JSON - let FastAPI handle it
                        pass

        # Continue with request processing
        response = await call_next(request)
        return response