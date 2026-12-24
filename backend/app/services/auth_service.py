"""
Authentication service for NexaAI Workspace.

Handles user authentication, registration, password management,
email verification, and 2FA (TOTP).
"""
from datetime import UTC, datetime
from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    ValidationError,
    ErrorCode,
)
from app.core.security import (
    create_verification_token,
    create_password_reset_token,
    get_password_hash,
    verify_password,
    generate_backup_codes,
    verify_totp,
    verify_backup_code,
)
from app.models import User, UserCreate, UserUpdate
from app.utils import send_email, generate_new_account_email, generate_reset_password_email


class AuthService:
    """Authentication and user management service."""

    def __init__(self, session: AsyncSession):
        self.session = session

    # ============================================================
    # USER LOOKUP
    # ============================================================

    async def get_user_by_id(self, user_id: UUID) -> User | None:
        """Get user by ID."""
        result = await self.session.execute(
            select(User).where(User.id == user_id)
        )
        return result.scalar_one_or_none()

    async def get_user_by_email(self, email: str) -> User | None:
        """Get user by email."""
        result = await self.session.execute(
            select(User).where(User.email == email)
        )
        return result.scalar_one_or_none()

    async def get_user_by_verification_token(self, token: str) -> User | None:
        """Get user by email verification token."""
        result = await self.session.execute(
            select(User).where(User.email_verification_token == token)
        )
        return result.scalar_one_or_none()

    async def get_user_by_reset_token(self, token: str) -> User | None:
        """Get user by password reset token."""
        result = await self.session.execute(
            select(User).where(User.password_reset_token == token)
        )
        return result.scalar_one_or_none()

    # ============================================================
    # AUTHENTICATION
    # ============================================================

    async def authenticate(self, email: str, password: str) -> User | None:
        """Authenticate user with email and password."""
        user = await self.get_user_by_email(email)
        if not user:
            # Prevent timing attacks
            verify_password(password, "$argon2id$v=19$m=65536,t=3,p=4$dummy")
            return None

        verified, updated_hash = verify_password(password, user.hashed_password)
        if not verified:
            return None

        # Update hash if needed (e.g., Argon2 parameters changed)
        if updated_hash:
            user.hashed_password = updated_hash
            self.session.add(user)
            await self.session.commit()

        return user

    # ============================================================
    # USER CREATION
    # ============================================================

    async def create_user(self, user_create: UserCreate) -> User:
        """Create a new user."""
        # Check if email exists
        existing = await self.get_user_by_email(user_create.email)
        if existing:
            raise ConflictError(
                message="Email already registered",
                error_code=ErrorCode.DUPLICATE_EMAIL,
            )

        # Hash password
        hashed_password = get_password_hash(user_create.password)

        # Create user
        user = User(
            email=user_create.email,
            hashed_password=hashed_password,
            full_name=user_create.full_name,
            is_active=True,
            is_superuser=False,
            email_verified=False,
        )

        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)

        return user

    async def update_user(self, user: User, user_in: UserUpdate) -> User:
        """Update user."""
        update_data = user_in.model_dump(exclude_unset=True)

        if "password" in update_data:
            update_data["hashed_password"] = get_password_hash(update_data.pop("password"))

        if "email" in update_data:
            new_email = update_data["email"]
            existing = await self.get_user_by_email(new_email)
            if existing and existing.id != user.id:
                raise ConflictError(
                    message="Email already in use",
                    error_code=ErrorCode.DUPLICATE_EMAIL,
                )
            # Require re-verification
            update_data["email_verified"] = False
            update_data["email_verification_token"] = None
            update_data["email_verification_expires"] = None

        for field, value in update_data.items():
            setattr(user, field, value)

        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)

        return user

    async def update_preferences(
        self,
        user: User,
        locale: str | None = None,
        timezone: str | None = None,
        avatar_url: str | None = None,
    ) -> User:
        """Update user preferences."""
        if locale is not None:
            user.locale = locale
        if timezone is not None:
            user.timezone = timezone
        if avatar_url is not None:
            user.avatar_url = avatar_url

        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)

        return user

    async def set_user_active(self, user_id: UUID, is_active: bool) -> User | None:
        """Set user active status."""
        user = await self.get_user_by_id(user_id)
        if not user:
            return None
        user.is_active = is_active
        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)
        return user

    async def delete_user(self, user: User) -> None:
        """Delete user."""
        await self.session.delete(user)
        await self.session.commit()

    async def delete_user_by_id(self, user_id: UUID) -> None:
        """Delete user by ID."""
        user = await self.get_user_by_id(user_id)
        if user:
            await self.delete_user(user)

    # ============================================================
    # EMAIL VERIFICATION
    # ============================================================

    async def send_verification_email(self, user: User) -> None:
        """Send email verification link."""
        if not settings.emails_enabled:
            return

        token = create_verification_token(user.id, user.email)
        user.email_verification_token = token
        user.email_verification_expires = datetime.now(UTC) + timedelta(
            hours=settings.EMAIL_VERIFICATION_TOKEN_EXPIRE_HOURS
        )
        self.session.add(user)
        await self.session.commit()

        # Send email (would use email template)
        # For now, just log
        import structlog
        logger = structlog.get_logger(__name__)
        logger.info("verification_email_sent", user_id=str(user.id), email=user.email)

    async def verify_email(self, token: str) -> User:
        """Verify email with token."""
        from app.core.security import verify_token, TOKEN_TYPE_VERIFICATION

        payload = verify_token(token, expected_type=TOKEN_TYPE_VERIFICATION)
        if not payload:
            raise ValidationError("Invalid or expired verification token")

        user = await self.get_user_by_verification_token(token)
        if not user:
            raise ValidationError("Invalid verification token")

        if user.email_verification_expires and user.email_verification_expires < datetime.now(UTC):
            raise ValidationError("Verification token expired")

        user.email_verified = True
        user.email_verification_token = None
        user.email_verification_expires = None
        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)

        return user

    # ============================================================
    # PASSWORD RESET
    # ============================================================

    async def request_password_reset(self, email: str) -> None:
        """Request password reset (always succeeds to prevent enumeration)."""
        user = await self.get_user_by_email(email)
        if not user:
            return  # Don't reveal if email exists

        if not settings.emails_enabled:
            return

        token = create_password_reset_token(email)
        user.password_reset_token = token
        user.password_reset_expires = datetime.now(UTC) + timedelta(
            hours=settings.EMAIL_RESET_TOKEN_EXPIRE_HOURS
        )
        self.session.add(user)
        await self.session.commit()

        # Send email
        import structlog
        logger = structlog.get_logger(__name__)
        logger.info("password_reset_email_sent", user_id=str(user.id), email=email)

    async def reset_password(self, token: str, new_password: str) -> User:
        """Reset password with token."""
        from app.core.security import verify_token, TOKEN_TYPE_RESET

        payload = verify_token(token, expected_type=TOKEN_TYPE_RESET)
        if not payload:
            raise ValidationError("Invalid or expired reset token")

        email = payload.email
        if not email:
            raise ValidationError("Invalid reset token")

        user = await self.get_user_by_email(email)
        if not user:
            raise ValidationError("Invalid reset token")

        if user.password_reset_expires and user.password_reset_expires < datetime.now(UTC):
            raise ValidationError("Reset token expired")

        user.hashed_password = get_password_hash(new_password)
        user.password_reset_token = None
        user.password_reset_expires = None
        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)

        return user

    async def change_password(self, user: User, current_password: str, new_password: str) -> User:
        """Change password for authenticated user."""
        verified, _ = verify_password(current_password, user.hashed_password)
        if not verified:
            raise UnauthorizedError(
                message="Current password is incorrect",
                error_code=ErrorCode.INVALID_CREDENTIALS,
            )

        if current_password == new_password:
            raise ValidationError("New password cannot be the same as current password")

        user.hashed_password = get_password_hash(new_password)
        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)

        return user

    # ============================================================
    # 2FA (TOTP)
    # ============================================================

    async def enable_2fa(self, user: User, totp_code: str, backup_codes: list[str]) -> User:
        """Enable 2FA for user."""
        if user.totp_enabled:
            raise ConflictError("2FA already enabled")

        # Verify TOTP code
        if not user.totp_secret:
            raise ValidationError("2FA setup not initiated")

        if not verify_totp(user.totp_secret, totp_code):
            raise UnauthorizedError(
                message="Invalid 2FA code",
                error_code=ErrorCode.MFA_INVALID,
            )

        user.totp_enabled = True
        user.backup_codes = backup_codes
        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)

        return user

    async def disable_2fa(self, user: User, password: str) -> User:
        """Disable 2FA for user."""
        if not user.totp_enabled:
            raise ValidationError("2FA not enabled")

        verified, _ = verify_password(password, user.hashed_password)
        if not verified:
            raise UnauthorizedError(
                message="Password is incorrect",
                error_code=ErrorCode.INVALID_CREDENTIALS,
            )

        user.totp_enabled = False
        user.totp_secret = None
        user.backup_codes = None
        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)

        return user

    async def regenerate_backup_codes(self, user: User, password: str) -> list[str]:
        """Regenerate 2FA backup codes."""
        if not user.totp_enabled:
            raise ValidationError("2FA not enabled")

        verified, _ = verify_password(password, user.hashed_password)
        if not verified:
            raise UnauthorizedError(
                message="Password is incorrect",
                error_code=ErrorCode.INVALID_CREDENTIALS,
            )

        new_codes = generate_backup_codes()
        user.backup_codes = new_codes
        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)

        return new_codes


# Import at bottom to avoid circular imports
from datetime import timedelta