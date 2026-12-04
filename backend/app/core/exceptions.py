"""
Custom exceptions and error handlers for NexaAI Workspace.

Provides structured error handling with proper HTTP status codes,
error codes, and detailed messages for API consumers.
"""
from typing import Any
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

import structlog

logger = structlog.get_logger(__name__)


# ============================================================
# ERROR CODES
# ============================================================
class ErrorCode(str):
    """Standardized error codes for API responses."""

    # General
    INTERNAL_ERROR = "INTERNAL_ERROR"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    NOT_FOUND = "NOT_FOUND"
    UNAUTHORIZED = "UNAUTHORIZED"
    FORBIDDEN = "FORBIDDEN"
    CONFLICT = "CONFLICT"
    RATE_LIMITED = "RATE_LIMITED"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"

    # Authentication
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    TOKEN_EXPIRED = "TOKEN_EXPIRED"
    TOKEN_INVALID = "TOKEN_INVALID"
    TOKEN_REVOKED = "TOKEN_REVOKED"
    MFA_REQUIRED = "MFA_REQUIRED"
    MFA_INVALID = "MFA_INVALID"
    ACCOUNT_LOCKED = "ACCOUNT_LOCKED"
    ACCOUNT_INACTIVE = "ACCOUNT_INACTIVE"
    EMAIL_NOT_VERIFIED = "EMAIL_NOT_VERIFIED"

    # Authorization
    INSUFFICIENT_PERMISSIONS = "INSUFFICIENT_PERMISSIONS"
    WORKSPACE_ACCESS_DENIED = "WORKSPACE_ACCESS_DENIED"
    PROJECT_ACCESS_DENIED = "PROJECT_ACCESS_DENIED"
    RESOURCE_ACCESS_DENIED = "RESOURCE_ACCESS_DENIED"

    # Resources
    WORKSPACE_NOT_FOUND = "WORKSPACE_NOT_FOUND"
    PROJECT_NOT_FOUND = "PROJECT_NOT_FOUND"
    CONVERSATION_NOT_FOUND = "CONVERSATION_NOT_FOUND"
    MESSAGE_NOT_FOUND = "MESSAGE_NOT_FOUND"
    FILE_NOT_FOUND = "FILE_NOT_FOUND"
    DOCUMENT_NOT_FOUND = "DOCUMENT_NOT_FOUND"
    AI_PROVIDER_NOT_FOUND = "AI_PROVIDER_NOT_FOUND"
    MODEL_NOT_FOUND = "MODEL_NOT_FOUND"
    API_KEY_NOT_FOUND = "API_KEY_NOT_FOUND"
    SUBSCRIPTION_NOT_FOUND = "SUBSCRIPTION_NOT_FOUND"
    PLAN_NOT_FOUND = "PLAN_NOT_FOUND"
    INVITATION_NOT_FOUND = "INVITATION_NOT_FOUND"

    # Validation
    DUPLICATE_EMAIL = "DUPLICATE_EMAIL"
    DUPLICATE_SLUG = "DUPLICATE_SLUG"
    DUPLICATE_NAME = "DUPLICATE_NAME"
    INVALID_SLUG = "INVALID_SLUG"
    INVALID_FILE_TYPE = "INVALID_FILE_TYPE"
    FILE_TOO_LARGE = "FILE_TOO_LARGE"
    INVALID_API_KEY = "INVALID_API_KEY"
    EXPIRED_API_KEY = "EXPIRED_API_KEY"
    INVALID_WEBHOOK_SIGNATURE = "INVALID_WEBHOOK_SIGNATURE"

    # AI Provider
    AI_PROVIDER_ERROR = "AI_PROVIDER_ERROR"
    AI_PROVIDER_UNAVAILABLE = "AI_PROVIDER_UNAVAILABLE"
    AI_PROVIDER_RATE_LIMITED = "AI_PROVIDER_RATE_LIMITED"
    AI_PROVIDER_INVALID_KEY = "AI_PROVIDER_INVALID_KEY"
    AI_PROVIDER_QUOTA_EXCEEDED = "AI_PROVIDER_QUOTA_EXCEEDED"
    AI_MODEL_NOT_SUPPORTED = "AI_MODEL_NOT_SUPPORTED"
    AI_CONTEXT_TOO_LONG = "AI_CONTEXT_TOO_LONG"
    AI_CONTENT_FILTERED = "AI_CONTENT_FILTERED"
    AI_GENERATION_FAILED = "AI_GENERATION_FAILED"

    # RAG
    DOCUMENT_PROCESSING_FAILED = "DOCUMENT_PROCESSING_FAILED"
    EMBEDDING_GENERATION_FAILED = "EMBEDDING_GENERATION_FAILED"
    VECTOR_SEARCH_FAILED = "VECTOR_SEARCH_FAILED"
    NO_RELEVANT_DOCUMENTS = "NO_RELEVANT_DOCUMENTS"

    # Billing
    SUBSCRIPTION_REQUIRED = "SUBSCRIPTION_REQUIRED"
    PAYMENT_FAILED = "PAYMENT_FAILED"
    STRIPE_ERROR = "STRIPE_ERROR"
    TRIAL_EXPIRED = "TRIAL_EXPIRED"
    USAGE_LIMIT_EXCEEDED = "USAGE_LIMIT_EXCEEDED"
    PLAN_LIMIT_EXCEEDED = "PLAN_LIMIT_EXCEEDED"

    # File Storage
    STORAGE_ERROR = "STORAGE_ERROR"
    STORAGE_QUOTA_EXCEEDED = "STORAGE_QUOTA_EXCEEDED"
    UPLOAD_FAILED = "UPLOAD_FAILED"
    DOWNLOAD_FAILED = "DOWNLOAD_FAILED"


