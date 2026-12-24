"""
API contract tests for authentication endpoints.

Tests cover:
- Request/response validation
- Status codes
- Error response formats
- OpenAPI schema compliance
"""
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import uuid4

from app.core.security import get_password_hash
from app.models.user import User


class TestAuthAPIContract:
    """API contract tests for authentication endpoints."""

    @pytest.mark.asyncio
    async def test_register_endpoint_schema(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test POST /api/v1/auth/register request/response schema."""
        # Valid request
        valid_request = {
            "email": "schema@example.com",
            "password": "ValidPass123!",
            "full_name": "Schema Test",
        }
        response = await client.post("/api/v1/auth/register", json=valid_request)
        
        assert response.status_code == 201
        data = response.json()
        
        # Verify response structure
        assert "id" in data
        assert isinstance(data["id"], str)
        assert data["email"] == valid_request["email"]
        assert data["full_name"] == valid_request["full_name"]
        assert data["is_active"] is True
        assert data["is_superuser"] is False
        assert data["is_verified"] is False
        assert "created_at" in data
        assert "updated_at" in data
        
        # No sensitive fields in response
        assert "hashed_password" not in data
        assert "two_factor_secret" not in data

    @pytest.mark.asyncio
    async def test_register_validation_errors(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test register validation error responses."""
        # Missing required fields
        response = await client.post("/api/v1/auth/register", json={})
        assert response.status_code == 422
        errors = response.json()["detail"]
        assert any(e["loc"] == ["body", "email"] for e in errors)
        assert any(e["loc"] == ["body", "password"] for e in errors)
        
        # Invalid email
        response = await client.post("/api/v1/auth/register", json={
            "email": "not-an-email",
            "password": "ValidPass123!",
            "full_name": "Test",
        })
        assert response.status_code == 422
        
        # Weak password
        response = await client.post("/api/v1/auth/register", json={
            "email": "test@example.com",
            "password": "weak",
            "full_name": "Test",
        })
        assert response.status_code == 422
        
        # Empty full_name
        response = await client.post("/api/v1/auth/register", json={
            "email": "test@example.com",
            "password": "ValidPass123!",
            "full_name": "",
        })
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_login_endpoint_schema(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test POST /api/v1/auth/login request/response schema."""
        # Create user
        user = User(
            email="loginschema@example.com",
            hashed_password=get_password_hash("TestPass123!"),
            full_name="Login Schema",
            is_active=True,
            is_verified=True,
        )
        db_session.add(user)
        await db_session.commit()
        
        # Valid login
        response = await client.post(
            "/api/v1/auth/login",
            data={"username": user.email, "password": "TestPass123!"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify response structure
        assert "access_token" in data
        assert isinstance(data["access_token"], str)
        assert len(data["access_token"]) > 50
        assert "refresh_token" in data
        assert isinstance(data["refresh_token"], str)
        assert data["token_type"] == "bearer"

    @pytest.mark.asyncio
    async def test_login_error_responses(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test login error response formats."""
        # Non-existent user
        response = await client.post(
            "/api/v1/auth/login",
            data={"username": "nonexistent@example.com", "password": "password"}
        )
        assert response.status_code == 401
        error = response.json()
        assert "detail" in error
        
        # Wrong password
        user = User(
            email="wrongpass@example.com",
            hashed_password=get_password_hash("CorrectPass123!"),
            full_name="Wrong Pass",
            is_active=True,
        )
        db_session.add(user)
        await db_session.commit()
        
        response = await client.post(
            "/api/v1/auth/login",
            data={"username": user.email, "password": "WrongPass123!"}
        )
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_refresh_token_schema(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test POST /api/v1/auth/refresh request/response schema."""
        user = User(
            email="refreshschema@example.com",
            hashed_password=get_password_hash("password123"),
            full_name="Refresh Schema",
            is_active=True,
        )
        db_session.add(user)
        await db_session.commit()
        
        # Login first
        login_response = await client.post(
            "/api/v1/auth/login",
            data={"username": user.email, "password": "password123"}
        )
        refresh_token = login_response.json()["refresh_token"]
        
        # Refresh
        response = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh_token}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"

    @pytest.mark.asyncio
    async def test_me_endpoint_schema(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test GET /api/v1/users/me response schema."""
        user = User(
            email="meschema@example.com",
            hashed_password=get_password_hash("password123"),
            full_name="Me Schema",
            is_active=True,
        )
        db_session.add(user)
        await db_session.commit()
        
        login_response = await client.post(
            "/api/v1/auth/login",
            data={"username": user.email, "password": "password123"}
        )
        headers = {"Authorization": f"Bearer {login_response.json()['access_token']}"}
        
        response = await client.get("/api/v1/users/me", headers=headers)
        
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == user.email
        assert data["full_name"] == user.full_name
        assert "id" in data
        assert "is_active" in data
        assert "is_superuser" in data

    @pytest.mark.asyncio
    async def test_password_reset_schema(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test password reset request/confirm schema."""
        user = User(
            email="resetchema@example.com",
            hashed_password=get_password_hash("OldPass123!"),
            full_name="Reset Schema",
            is_active=True,
        )
        db_session.add(user)
        await db_session.commit()
        
        # Request reset
        response = await client.post(
            "/api/v1/auth/password-reset",
            json={"email": user.email}
        )
        assert response.status_code == 200
        data = response.json()
        assert "message" in data

    @pytest.mark.asyncio
    async def test_2fa_endpoints_schema(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test 2FA setup/verify/disable schema."""
        user = User(
            email="2faschema@example.com",
            hashed_password=get_password_hash("password123"),
            full_name="2FA Schema",
            is_active=True,
        )
        db_session.add(user)
        await db_session.commit()
        
        login_response = await client.post(
            "/api/v1/auth/login",
            data={"username": user.email, "password": "password123"}
        )
        headers = {"Authorization": f"Bearer {login_response.json()['access_token']}"}
        
        # Setup
        response = await client.post("/api/v1/auth/2fa/setup", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert "secret" in data
        assert "qr_code_url" in data
        assert data["qr_code_url"].startswith("otpauth://")
        
        # Verify (with invalid code)
        response = await client.post(
            "/api/v1/auth/2fa/verify",
            json={"code": "000000"},
            headers=headers
        )
        assert response.status_code == 400
        error = response.json()
        assert "detail" in error

    @pytest.mark.asyncio
    async def test_change_password_schema(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test password change schema."""
        user = User(
            email="changepass@example.com",
            hashed_password=get_password_hash("CurrentPass123!"),
            full_name="Change Pass",
            is_active=True,
        )
        db_session.add(user)
        await db_session.commit()
        
        login_response = await client.post(
            "/api/v1/auth/login",
            data={"username": user.email, "password": "CurrentPass123!"}
        )
        headers = {"Authorization": f"Bearer {login_response.json()['access_token']}"}
        
        # Valid change
        response = await client.post(
            "/api/v1/auth/change-password",
            json={
                "current_password": "CurrentPass123!",
                "new_password": "NewChangedPass123!",
            },
            headers=headers
        )
        assert response.status_code == 200
        data = response.json()
        assert "message" in data
        
        # Invalid current password
        response = await client.post(
            "/api/v1/auth/change-password",
            json={
                "current_password": "WrongPass123!",
                "new_password": "NewPass123!",
            },
            headers=headers
        )
        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_error_response_format_consistency(
        self, client: AsyncClient
    ):
        """Test all error responses follow consistent format."""
        # Test various error endpoints
        test_cases = [
            ("POST", "/api/v1/auth/login", {"username": "x", "password": "y"}),
            ("POST", "/api/v1/auth/register", {"email": "invalid"}),
            ("POST", "/api/v1/auth/refresh", {"refresh_token": "invalid"}),
            ("GET", "/api/v1/users/me", None),
        ]
        
        for method, url, data in test_cases:
            if method == "POST":
                response = await client.post(url, json=data if data else {})
            elif method == "GET":
                response = await client.get(url)
            
            if response.status_code >= 400:
                error = response.json()
                assert "detail" in error
                # Detail should be string or list
                assert isinstance(error["detail"], (str, list))


class TestAuthAPIOpenAPI:
    """Tests for OpenAPI schema compliance."""

    @pytest.mark.asyncio
    async def test_openapi_schema_includes_auth_endpoints(
        self, client: AsyncClient
    ):
        """Test OpenAPI schema includes all auth endpoints."""
        response = await client.get("/openapi.json")
        assert response.status_code == 200
        schema = response.json()
        
        paths = schema.get("paths", {})
        
        # Check auth endpoints exist
        assert "/api/v1/auth/register" in paths
        assert "/api/v1/auth/login" in paths
        assert "/api/v1/auth/refresh" in paths
        assert "/api/v1/auth/me" in paths
        assert "/api/v1/auth/password-reset" in paths
        assert "/api/v1/auth/2fa/setup" in paths
        assert "/api/v1/auth/change-password" in paths
        
        # Check methods
        assert "post" in paths["/api/v1/auth/register"]
        assert "post" in paths["/api/v1/auth/login"]
        assert "post" in paths["/api/v1/auth/refresh"]

    @pytest.mark.asyncio
    async def test_openapi_schema_request_models(
        self, client: AsyncClient
    ):
        """Test OpenAPI schema has correct request models."""
        response = await client.get("/openapi.json")
        schema = response.json()
        
        components = schema.get("components", {}).get("schemas", {})
        
        # Check request models exist
        assert "RegisterRequest" in components
        assert "LoginRequest" in components
        assert "Token" in components
        assert "PasswordResetRequest" in components
        assert "TwoFAVerifyRequest" in components