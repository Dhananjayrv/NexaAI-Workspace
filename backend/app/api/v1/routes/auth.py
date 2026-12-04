"""
Authentication routes for NexaAI Workspace.

Handles login, registration, password recovery, email verification,
2FA (TOTP), and token management.
"""
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import EmailStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    AsyncSessionDep,
    CurrentUser,
    get_current_active_superuser,
    get_current_user_async,
)
from app.core.config import settings
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    ValidationError,
    ErrorCode,
)
from app.core.rate_limiter import (
    get_login_rate_limiter,
    get_password_reset_rate_limiter,
    get_register_rate_limiter,
)
from app.core.security import (
    ALGORITHM,
    TOKEN_TYPE_ACCESS,
    TOKEN_TYPE_REFRESH,
    TOKEN_TYPE_VERIFICATION,
    TOKEN_TYPE_RESET,
    create_access_token,
    create_refresh_token,
    create_verification_token,
    create_password_reset_token,
    generate_backup_codes,
    generate_totp_qr_code,
    generate_totp_secret,
    verify_backup_code,
    verify_password,
    verify_totp,
)
from app.models import (
    Message,
    Token,
    User,
    UserCreate,
    UserPublic,
    UserRegister,
    UserUpdate,
)
from app.services.auth_service import AuthService

router = APIRouter()


# ============================================================
# LOGIN / TOKEN ENDPOINTS
# ============================================================

@router.post(
    "/login/access-token",
    response_model=Token,
    summary="Login with email/password",
    description="OAuth2 compatible token login. Returns access and refresh tokens.",
    responses={
        400: {"description": "Invalid credentials"},
        401: {"description": "Incorrect email or password"},
        429: {"description": "Rate limit exceeded"},
    },
)
async def login_access_token(
    request: Request,
    session: AsyncSessionDep,
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    _rate_limit: Annotated[dict, Depends(get_login_rate_limiter)],
) -> Token:
    """Login with email and password, return access and refresh tokens."""
    auth_service = AuthService(session)
    user = await auth_service.authenticate(form_data.username, form_data.password)

    if not user:
        raise UnauthorizedError(
            message="Incorrect email or password",
            error_code=ErrorCode.INVALID_CREDENTIALS,
        )
    elif not user.is_active:
        raise ForbiddenError(
            message="Inactive user account",
            error_code=ErrorCode.ACCOUNT_INACTIVE,
        )

    # Check 2FA
    if user.totp_enabled:
        # Return a special response indicating 2FA is required
        # The client should then call /login/2fa with the TOTP code
        return Token(
            access_token="",
            token_type="bearer",
            requires_2fa=True,
            user_id=str(user.id),
        )

    # Update last login
    user.last_login_at = datetime.now(UTC)
    user.last_login_ip = request.client.host if request.client else None
    session.add(user)

    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(user.id, expires_delta=access_token_expires)
    refresh_token = create_refresh_token(user.id)

    return Token(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
    )


@router.post(
    "/login/2fa",
    response_model=Token,
    summary="Complete 2FA login",
    description="Complete login with TOTP code after initial authentication.",
)
async def login_2fa(
    request: Request,
    session: AsyncSessionDep,
    user_id: str,
    totp_code: str,
    backup_code: str | None = None,
) -> Token:
    """Complete 2FA login with TOTP or backup code."""
    from uuid import UUID

    auth_service = AuthService(session)
    user = await auth_service.get_user_by_id(UUID(user_id))

    if not user:
        raise NotFoundError("User", user_id)

    if not user.totp_enabled:
        raise ValidationError("2FA not enabled for this user")

    # Verify TOTP or backup code
    verified = False
    if totp_code:
        verified = verify_totp(user.totp_secret, totp_code)
    elif backup_code:
        verified, remaining_codes = verify_backup_code(user.backup_codes or [], backup_code)
        if verified:
            user.backup_codes = remaining_codes
            session.add(user)

    if not verified:
        raise UnauthorizedError(
            message="Invalid 2FA code",
            error_code=ErrorCode.MFA_INVALID,
        )

    # Update last login
    user.last_login_at = datetime.now(UTC)
    user.last_login_ip = request.client.host if request.client else None
    session.add(user)

    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(user.id, expires_delta=access_token_expires)
    refresh_token = create_refresh_token(user.id)

    return Token(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
    )