# ============================================================
# BASE EXCEPTION CLASS
# ============================================================
class NexaAIException(Exception):
    """Base exception for NexaAI Workspace with error code and details."""

    def __init__(
        self,
        message: str,
        error_code: ErrorCode = ErrorCode.INTERNAL_ERROR,
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        details: dict[str, Any] | None = None,
    ):
        self.message = message
        self.error_code = error_code
        self.status_code = status_code
        self.details = details or {}
        super().__init__(message)


# ============================================================
# SPECIFIC EXCEPTIONS
# ============================================================
class ValidationError(NexaAIException):
    """Request validation error."""

    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(
            message=message,
            error_code=ErrorCode.VALIDATION_ERROR,
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            details=details,
        )


class NotFoundError(NexaAIException):
    """Resource not found error."""

    def __init__(
        self,
        resource: str,
        resource_id: str | UUID | None = None,
        error_code: ErrorCode = ErrorCode.NOT_FOUND,
    ):
        details = {"resource": resource}
        if resource_id:
            details["resource_id"] = str(resource_id)
        message = f"{resource} not found"
        if resource_id:
            message += f": {resource_id}"
        super().__init__(
            message=message,
            error_code=error_code,
            status_code=status.HTTP_404_NOT_FOUND,
            details=details,
        )


class ConflictError(NexaAIException):
    """Resource conflict error (duplicate, etc.)."""

    def __init__(self, message: str, error_code: ErrorCode = ErrorCode.CONFLICT, details: dict[str, Any] | None = None):
        super().__init__(
            message=message,
            error_code=error_code,
            status_code=status.HTTP_409_CONFLICT,
            details=details,
        )


class UnauthorizedError(NexaAIException):
    """Authentication required error."""

    def __init__(
        self,
        message: str = "Authentication required",
        error_code: ErrorCode = ErrorCode.UNAUTHORIZED,
        details: dict[str, Any] | None = None,
    ):
        super().__init__(
            message=message,
            error_code=error_code,
            status_code=status.HTTP_401_UNAUTHORIZED,
            details=details,
        )


class ForbiddenError(NexaAIException):
    """Permission denied error."""

    def __init__(
        self,
        message: str = "Insufficient permissions",
        error_code: ErrorCode = ErrorCode.FORBIDDEN,
        details: dict[str, Any] | None = None,
    ):
        super().__init__(
            message=message,
            error_code=error_code,
            status_code=status.HTTP_403_FORBIDDEN,
            details=details,
        )


class RateLimitError(NexaAIException):
    """Rate limit exceeded error."""

    def __init__(
        self,
        message: str = "Rate limit exceeded",
        retry_after: int | None = None,
        details: dict[str, Any] | None = None,
    ):
        if retry_after:
            details = details or {}
            details["retry_after"] = retry_after
        super().__init__(
            message=message,
            error_code=ErrorCode.RATE_LIMITED,
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            details=details,
        )


