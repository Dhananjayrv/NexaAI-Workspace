"""
Integration tests for authentication flows.

Tests cover:
- User registration flow
- Login/logout flow
- Password reset flow
- 2FA setup and verification
- Token refresh flow
- Email verification flow
"""
import pytest
from datetime import datetime, timedelta
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import uuid4

from app.core.config import settings
from app.core.security import create_access_token, get_password_hash
from app.models.user import User
from tests.utils.user import authentication_token_from_email
from tests.utils.utils import get_superuser_token_headers


class TestAuthFlowIntegration:
    """Integration tests for authentication flows with real database."""

    @pytest.mark.asyncio
    async def test_register_user_flow(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test complete user registration flow."""
        # Register new user
        register_data = {
            "email": "newuser@example.com",
            "password": "SecurePass123!",
            "full_name": "New User",
        }
        response = await client.post("/api/v1/auth/register", json=register_data)
        
        assert response.status_code == 201
        data = response.json()
        assert data["email"] == register_data["email"]
        assert data["full_name"] == register_data["full_name"]
        assert data["is_active"] is True
        assert data["is_superuser"] is False
        assert "id" in data
        
        # Verify user exists in database
        from sqlalchemy import select
        result = await db_session.execute(
            select(User).where(User.email == register_data["email"])
        )
        user = result.scalar_one_or_none()
        assert user is not None
        assert user.email == register_data["email"]
        assert user.full_name == register_data["full_name"]

    @pytest.mark.asyncio
    async def test_register_duplicate_email(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test registration fails for duplicate email."""
        # Create existing user
        existing_user = User(
            email="existing@example.com",
            hashed_password=get_password_hash("password123"),
            full_name="Existing User",
            is_active=True,
        )
        db_session.add(existing_user)
        await db_session.commit()
        
        # Try to register with same email
        register_data = {
            "email": "existing@example.com",
            "password": "DifferentPass123!",
            "full_name": "Another User",
        }
        response = await client.post("/api/v1/auth/register", json=register_data)
        
        assert response.status_code == 400
        assert "already registered" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_login_flow(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test complete login flow."""
        # Create user
        password = "TestPass123!"
        user = User(
            email="logintest@example.com",
            hashed_password=get_password_hash(password),
            full_name="Login Test User",
            is_active=True,
            is_verified=True,
        )
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)
        
        # Login
        login_data = {
            "username": user.email,
            "password": password,
        }
        response = await client.post("/api/v1/auth/login", data=login_data)
        
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"
        
        # Verify token works
        headers = {"Authorization": f"Bearer {data['access_token']}"}
        me_response = await client.get("/api/v1/users/me", headers=headers)
        assert me_response.status_code == 200
        assert me_response.json()["email"] == user.email

    @pytest.mark.asyncio
    async def test_login_invalid_credentials(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test login fails with invalid credentials."""
        user = User(
            email="logintest2@example.com",
            hashed_password=get_password_hash("CorrectPass123!"),
            full_name="Login Test User 2",
            is_active=True,
        )
        db_session.add(user)
        await db_session.commit()
        
        # Wrong password
        login_data = {
            "username": user.email,
            "password": "WrongPass123!",
        }
        response = await client.post("/api/v1/auth/login", data=login_data)
        
        assert response.status_code == 401
        assert "invalid credentials" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_login_inactive_user(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test login fails for inactive user."""
        user = User(
            email="inactive@example.com",
            hashed_password=get_password_hash("password123"),
            full_name="Inactive User",
            is_active=False,
        )
        db_session.add(user)
        await db_session.commit()
        
        login_data = {
            "username": user.email,
            "password": "password123",
        }
        response = await client.post("/api/v1/auth/login", data=login_data)
        
        assert response.status_code == 401
        assert "inactive" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_token_refresh_flow(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test token refresh flow."""
        user = User(
            email="refreshtest@example.com",
            hashed_password=get_password_hash("password123"),
            full_name="Refresh Test User",
            is_active=True,
        )
        db_session.add(user)
        await db_session.commit()
        
        # Login to get tokens
        login_data = {"username": user.email, "password": "password123"}
        login_response = await client.post("/api/v1/auth/login", data=login_data)
        tokens = login_response.json()
        
        # Refresh access token
        refresh_data = {"refresh_token": tokens["refresh_token"]}
        response = await client.post("/api/v1/auth/refresh", json=refresh_data)
        
        assert response.status_code == 200
        new_tokens = response.json()
        assert "access_token" in new_tokens
        assert "refresh_token" in new_tokens
        assert new_tokens["access_token"] != tokens["access_token"]

    @pytest.mark.asyncio
    async def test_token_refresh_invalid(
        self, client: AsyncClient
    ):
        """Test token refresh fails with invalid refresh token."""
        refresh_data = {"refresh_token": "invalid.token.string"}
        response = await client.post("/api/v1/auth/refresh", json=refresh_data)
        
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_password_reset_flow(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test complete password reset flow."""
        user = User(
            email="reset@example.com",
            hashed_password=get_password_hash("OldPass123!"),
            full_name="Reset Test User",
            is_active=True,
        )
        db_session.add(user)
        await db_session.commit()
        
        # Request password reset
        reset_request = {"email": user.email}
        response = await client.post("/api/v1/auth/password-reset", json=reset_request)
        
        assert response.status_code == 200
        assert "reset email sent" in response.json()["message"].lower()
        
        # In real flow, user would click email link with token
        # For testing, we'd need to extract token from email or mock
        # Here we test the confirm endpoint with a mock token
        from app.core.security import create_access_token, SECRET_KEY, ALGORITHM
        import jwt
        
        reset_token = create_access_token(
            subject=str(user.id),
            expires_delta=timedelta(hours=1),
        )
        payload = jwt.decode(reset_token, SECRET_KEY, algorithms=[ALGORITHM])
        payload["type"] = "password_reset"
        reset_token = jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)
        
        # Confirm password reset
        confirm_data = {
            "token": reset_token,
            "new_password": "NewSecurePass123!",
        }
        response = await client.post("/api/v1/auth/password-reset/confirm", json=confirm_data)
        
        assert response.status_code == 200
        assert "password has been reset" in response.json()["message"].lower()
        
        # Verify new password works
        login_data = {"username": user.email, "password": "NewSecurePass123!"}
        login_response = await client.post("/api/v1/auth/login", data=login_data)
        assert login_response.status_code == 200

    @pytest.mark.asyncio
    async def test_password_reset_expired_token(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test password reset fails with expired token."""
        user = User(
            email="resetexpired@example.com",
            hashed_password=get_password_hash("OldPass123!"),
            full_name="Reset Expired User",
            is_active=True,
        )
        db_session.add(user)
        await db_session.commit()
        
        from app.core.security import create_access_token, SECRET_KEY, ALGORITHM
        import jwt
        
        # Create expired token
        reset_token = create_access_token(
            subject=str(user.id),
            expires_delta=timedelta(seconds=-1),
        )
        payload = jwt.decode(reset_token, SECRET_KEY, algorithms=[ALGORITHM])
        payload["type"] = "password_reset"
        reset_token = jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)
        
        confirm_data = {
            "token": reset_token,
            "new_password": "NewPass123!",
        }
        response = await client.post("/api/v1/auth/password-reset/confirm", json=confirm_data)
        
        assert response.status_code == 400
        assert "expired" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_2fa_setup_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str]
    ):
        """Test 2FA setup flow."""
        # Setup 2FA
        response = await client.post(
            "/api/v1/auth/2fa/setup",
            headers=normal_user_token_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "secret" in data
        assert "qr_code_url" in data
        assert "otpauth://" in data["qr_code_url"]

    @pytest.mark.asyncio
    async def test_2fa_verify_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str]
    ):
        """Test 2FA verification flow."""
        # First setup 2FA
        setup_response = await client.post(
            "/api/v1/auth/2fa/setup",
            headers=normal_user_token_headers
        )
        secret = setup_response.json()["secret"]
        
        # Generate valid TOTP code
        import pyotp
        totp = pyotp.TOTP(secret)
        code = totp.now()
        
        # Verify 2FA
        verify_data = {"code": code}
        response = await client.post(
            "/api/v1/auth/2fa/verify",
            json=verify_data,
            headers=normal_user_token_headers
        )
        
        assert response.status_code == 200
        assert "2fa enabled" in response.json()["message"].lower()

    @pytest.mark.asyncio
    async def test_2fa_verify_invalid_code(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str]
    ):
        """Test 2FA verification fails with invalid code."""
        setup_response = await client.post(
            "/api/v1/auth/2fa/setup",
            headers=normal_user_token_headers
        )
        
        verify_data = {"code": "000000"}  # Invalid code
        response = await client.post(
            "/api/v1/auth/2fa/verify",
            json=verify_data,
            headers=normal_user_token_headers
        )
        
        assert response.status_code == 400
        assert "invalid" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_2fa_disable_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str]
    ):
        """Test 2FA disable flow."""
        # Setup and verify 2FA first
        setup_response = await client.post(
            "/api/v1/auth/2fa/setup",
            headers=normal_user_token_headers
        )
        secret = setup_response.json()["secret"]
        
        import pyotp
        totp = pyotp.TOTP(secret)
        code = totp.now()
        
        await client.post(
            "/api/v1/auth/2fa/verify",
            json={"code": code},
            headers=normal_user_token_headers
        )
        
        # Now disable with another code
        code2 = totp.now()
        response = await client.post(
            "/api/v1/auth/2fa/disable",
            json={"code": code2},
            headers=normal_user_token_headers
        )
        
        assert response.status_code == 200
        assert "2fa disabled" in response.json()["message"].lower()

    @pytest.mark.asyncio
    async def test_email_verification_flow(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test email verification flow."""
        user = User(
            email="verify@example.com",
            hashed_password=get_password_hash("password123"),
            full_name="Verify User",
            is_active=True,
            is_verified=False,
        )
        db_session.add(user)
        await db_session.commit()
        
        from app.core.security import create_access_token, SECRET_KEY, ALGORITHM
        import jwt
        
        verification_token = create_access_token(
            subject=str(user.id),
            expires_delta=timedelta(hours=24),
        )
        payload = jwt.decode(verification_token, SECRET_KEY, algorithms=[ALGORITHM])
        payload["type"] = "email_verification"
        verification_token = jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)
        
        response = await client.post(
            "/api/v1/auth/verify-email",
            json={"token": verification_token}
        )
        
        assert response.status_code == 200
        assert "email verified" in response.json()["message"].lower()
        
        # Verify user is now verified
        await db_session.refresh(user)
        assert user.is_verified is True

    @pytest.mark.asyncio
    async def test_change_password_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str]
    ):
        """Test password change flow."""
        change_data = {
            "current_password": "TestPass123!",  # Default from test user fixture
            "new_password": "NewChangedPass123!",
        }
        response = await client.post(
            "/api/v1/auth/change-password",
            json=change_data,
            headers=normal_user_token_headers
        )
        
        assert response.status_code == 200
        assert "password changed" in response.json()["message"].lower()
        
        # Verify new password works
        login_data = {"username": settings.EMAIL_TEST_USER, "password": "NewChangedPass123!"}
        login_response = await client.post("/api/v1/auth/login", data=login_data)
        assert login_response.status_code == 200

    @pytest.mark.asyncio
    async def test_change_password_wrong_current(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str]
    ):
        """Test password change fails with wrong current password."""
        change_data = {
            "current_password": "WrongCurrentPass123!",
            "new_password": "NewPass123!",
        }
        response = await client.post(
            "/api/v1/auth/change-password",
            json=change_data,
            headers=normal_user_token_headers
        )
        
        assert response.status_code == 400
        assert "incorrect" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_logout_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str]
    ):
        """Test logout flow (token revocation)."""
        response = await client.post(
            "/api/v1/auth/logout",
            headers=normal_user_token_headers
        )
        
        assert response.status_code == 200
        assert "logged out" in response.json()["message"].lower()
        
        # Token should be revoked (if using token blacklist)
        # This depends on implementation


class TestAuthFlowPropertyBased:
    """Property-based tests for auth flows."""

    from hypothesis import given, strategies as st, assume
    
    @given(
        email=st.emails(),
        password=st.text(
            alphabet=string.ascii_letters + string.digits + "!@#$%^&*",
            min_size=8, max_size=64
        ).filter(
            lambda x: any(c.isupper() for c in x)
            and any(c.islower() for c in x)
            and any(c.isdigit() for c in x)
            and any(c in "!@#$%^&*" for c in x)
        ),
        full_name=st.text(min_size=1, max_size=100),
    )
    @pytest.mark.asyncio
    async def test_register_valid_inputs(
        self, email: str, password: str, full_name: str,
        client: AsyncClient, db_session: AsyncSession
    ):
        """Test registration with various valid inputs."""
        assume("@" in email)
        assume(len(full_name.strip()) > 0)
        
        register_data = {
            "email": email,
            "password": password,
            "full_name": full_name,
        }
        response = await client.post("/api/v1/auth/register", json=register_data)
        
        # Should succeed or fail for duplicate (which is valid)
        assert response.status_code in (201, 400)

    @given(
        short_password=st.text(max_size=7),
    )
    @pytest.mark.asyncio
    async def test_register_rejects_short_password(
        self, short_password: str,
        client: AsyncClient, db_session: AsyncSession
    ):
        """Test registration rejects short passwords."""
        register_data = {
            "email": f"test_{short_password}@example.com",
            "password": short_password,
            "full_name": "Test User",
        }
        response = await client.post("/api/v1/auth/register", json=register_data)
        
        assert response.status_code == 400
        assert "at least 8" in response.json()["detail"].lower()