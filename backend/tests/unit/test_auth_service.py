"""
Unit tests for AuthService.

Tests cover:
- User registration and validation
- Login and token generation
- Password hashing and verification
- 2FA setup and verification
- Password reset flow
- Token refresh and revocation
"""
import pytest
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from app.core.config import settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    verify_password,
    get_password_hash,
    decode_token,
)
from app.models.user import User, UserCreate
from app.schemas.auth import (
    Token,
    TokenPayload,
    RegisterRequest,
    LoginRequest,
    TwoFASetupResponse,
    TwoFAVerifyRequest,
    PasswordResetRequest,
    PasswordResetConfirm,
)
from app.services.auth_service import AuthService
from app.services.user_service import UserService
from tests.utils.utils import random_email, random_lower_string


class TestAuthServiceUnit:
    """Unit tests for AuthService with mocked dependencies."""

    @pytest.fixture
    def mock_user_service(self) -> MagicMock:
        """Create a mock UserService."""
        service = MagicMock(spec=UserService)
        service.get_by_email = AsyncMock()
        service.get_by_id = AsyncMock()
        service.create = AsyncMock()
        service.update = AsyncMock()
        service.is_active = AsyncMock(return_value=True)
        return service

    @pytest.fixture
    def auth_service(self, mock_user_service: MagicMock) -> AuthService:
        """Create AuthService with mocked dependencies."""
        return AuthService(user_service=mock_user_service)

    @pytest.fixture
    def sample_user(self) -> User:
        """Create a sample user for testing."""
        return User(
            id=uuid4(),
            email="test@example.com",
            hashed_password=get_password_hash("password123"),
            full_name="Test User",
            is_active=True,
            is_superuser=False,
            is_verified=False,
            two_factor_enabled=False,
            two_factor_secret=None,
        )

    # --- Registration Tests ---

    @pytest.mark.asyncio
    async def test_register_user_success(
        self, auth_service: AuthService, mock_user_service: MagicMock
    ):
        """Test successful user registration."""
        email = random_email()
        password = "SecurePass123!"
        full_name = "New User"
        
        mock_user_service.get_by_email.return_value = None
        created_user = User(
            id=uuid4(),
            email=email,
            hashed_password=get_password_hash(password),
            full_name=full_name,
            is_active=True,
            is_superuser=False,
        )
        mock_user_service.create.return_value = created_user
        
        request = RegisterRequest(email=email, password=password, full_name=full_name)
        user = await auth_service.register(request)
        
        assert user.email == email
        assert user.full_name == full_name
        assert user.is_active is True
        assert user.is_superuser is False
        mock_user_service.get_by_email.assert_called_once_with(email)
        mock_user_service.create.assert_called_once()

    @pytest.mark.asyncio
    async def test_register_user_email_exists(
        self, auth_service: AuthService, mock_user_service: MagicMock, sample_user: User
    ):
        """Test registration fails when email already exists."""
        mock_user_service.get_by_email.return_value = sample_user
        
        request = RegisterRequest(
            email=sample_user.email,
            password="password123",
            full_name="Another User"
        )
        
        with pytest.raises(ValueError, match="Email already registered"):
            await auth_service.register(request)

    @pytest.mark.asyncio
    async def test_register_user_weak_password(
        self, auth_service: AuthService, mock_user_service: MagicMock
    ):
        """Test registration fails with weak password."""
        mock_user_service.get_by_email.return_value = None
        
        request = RegisterRequest(
            email="new@example.com",
            password="weak",  # Too short
            full_name="New User"
        )
        
        with pytest.raises(ValueError, match="Password must be at least 8 characters"):
            await auth_service.register(request)

    @pytest.mark.asyncio
    async def test_register_user_no_uppercase(
        self, auth_service: AuthService, mock_user_service: MagicMock
    ):
        """Test registration fails without uppercase letter."""
        mock_user_service.get_by_email.return_value = None
        
        request = RegisterRequest(
            email="new@example.com",
            password="password123!",  # No uppercase
            full_name="New User"
        )
        
        with pytest.raises(ValueError, match="Password must contain at least one uppercase letter"):
            await auth_service.register(request)

    # --- Login Tests ---

    @pytest.mark.asyncio
    async def test_login_success(
        self, auth_service: AuthService, mock_user_service: MagicMock, sample_user: User
    ):
        """Test successful login."""
        mock_user_service.get_by_email.return_value = sample_user
        mock_user_service.is_active.return_value = True
        
        request = LoginRequest(email=sample_user.email, password="password123")
        tokens = await auth_service.login(request)
        
        assert isinstance(tokens, Token)
        assert tokens.access_token is not None
        assert tokens.refresh_token is not None
        assert tokens.token_type == "bearer"
        mock_user_service.get_by_email.assert_called_once_with(sample_user.email)

    @pytest.mark.asyncio
    async def test_login_invalid_password(
        self, auth_service: AuthService, mock_user_service: MagicMock, sample_user: User
    ):
        """Test login fails with invalid password."""
        mock_user_service.get_by_email.return_value = sample_user
        
        request = LoginRequest(email=sample_user.email, password="wrongpassword")
        
        with pytest.raises(ValueError, match="Invalid credentials"):
            await auth_service.login(request)

    @pytest.mark.asyncio
    async def test_login_user_not_found(
        self, auth_service: AuthService, mock_user_service: MagicMock
    ):
        """Test login fails when user doesn't exist."""
        mock_user_service.get_by_email.return_value = None
        
        request = LoginRequest(email="nonexistent@example.com", password="password123")
        
        with pytest.raises(ValueError, match="Invalid credentials"):
            await auth_service.login(request)

    @pytest.mark.asyncio
    async def test_login_inactive_user(
        self, auth_service: AuthService, mock_user_service: MagicMock, sample_user: User
    ):
        """Test login fails for inactive user."""
        sample_user.is_active = False
        mock_user_service.get_by_email.return_value = sample_user
        mock_user_service.is_active.return_value = False
        
        request = LoginRequest(email=sample_user.email, password="password123")
        
        with pytest.raises(ValueError, match="User account is inactive"):
            await auth_service.login(request)

    @pytest.mark.asyncio
    async def test_login_unverified_user(
        self, auth_service: AuthService, mock_user_service: MagicMock, sample_user: User
    ):
        """Test login fails for unverified user when verification required."""
        sample_user.is_verified = False
        mock_user_service.get_by_email.return_value = sample_user
        mock_user_service.is_active.return_value = True
        
        with patch.object(settings, "USERS_OPEN_REGISTRATION", False):
            request = LoginRequest(email=sample_user.email, password="password123")
            
            with pytest.raises(ValueError, match="Email not verified"):
                await auth_service.login(request)

    # --- Token Tests ---

    def test_create_access_token(self):
        """Test access token creation."""
        user_id = uuid4()
        token = create_access_token(subject=str(user_id), expires_delta=timedelta(minutes=30))
        
        assert token is not None
        payload = decode_token(token)
        assert payload.sub == str(user_id)
        assert payload.type == "access"

    def test_create_refresh_token(self):
        """Test refresh token creation."""
        user_id = uuid4()
        token = create_refresh_token(subject=str(user_id))
        
        assert token is not None
        payload = decode_token(token)
        assert payload.sub == str(user_id)
        assert payload.type == "refresh"

    def test_decode_token_valid(self, sample_user: User):
        """Test decoding valid token."""
        token = create_access_token(subject=str(sample_user.id))
        payload = decode_token(token)
        
        assert payload.sub == str(sample_user.id)
        assert payload.type == "access"

    def test_decode_token_expired(self):
        """Test decoding expired token raises error."""
        from app.core.security import create_access_token
        from datetime import timedelta
        
        # Create an already expired token
        token = create_access_token(
            subject=str(uuid4()), 
            expires_delta=timedelta(seconds=-1)
        )
        
        with pytest.raises(ValueError, match="Token has expired"):
            decode_token(token)

    def test_decode_token_invalid_signature(self):
        """Test decoding token with invalid signature."""
        # Tampered token
        token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4gRG9lIiwiaWF0IjoxNTE2MjM5MDIyfQ.invalid_signature"
        
        with pytest.raises(ValueError, match="Invalid token"):
            decode_token(token)

    # --- Password Reset Tests ---

    @pytest.mark.asyncio
    async def test_request_password_reset_success(
        self, auth_service: AuthService, mock_user_service: MagicMock, sample_user: User
    ):
        """Test successful password reset request."""
        mock_user_service.get_by_email.return_value = sample_user
        
        request = PasswordResetRequest(email=sample_user.email)
        result = await auth_service.request_password_reset(request)
        
        assert result == {"message": "Password reset email sent"}
        mock_user_service.get_by_email.assert_called_once_with(sample_user.email)

    @pytest.mark.asyncio
    async def test_request_password_reset_user_not_found(
        self, auth_service: AuthService, mock_user_service: MagicMock
    ):
        """Test password reset request for non-existent user (should not reveal)."""
        mock_user_service.get_by_email.return_value = None
        
        request = PasswordResetRequest(email="nonexistent@example.com")
        result = await auth_service.request_password_reset(request)
        
        # Should return same message for security (don't reveal user existence)
        assert result == {"message": "Password reset email sent"}

    @pytest.mark.asyncio
    async def test_reset_password_success(
        self, auth_service: AuthService, mock_user_service: MagicMock, sample_user: User
    ):
        """Test successful password reset."""
        mock_user_service.get_by_id.return_value = sample_user
        
        # Create a valid reset token
        reset_token = create_access_token(
            subject=str(sample_user.id),
            expires_delta=timedelta(hours=1),
        )
        # Manually set type to password_reset
        from app.core.security import SECRET_KEY, ALGORITHM
        import jwt
        payload = jwt.decode(reset_token, SECRET_KEY, algorithms=[ALGORITHM])
        payload["type"] = "password_reset"
        reset_token = jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)
        
        request = PasswordResetConfirm(
            token=reset_token,
            new_password="NewSecurePass123!"
        )
        result = await auth_service.reset_password(request)
        
        assert result == {"message": "Password has been reset"}
        mock_user_service.update.assert_called_once()
        # Verify password was hashed
        updated_user = mock_user_service.update.call_args[0][1]
        assert verify_password("NewSecurePass123!", updated_user.hashed_password)

    @pytest.mark.asyncio
    async def test_reset_password_invalid_token(
        self, auth_service: AuthService, mock_user_service: MagicMock
    ):
        """Test password reset with invalid token."""
        request = PasswordResetConfirm(
            token="invalid.token.here",
            new_password="NewSecurePass123!"
        )
        
        with pytest.raises(ValueError, match="Invalid or expired reset token"):
            await auth_service.reset_password(request)

    @pytest.mark.asyncio
    async def test_reset_password_expired_token(
        self, auth_service: AuthService, mock_user_service: MagicMock, sample_user: User
    ):
        """Test password reset with expired token."""
        # Create expired reset token
        reset_token = create_access_token(
            subject=str(sample_user.id),
            expires_delta=timedelta(seconds=-1),
        )
        from app.core.security import SECRET_KEY, ALGORITHM
        import jwt
        payload = jwt.decode(reset_token, SECRET_KEY, algorithms=[ALGORITHM])
        payload["type"] = "password_reset"
        reset_token = jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)
        
        request = PasswordResetConfirm(
            token=reset_token,
            new_password="NewSecurePass123!"
        )
        
        with pytest.raises(ValueError, match="Invalid or expired reset token"):
            await auth_service.reset_password(request)

    # --- 2FA Tests ---

    @pytest.mark.asyncio
    async def test_setup_2fa_success(
        self, auth_service: AuthService, mock_user_service: MagicMock, sample_user: User
    ):
        """Test successful 2FA setup."""
        mock_user_service.get_by_id.return_value = sample_user
        
        with patch("pyotp.random_base32") as mock_secret:
            mock_secret.return_value = "JBSWY3DPEHPK3PXP"
            
            result = await auth_service.setup_2fa(str(sample_user.id))
            
            assert isinstance(result, TwoFASetupResponse)
            assert result.secret == "JBSWY3DPEHPK3PXP"
            assert "otpauth://" in result.qr_code_url
            assert sample_user.email in result.qr_code_url

    @pytest.mark.asyncio
    async def test_verify_2fa_success(
        self, auth_service: AuthService, mock_user_service: MagicMock, sample_user: User
    ):
        """Test successful 2FA verification."""
        sample_user.two_factor_secret = "JBSWY3DPEHPK3PXP"
        sample_user.two_factor_enabled = False
        mock_user_service.get_by_id.return_value = sample_user
        
        with patch("pyotp.TOTP") as mock_totp:
            mock_totp_instance = MagicMock()
            mock_totp_instance.verify.return_value = True
            mock_totp.return_value = mock_totp_instance
            
            request = TwoFAVerifyRequest(code="123456")
            result = await auth_service.verify_2fa(str(sample_user.id), request)
            
            assert result == {"message": "2FA enabled successfully"}
            assert sample_user.two_factor_enabled is True
            mock_user_service.update.assert_called_once()

    @pytest.mark.asyncio
    async def test_verify_2fa_invalid_code(
        self, auth_service: AuthService, mock_user_service: MagicMock, sample_user: User
    ):
        """Test 2FA verification with invalid code."""
        sample_user.two_factor_secret = "JBSWY3DPEHPK3PXP"
        mock_user_service.get_by_id.return_value = sample_user
        
        with patch("pyotp.TOTP") as mock_totp:
            mock_totp_instance = MagicMock()
            mock_totp_instance.verify.return_value = False
            mock_totp.return_value = mock_totp_instance
            
            request = TwoFAVerifyRequest(code="000000")
            
            with pytest.raises(ValueError, match="Invalid 2FA code"):
                await auth_service.verify_2fa(str(sample_user.id), request)

    @pytest.mark.asyncio
    async def test_disable_2fa_success(
        self, auth_service: AuthService, mock_user_service: MagicMock, sample_user: User
    ):
        """Test successful 2FA disable."""
        sample_user.two_factor_enabled = True
        sample_user.two_factor_secret = "JBSWY3DPEHPK3PXP"
        mock_user_service.get_by_id.return_value = sample_user
        
        with patch("pyotp.TOTP") as mock_totp:
            mock_totp_instance = MagicMock()
            mock_totp_instance.verify.return_value = True
            mock_totp.return_value = mock_totp_instance
            
            request = TwoFAVerifyRequest(code="123456")
            result = await auth_service.disable_2fa(str(sample_user.id), request)
            
            assert result == {"message": "2FA disabled successfully"}
            assert sample_user.two_factor_enabled is False
            assert sample_user.two_factor_secret is None
            mock_user_service.update.assert_called_once()

    # --- Token Refresh Tests ---

    @pytest.mark.asyncio
    async def test_refresh_token_success(
        self, auth_service: AuthService, mock_user_service: MagicMock, sample_user: User
    ):
        """Test successful token refresh."""
        mock_user_service.get_by_id.return_value = sample_user
        mock_user_service.is_active.return_value = True
        
        refresh_token = create_refresh_token(subject=str(sample_user.id))
        tokens = await auth_service.refresh_token(refresh_token)
        
        assert isinstance(tokens, Token)
        assert tokens.access_token is not None
        assert tokens.refresh_token is not None

    @pytest.mark.asyncio
    async def test_refresh_token_invalid(
        self, auth_service: AuthService, mock_user_service: MagicMock
    ):
        """Test token refresh with invalid refresh token."""
        with pytest.raises(ValueError, match="Invalid refresh token"):
            await auth_service.refresh_token("invalid.token")

    @pytest.mark.asyncio
    async def test_refresh_token_user_not_found(
        self, auth_service: AuthService, mock_user_service: MagicMock
    ):
        """Test token refresh for non-existent user."""
        refresh_token = create_refresh_token(subject=str(uuid4()))
        mock_user_service.get_by_id.return_value = None
        
        with pytest.raises(ValueError, match="Invalid refresh token"):
            await auth_service.refresh_token(refresh_token)

    @pytest.mark.asyncio
    async def test_refresh_token_user_inactive(
        self, auth_service: AuthService, mock_user_service: MagicMock, sample_user: User
    ):
        """Test token refresh for inactive user."""
        sample_user.is_active = False
        mock_user_service.get_by_id.return_value = sample_user
        mock_user_service.is_active.return_value = False
        
        refresh_token = create_refresh_token(subject=str(sample_user.id))
        
        with pytest.raises(ValueError, match="User account is inactive"):
            await auth_service.refresh_token(refresh_token)

    # --- Password Change Tests ---

    @pytest.mark.asyncio
    async def test_change_password_success(
        self, auth_service: AuthService, mock_user_service: MagicMock, sample_user: User
    ):
        """Test successful password change."""
        mock_user_service.get_by_id.return_value = sample_user
        
        result = await auth_service.change_password(
            str(sample_user.id),
            current_password="password123",
            new_password="NewSecurePass123!"
        )
        
        assert result == {"message": "Password changed successfully"}
        mock_user_service.update.assert_called_once()
        updated_user = mock_user_service.update.call_args[0][1]
        assert verify_password("NewSecurePass123!", updated_user.hashed_password)

    @pytest.mark.asyncio
    async def test_change_password_wrong_current(
        self, auth_service: AuthService, mock_user_service: MagicMock, sample_user: User
    ):
        """Test password change with wrong current password."""
        mock_user_service.get_by_id.return_value = sample_user
        
        with pytest.raises(ValueError, match="Current password is incorrect"):
            await auth_service.change_password(
                str(sample_user.id),
                current_password="wrongpassword",
                new_password="NewSecurePass123!"
            )

    # --- Email Verification Tests ---

    @pytest.mark.asyncio
    async def test_verify_email_success(
        self, auth_service: AuthService, mock_user_service: MagicMock, sample_user: User
    ):
        """Test successful email verification."""
        sample_user.is_verified = False
        mock_user_service.get_by_id.return_value = sample_user
        
        verification_token = create_access_token(
            subject=str(sample_user.id),
            expires_delta=timedelta(hours=24),
        )
        from app.core.security import SECRET_KEY, ALGORITHM
        import jwt
        payload = jwt.decode(verification_token, SECRET_KEY, algorithms=[ALGORITHM])
        payload["type"] = "email_verification"
        verification_token = jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)
        
        result = await auth_service.verify_email(verification_token)
        
        assert result == {"message": "Email verified successfully"}
        assert sample_user.is_verified is True
        mock_user_service.update.assert_called_once()

    @pytest.mark.asyncio
    async def test_verify_email_invalid_token(
        self, auth_service: AuthService, mock_user_service: MagicMock
    ):
        """Test email verification with invalid token."""
        with pytest.raises(ValueError, match="Invalid or expired verification token"):
            await auth_service.verify_email("invalid.token")