@router.post(
    "/login/test-token",
    response_model=UserPublic,
    summary="Test access token",
    description="Validate current access token and return user info.",
)
async def test_token(current_user: CurrentUser) -> UserPublic:
    """Test access token validity."""
    return current_user


@router.post(
    "/refresh",
    response_model=Token,
    summary="Refresh access token",
    description="Get new access token using refresh token.",
)
async def refresh_token(
    session: AsyncSessionDep,
    refresh_token: str,
) -> Token:
    """Refresh access token using refresh token."""
    from app.core.security import verify_token, TOKEN_TYPE_REFRESH

    payload = verify_token(refresh_token, expected_type=TOKEN_TYPE_REFRESH)
    if not payload:
        raise UnauthorizedError(
            message="Invalid or expired refresh token",
            error_code=ErrorCode.TOKEN_INVALID,
        )

    user_id = payload.user_id
    if not user_id:
        raise UnauthorizedError(
            message="Invalid token payload",
            error_code=ErrorCode.TOKEN_INVALID,
        )

    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user or not user.is_active:
        raise ForbiddenError(
            message="User not found or inactive",
            error_code=ErrorCode.ACCOUNT_INACTIVE,
        )

    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    new_access_token = create_access_token(user.id, expires_delta=access_token_expires)
    new_refresh_token = create_refresh_token(user.id)

    return Token(
        access_token=new_access_token,
        refresh_token=new_refresh_token,
        token_type="bearer",
    )


# ============================================================
# REGISTRATION
# ============================================================

@router.post(
    "/register",
    response_model=UserPublic,
    status_code=status.HTTP_201_CREATED,
    summary="Register new user",
    description="Create a new user account. Sends verification email if configured.",
    responses={
        400: {"description": "Email already registered"},
        422: {"description": "Validation error"},
        429: {"description": "Rate limit exceeded"},
    },
)
async def register_user(
    request: Request,
    session: AsyncSessionDep,
    user_in: UserRegister,
    _rate_limit: Annotated[dict, Depends(get_register_rate_limiter)],
) -> UserPublic:
    """Register a new user."""
    auth_service = AuthService(session)

    # Check if user exists
    existing_user = await auth_service.get_user_by_email(user_in.email)
    if existing_user:
        raise ConflictError(
            message="Email already registered",
            error_code=ErrorCode.DUPLICATE_EMAIL,
        )

    # Create user
    user_create = UserCreate(
        email=user_in.email,
        password=user_in.password,
        full_name=user_in.full_name,
    )
    user = await auth_service.create_user(user_create)

    # Send verification email if enabled
    if settings.emails_enabled:
        await auth_service.send_verification_email(user)

    return user


# ============================================================
# EMAIL VERIFICATION
# ============================================================

@router.post(
    "/verify-email",
    response_model=Message,
    summary="Verify email address",
    description="Verify user's email address using token from email.",
)
async def verify_email(
    session: AsyncSessionDep,
    token: str,
) -> Message:
    """Verify email address with token."""
    auth_service = AuthService(session)
    await auth_service.verify_email(token)
    return Message(message="Email verified successfully")


@router.post(
    "/verify-email/resend",
    response_model=Message,
    summary="Resend verification email",
    description="Resend email verification link.",
)
async def resend_verification_email(
    session: AsyncSessionDep,
    current_user: CurrentUser,
) -> Message:
    """Resend email verification link."""
    auth_service = AuthService(session)
    await auth_service.send_verification_email(current_user)
    return Message(message="Verification email sent")


# ============================================================
# PASSWORD RECOVERY
# ============================================================

@router.post(
    "/password-recovery",
    response_model=Message,
    summary="Request password reset",
    description="Send password reset email. Always returns success to prevent email enumeration.",
    responses={
        429: {"description": "Rate limit exceeded"},
    },
)
async def recover_password(
    request: Request,
    session: AsyncSessionDep,
    email: EmailStr,
    _rate_limit: Annotated[dict, Depends(get_password_reset_rate_limiter)],
) -> Message:
    """Request password reset (always returns same response)."""
    auth_service = AuthService(session)
    await auth_service.request_password_reset(email)
    return Message(message="If that email is registered, we sent a password recovery link")