class AIProviderError(NexaAIException):
    """AI provider error."""

    def __init__(
        self,
        message: str,
        provider: str | None = None,
        error_code: ErrorCode = ErrorCode.AI_PROVIDER_ERROR,
        details: dict[str, Any] | None = None,
    ):
        if provider:
            details = details or {}
            details["provider"] = provider
        super().__init__(
            message=message,
            error_code=error_code,
            status_code=status.HTTP_502_BAD_GATEWAY,
            details=details,
        )


class AIProviderRateLimitedError(AIProviderError):
    """AI provider rate limit exceeded."""

    def __init__(
        self,
        message: str = "AI provider rate limit exceeded",
        provider: str | None = None,
        retry_after: int | None = None,
    ):
        details = {}
        if provider:
            details["provider"] = provider
        if retry_after:
            details["retry_after"] = retry_after
        super().__init__(
            message=message,
            provider=provider,
            error_code=ErrorCode.AI_PROVIDER_RATE_LIMITED,
            details=details,
        )
        self.status_code = status.HTTP_429_TOO_MANY_REQUESTS


class AIContentFilteredError(AIProviderError):
    """AI content filtered by safety systems."""

    def __init__(
        self,
        message: str = "Content was filtered by safety systems",
        provider: str | None = None,
    ):
        super().__init__(
            message=message,
            provider=provider,
            error_code=ErrorCode.AI_CONTENT_FILTERED,
            details={"filtered": True},
        )
        self.status_code = status.HTTP_400_BAD_REQUEST


class BillingError(NexaAIException):
    """Billing/subscription error."""

    def __init__(
        self,
        message: str,
        error_code: ErrorCode = ErrorCode.STRIPE_ERROR,
        status_code: int = status.HTTP_402_PAYMENT_REQUIRED,
        details: dict[str, Any] | None = None,
    ):
        super().__init__(
            message=message,
            error_code=error_code,
            status_code=status_code,
            details=details,
        )


class StorageError(NexaAIException):
    """File storage error."""

    def __init__(
        self,
        message: str,
        error_code: ErrorCode = ErrorCode.STORAGE_ERROR,
        details: dict[str, Any] | None = None,
    ):
        super().__init__(
            message=message,
            error_code=error_code,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            details=details,
        )


class ServiceUnavailableError(NexaAIException):
    """Service temporarily unavailable."""

    def __init__(
        self,
        message: str = "Service temporarily unavailable",
        service: str | None = None,
        retry_after: int | None = None,
    ):
        details = {}
        if service:
            details["service"] = service
        if retry_after:
            details["retry_after"] = retry_after
        super().__init__(
            message=message,
            error_code=ErrorCode.SERVICE_UNAVAILABLE,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            details=details,
        )


# ============================================================
# ERROR RESPONSE MODEL
# ============================================================
class ErrorResponse(dict):
    """Standardized error response format."""

    def __init__(
        self,
        error_code: ErrorCode,
        message: str,
        details: dict[str, Any] | None = None,
        request_id: str | None = None,
    ):
        super().__init__(
            error={
                "code": error_code,
                "message": message,
                "details": details or {},
                "request_id": request_id,
            }
        )