# Property-based tests with Hypothesis
from hypothesis import given, strategies as st, assume
import string

class TestAuthServicePropertyBased:
    """Property-based tests for AuthService."""

    @given(
        email=st.emails(),
        password=st.text(min_size=8, max_size=128).filter(
            lambda x: any(c.isupper() for c in x) 
            and any(c.islower() for c in x)
            and any(c.isdigit() for c in x)
            and any(c in "!@#$%^&*" for c in x)
        ),
        full_name=st.text(min_size=1, max_size=100)
    )
    @pytest.mark.asyncio
    async def test_register_valid_inputs(
        self, email: str, password: str, full_name: str,
        auth_service: AuthService, mock_user_service: MagicMock
    ):
        """Test registration with various valid inputs."""
        assume("@" in email)
        assume(len(full_name.strip()) > 0)
        
        mock_user_service.get_by_email.return_value = None
        created_user = User(
            id=uuid4(),
            email=email,
            hashed_password=get_password_hash(password),
            full_name=full_name,
            is_active=True,
            is_superuser=False,
        )
        mock_user_service.create.return_value = created_user
        
        request = RegisterRequest(email=email, password=password, full_name=full_name)
        user = await auth_service.register(request)
        
        assert user.email == email
        assert user.full_name == full_name

    @given(
        email=st.emails(),
        weak_password=st.text(max_size=7)  # Too short
    )
    @pytest.mark.asyncio
    async def test_register_rejects_short_password(
        self, email: str, weak_password: str,
        auth_service: AuthService, mock_user_service: MagicMock
    ):
        """Test registration rejects passwords shorter than 8 chars."""
        mock_user_service.get_by_email.return_value = None
        
        request = RegisterRequest(email=email, password=weak_password, full_name="Test")
        
        with pytest.raises(ValueError):
            await auth_service.register(request)

    @given(
        email=st.emails(),
        password=st.text(min_size=8, max_size=128).filter(
            lambda x: not any(c.isupper() for c in x)  # No uppercase
        )
    )
    @pytest.mark.asyncio
    async def test_register_rejects_no_uppercase(
        self, email: str, password: str,
        auth_service: AuthService, mock_user_service: MagicMock
    ):
        """Test registration rejects passwords without uppercase."""
        mock_user_service.get_by_email.return_value = None
        
        request = RegisterRequest(email=email, password=password, full_name="Test")
        
        with pytest.raises(ValueError):
            await auth_service.register(request)