@router.post(
    "/reset-password",
    response_model=Message,
    summary="Reset password",
    description="Reset password using token from email.",
)
async def reset_password(
    session: AsyncSessionDep,
    token: str,
    new_password: str,
) -> Message:
    """Reset password with token."""
    auth_service = AuthService(session)
    await auth_service.reset_password(token, new_password)
    return Message(message="Password updated successfully")


# ============================================================
# PASSWORD CHANGE (authenticated)
# ============================================================

@router.patch(
    "/me/password",
    response_model=Message,
    summary="Change password",
    description="Change password for currently authenticated user.",
)
async def change_password(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    current_password: str,
    new_password: str,
) -> Message:
    """Change password for authenticated user."""
    auth_service = AuthService(session)
    await auth_service.change_password(current_user, current_password, new_password)
    return Message(message="Password updated successfully")


# ============================================================
# 2FA (TOTP) MANAGEMENT
# ============================================================

@router.get(
    "/2fa/setup",
    summary="Get 2FA setup info",
    description="Get TOTP secret and QR code for 2FA setup.",
)
async def get_2fa_setup(
    current_user: CurrentUser,
) -> dict:
    """Get 2FA setup information (secret and QR code)."""
    if current_user.totp_enabled:
        raise ConflictError("2FA already enabled")

    secret = generate_totp_secret()
    qr_code = generate_totp_qr_code(secret, current_user.email)

    return {
        "secret": secret,
        "qr_code": f"data:image/png;base64,{qr_code}",
        "backup_codes": generate_backup_codes(),
    }


@router.post(
    "/2fa/enable",
    response_model=Message,
    summary="Enable 2FA",
    description="Enable 2FA after verifying TOTP code.",
)
async def enable_2fa(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    totp_code: str,
    backup_codes: list[str],
) -> Message:
    """Enable 2FA for user."""
    auth_service = AuthService(session)
    await auth_service.enable_2fa(current_user, totp_code, backup_codes)
    return Message(message="2FA enabled successfully")


@router.post(
    "/2fa/disable",
    response_model=Message,
    summary="Disable 2FA",
    description="Disable 2FA with password confirmation.",
)
async def disable_2fa(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    password: str,
) -> Message:
    """Disable 2FA for user."""
    auth_service = AuthService(session)
    await auth_service.disable_2fa(current_user, password)
    return Message(message="2FA disabled successfully")


@router.post(
    "/2fa/regenerate-backup-codes",
    response_model=list[str],
    summary="Regenerate backup codes",
    description="Generate new backup codes (invalidates old ones).",
)
async def regenerate_backup_codes(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    password: str,
) -> list[str]:
    """Regenerate 2FA backup codes."""
    auth_service = AuthService(session)
    new_codes = await auth_service.regenerate_backup_codes(current_user, password)
    return new_codes


# ============================================================
# USER PROFILE (AUTHENTICATED)
# ============================================================

@router.get(
    "/me",
    response_model=UserPublic,
    summary="Get current user profile",
    description="Get profile of currently authenticated user.",
)
async def read_user_me(current_user: CurrentUser) -> UserPublic:
    """Get current user profile."""
    return current_user


@router.patch(
    "/me",
    response_model=UserPublic,
    summary="Update current user profile",
    description="Update profile of currently authenticated user.",
)
async def update_user_me(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    user_in: UserUpdate,
) -> UserPublic:
    """Update current user profile."""
    auth_service = AuthService(session)
    user = await auth_service.update_user(current_user, user_in)
    return user


@router.delete(
    "/me",
    response_model=Message,
    summary="Delete own account",
    description="Delete currently authenticated user's account.",
)
async def delete_user_me(
    session: AsyncSessionDep,
    current_user: CurrentUser,
) -> Message:
    """Delete own account."""
    auth_service = AuthService(session)
    await auth_service.delete_user(current_user)
    return Message(message="Account deleted successfully")


# Import at bottom to avoid circular imports
from datetime import UTC, datetime