# ============================================================
# EXCEPTION HANDLERS
# ============================================================
def create_error_response(
    request: Request,
    error_code: ErrorCode,
    message: str,
    status_code: int,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    """Create standardized JSON error response."""
    request_id = getattr(request.state, "request_id", None)
    return JSONResponse(
        status_code=status_code,
        content=ErrorResponse(
            error_code=error_code,
            message=message,
            details=details,
            request_id=request_id,
        ),
    )


async def nexai_exception_handler(request: Request, exc: NexaAIException) -> JSONResponse:
    """Handle custom NexaAI exceptions."""
    logger.warning(
        "nexai_exception",
        error_code=exc.error_code,
        message=exc.message,
        details=exc.details,
        path=request.url.path,
        method=request.method,
    )
    return create_error_response(
        request=request,
        error_code=exc.error_code,
        message=exc.message,
        status_code=exc.status_code,
        details=exc.details,
    )


async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    """Handle FastAPI HTTP exceptions."""
    logger.warning(
        "http_exception",
        status_code=exc.status_code,
        detail=exc.detail,
        path=request.url.path,
        method=request.method,
    )

    # Map common HTTP status codes to error codes
    error_code_map = {
        400: ErrorCode.VALIDATION_ERROR,
        401: ErrorCode.UNAUTHORIZED,
        403: ErrorCode.FORBIDDEN,
        404: ErrorCode.NOT_FOUND,
        409: ErrorCode.CONFLICT,
        422: ErrorCode.VALIDATION_ERROR,
        429: ErrorCode.RATE_LIMITED,
        500: ErrorCode.INTERNAL_ERROR,
        502: ErrorCode.AI_PROVIDER_ERROR,
        503: ErrorCode.SERVICE_UNAVAILABLE,
    }
    error_code = error_code_map.get(exc.status_code, ErrorCode.INTERNAL_ERROR)

    return create_error_response(
        request=request,
        error_code=error_code,
        message=str(exc.detail),
        status_code=exc.status_code,
    )


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Handle Pydantic validation errors."""
    logger.warning(
        "validation_error",
        errors=exc.errors(),
        path=request.url.path,
        method=request.method,
    )

    details = {"validation_errors": exc.errors()}
    return create_error_response(
        request=request,
        error_code=ErrorCode.VALIDATION_ERROR,
        message="Request validation failed",
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        details=details,
    )


async def pydantic_validation_exception_handler(request: Request, exc: ValidationError) -> JSONResponse:
    """Handle Pydantic model validation errors."""
    logger.warning(
        "pydantic_validation_error",
        errors=exc.errors(),
        path=request.url.path,
        method=request.method,
    )

    details = {"validation_errors": exc.errors()}
    return create_error_response(
        request=request,
        error_code=ErrorCode.VALIDATION_ERROR,
        message="Data validation failed",
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        details=details,
    )


async def sqlalchemy_integrity_error_handler(request: Request, exc: IntegrityError) -> JSONResponse:
    """Handle SQLAlchemy integrity errors (unique constraints, etc.)."""
    logger.error(
        "integrity_error",
        error=str(exc.orig),
        path=request.url.path,
        method=request.method,
    )

    # Parse constraint violation
    error_msg = str(exc.orig).lower()
    if "unique" in error_msg or "duplicate" in error_msg:
        if "email" in error_msg:
            error_code = ErrorCode.DUPLICATE_EMAIL
            message = "Email already registered"
        elif "slug" in error_msg:
            error_code = ErrorCode.DUPLICATE_SLUG
            message = "Slug already in use"
        elif "name" in error_msg:
            error_code = ErrorCode.DUPLICATE_NAME
            message = "Name already in use"
        else:
            error_code = ErrorCode.CONFLICT
            message = "Resource already exists"
    elif "foreign key" in error_msg:
        error_code = ErrorCode.VALIDATION_ERROR
        message = "Referenced resource does not exist"
    else:
        error_code = ErrorCode.CONFLICT
        message = "Database constraint violation"

    return create_error_response(
        request=request,
        error_code=error_code,
        message=message,
        status_code=status.HTTP_409_CONFLICT,
    )


async def sqlalchemy_operational_error_handler(request: Request, exc: OperationalError) -> JSONResponse:
    """Handle SQLAlchemy operational errors (connection, timeout, etc.)."""
    logger.error(
        "operational_error",
        error=str(exc.orig),
        path=request.url.path,
        method=request.method,
    )

    return create_error_response(
        request=request,
        error_code=ErrorCode.SERVICE_UNAVAILABLE,
        message="Database temporarily unavailable",
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        details={"retry_after": 5},
    )


async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Handle all unhandled exceptions."""
    logger.exception(
        "unhandled_exception",
        error=str(exc),
        error_type=type(exc).__name__,
        path=request.url.path,
        method=request.method,
    )

    # In production, don't expose internal error details
    from app.core.config import settings
    if settings.FASTAPI_ENV == "production":
        message = "An internal error occurred"
        details = None
    else:
        message = f"{type(exc).__name__}: {exc}"
        details = {"type": type(exc).__name__}

    return create_error_response(
        request=request,
        error_code=ErrorCode.INTERNAL_ERROR,
        message=message,
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        details=details,
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register all exception handlers with the FastAPI app."""
    app.add_exception_handler(NexaAIException, nexai_exception_handler)
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(ValidationError, pydantic_validation_exception_handler)
    app.add_exception_handler(IntegrityError, sqlalchemy_integrity_error_handler)
    app.add_exception_handler(OperationalError, sqlalchemy_operational_error_handler)
    app.add_exception_handler(Exception, generic_exception_handler)