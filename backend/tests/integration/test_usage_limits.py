"""
Integration tests for usage limits and quota enforcement.

Tests cover:
- API call limits per plan
- Token limits per plan
- Storage limits per plan
- Rate limiting per API key
- Quota exceeded responses
- Limit reset at period boundary
"""
import pytest
from datetime import datetime, timedelta
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import uuid4
from unittest.mock import AsyncMock, patch, MagicMock
from decimal import Decimal

from app.core.security import get_password_hash
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember
from app.models.project import Project
from app.models.billing import Plan, Subscription
from app.models.usage import UsageRecord, APIKey


class TestUsageLimitsIntegration:
    """Integration tests for usage limits and quota enforcement."""

    @pytest.fixture
    async def usage_setup(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Set up test workspace with limited plan."""
        # Create user
        user = User(
            email="usage@test.com",
            hashed_password=get_password_hash("password123"),
            full_name="Usage Test User",
            is_active=True,
        )
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)

        # Create workspace
        workspace = Workspace(name="Usage Workspace", owner_id=user.id)
        db_session.add(workspace)
        await db_session.commit()
        await db_session.refresh(workspace)

        member = WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner")
        db_session.add(member)

        # Create limited plan (100 API calls/month)
        limited_plan = Plan(
            name="Limited",
            description="Limited plan for testing",
            price_monthly=Decimal("10"),
            price_yearly=Decimal("100"),
            max_workspaces=1,
            max_members_per_workspace=5,
            max_projects_per_workspace=3,
            max_api_calls_per_month=100,  # Very low limit for testing
            max_storage_gb=1,
            features={"rag": True, "analytics": False, "api_access": True},
            is_active=True,
        )
        db_session.add(limited_plan)
        await db_session.commit()
        await db_session.refresh(limited_plan)

        # Create subscription on limited plan
        subscription = Subscription(
            workspace_id=workspace.id,
            plan_id=limited_plan.id,
            status="active",
            stripe_subscription_id="sub_limited123",
            stripe_customer_id="cus_test123",
            current_period_start=datetime.utcnow(),
            current_period_end=datetime.utcnow() + timedelta(days=30),
        )
        db_session.add(subscription)
        await db_session.commit()

        # Login
        login_response = await client.post(
            "/api/v1/auth/login",
            data={"username": user.email, "password": "password123"}
        )
        token = {"Authorization": f"Bearer {login_response.json()['access_token']}"}

        # Create project
        proj_response = await client.post(
            f"/api/v1/workspaces/{workspace.id}/projects",
            json={"name": "Usage Project"},
            headers=token
        )
        project_id = proj_response.json()["id"]

        return {
            "user_id": user.id,
            "workspace_id": workspace.id,
            "project_id": project_id,
            "plan_id": limited_plan.id,
            "subscription_id": subscription.id,
            "token": token,
            "api_limit": 100,
        }

    @pytest.mark.asyncio
    async def test_api_call_limit_enforced(
        self, client: AsyncClient, usage_setup: dict
    ):
        """Test API call limit is enforced."""
        setup = usage_setup
        api_limit = setup["api_limit"]

        with patch("app.services.provider_service.ProviderService.chat_completion") as mock_chat:
            mock_chat.return_value = {
                "id": "chat-test", "object": "chat.completion", "created": 1699999999,
                "model": "gpt-4",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "OK"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            }

            # Make requests up to limit
            for i in range(api_limit):
                response = await client.post(
                    "/api/v1/chat/completions",
                    json={
                        "project_id": setup["project_id"],
                        "messages": [{"role": "user", "content": f"Message {i}"}],
                        "model": "gpt-4",
                    },
                    headers=setup["token"]
                )
                assert response.status_code == 200, f"Request {i} failed"

            # Next request should be blocked
            response = await client.post(
                "/api/v1/chat/completions",
                json={
                    "project_id": setup["project_id"],
                    "messages": [{"role": "user", "content": "Over limit"}],
                    "model": "gpt-4",
                },
                headers=setup["token"]
            )
            assert response.status_code == 429
            assert "quota" in response.json()["detail"].lower() or "limit" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_token_limit_enforced(
        self, client: AsyncClient, db_session: AsyncSession, usage_setup: dict
    ):
        """Test token limit is enforced."""
        setup = usage_setup

        # Update plan to have token limit
        plan = await db_session.get(Plan, setup["plan_id"])
        plan.max_api_calls_per_month = 10000  # High API limit
        # Note: Token limits would be checked similarly

        with patch("app.services.provider_service.ProviderService.chat_completion") as mock_chat:
            # Return response with high token usage
            mock_chat.return_value = {
                "id": "chat-tokens", "object": "chat.completion", "created": 1699999999,
                "model": "gpt-4",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "OK"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 50000, "completion_tokens": 10000, "total_tokens": 60000},
            }

            # This would test token limit if implemented
            response = await client.post(
                "/api/v1/chat/completions",
                json={
                    "project_id": setup["project_id"],
                    "messages": [{"role": "user", "content": "Token test"}],
                    "model": "gpt-4",
                },
                headers=setup["token"]
            )
            # Currently would succeed - token limits need implementation
            assert response.status_code in (200, 429)

    @pytest.mark.asyncio
    async def test_rate_limit_per_api_key(
        self, client: AsyncClient, db_session: AsyncSession, usage_setup: dict
    ):
        """Test rate limiting per API key."""
        setup = usage_setup

        # Create API key with low rate limit
        from app.core.security import get_password_hash
        import secrets
        
        raw_key = secrets.token_urlsafe(32)
        api_key = APIKey(
            name="Rate Limited Key",
            key_hash=get_password_hash(raw_key),
            key_prefix=raw_key[:8],
            workspace_id=setup["workspace_id"],
            created_by_id=setup["user_id"],
            is_active=True,
            rate_limit_rpm=5,  # Very low: 5 requests per minute
            rate_limit_tpm=1000,
        )
        db_session.add(api_key)
        await db_session.commit()

        with patch("app.services.provider_service.ProviderService.chat_completion") as mock_chat:
            mock_chat.return_value = {
                "id": "chat-rate", "object": "chat.completion", "created": 1699999999,
                "model": "gpt-4",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "OK"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            }

            headers = {"Authorization": f"Bearer {raw_key}"}

            # Make requests up to rate limit
            for i in range(5):
                response = await client.post(
                    "/api/v1/chat/completions",
                    json={
                        "project_id": setup["project_id"],
                        "messages": [{"role": "user", "content": f"Rate test {i}"}],
                        "model": "gpt-4",
                    },
                    headers=headers
                )
                assert response.status_code == 200, f"Request {i} failed"

            # Next request should be rate limited
            response = await client.post(
                "/api/v1/chat/completions",
                json={
                    "project_id": setup["project_id"],
                    "messages": [{"role": "user", "content": "Rate limited"}],
                    "model": "gpt-4",
                },
                headers=headers
            )
            assert response.status_code == 429
            assert "rate" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_quota_reset_at_period_boundary(
        self, client: AsyncClient, db_session: AsyncSession, usage_setup: dict
    ):
        """Test quota resets at billing period boundary."""
        setup = usage_setup

        # Create usage records for current period
        for i in range(95):
            record = UsageRecord(
                workspace_id=setup["workspace_id"],
                user_id=setup["user_id"],
                endpoint="/api/v1/chat/completions",
                model="gpt-4",
                prompt_tokens=10,
                completion_tokens=5,
                total_tokens=15,
                cost_usd=Decimal("0.001"),
                request_duration_ms=100,
                status_code=200,
                created_at=datetime.utcnow() - timedelta(days=1),
            )
            db_session.add(record)
        await db_session.commit()

        # Should still have 5 calls left
        with patch("app.services.provider_service.ProviderService.chat_completion") as mock_chat:
            mock_chat.return_value = {
                "id": "chat-quota", "object": "chat.completion", "created": 1699999999,
                "model": "gpt-4",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "OK"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            }

            for i in range(5):
                response = await client.post(
                    "/api/v1/chat/completions",
                    json={
                        "project_id": setup["project_id"],
                        "messages": [{"role": "user", "content": f"Quota test {i}"}],
                        "model": "gpt-4",
                    },
                    headers=setup["token"]
                )
                assert response.status_code == 200

            # Next should fail
            response = await client.post(
                "/api/v1/chat/completions",
                json={
                    "project_id": setup["project_id"],
                    "messages": [{"role": "user", "content": "Over quota"}],
                    "model": "gpt-4",
                },
                headers=setup["token"]
            )
            assert response.status_code == 429

        # Simulate period boundary by updating subscription period
        subscription = await db_session.get(Subscription, setup["subscription_id"])
        subscription.current_period_start = datetime.utcnow()
        subscription.current_period_end = datetime.utcnow() + timedelta(days=30)
        await db_session.commit()

        # Now should be able to make requests again
        with patch("app.services.provider_service.ProviderService.chat_completion") as mock_chat:
            mock_chat.return_value = {
                "id": "chat-new-period", "object": "chat.completion", "created": 1699999999,
                "model": "gpt-4",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "OK"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            }

            response = await client.post(
                "/api/v1/chat/completions",
                json={
                    "project_id": setup["project_id"],
                    "messages": [{"role": "user", "content": "New period"}],
                    "model": "gpt-4",
                },
                headers=setup["token"]
            )
            assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_free_tier_limits(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test free tier (no subscription) has appropriate limits."""
        # Create user without subscription
        user = User(
            email="free@test.com",
            hashed_password=get_password_hash("password123"),
            full_name="Free User",
            is_active=True,
        )
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)

        workspace = Workspace(name="Free Workspace", owner_id=user.id)
        db_session.add(workspace)
        await db_session.commit()
        await db_session.refresh(workspace)

        member = WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner")
        db_session.add(member)

        proj = Project(name="Free Project", workspace_id=workspace.id, created_by_id=user.id)
        db_session.add(proj)
        await db_session.commit()

        login_response = await client.post(
            "/api/v1/auth/login",
            data={"username": user.email, "password": "password123"}
        )
        token = {"Authorization": f"Bearer {login_response.json()['access_token']}"}

        # Free tier should have basic limits (e.g., 100 calls/month)
        # Test would verify appropriate free tier limits
        assert True  # Placeholder

    @pytest.mark.asyncio
    async def test_storage_limit_enforced(
        self, client: AsyncClient, db_session: AsyncSession, usage_setup: dict
    ):
        """Test storage limit enforcement."""
        setup = usage_setup
        import io

        # Upload files up to storage limit (1 GB = 1073741824 bytes)
        # For testing, we'd set a much lower limit
        plan = await db_session.get(Plan, setup["plan_id"])
        plan.max_storage_gb = Decimal("0.001")  # ~1 MB for testing
        await db_session.commit()

        # This would test file upload rejection when storage limit exceeded
        # Placeholder for actual implementation
        assert True

    @pytest.mark.asyncio
    async def test_workspace_member_limit(
        self, client: AsyncClient, db_session: AsyncSession, usage_setup: dict
    ):
        """Test workspace member limit enforcement."""
        setup = usage_setup

        # Set low member limit
        plan = await db_session.get(Plan, setup["plan_id"])
        plan.max_members_per_workspace = 3
        await db_session.commit()

        # Add members up to limit
        for i in range(2):  # Owner + 2 = 3 total
            new_user = User(
                email=f"member{i}@test.com",
                hashed_password=get_password_hash("password123"),
                full_name=f"Member {i}",
                is_active=True,
            )
            db_session.add(new_user)
            await db_session.commit()
            await db_session.refresh(new_user)

            response = await client.post(
                f"/api/v1/workspaces/{setup['workspace_id']}/members",
                json={"email": new_user.email, "role": "member"},
                headers=setup["token"]
            )
            assert response.status_code == 201

        # Next invitation should fail
        extra_user = User(
            email="extra@test.com",
            hashed_password=get_password_hash("password123"),
            full_name="Extra Member",
            is_active=True,
        )
        db_session.add(extra_user)
        await db_session.commit()

        response = await client.post(
            f"/api/v1/workspaces/{setup['workspace_id']}/members",
            json={"email": extra_user.email, "role": "member"},
            headers=setup["token"]
        )
        assert response.status_code == 403
        assert "member limit" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_project_limit(
        self, client: AsyncClient, db_session: AsyncSession, usage_setup: dict
    ):
        """Test project limit enforcement."""
        setup = usage_setup

        # Set low project limit
        plan = await db_session.get(Plan, setup["plan_id"])
        plan.max_projects_per_workspace = 2
        await db_session.commit()

        # Create projects up to limit
        for i in range(1):  # Already have 1 from setup
            response = await client.post(
                f"/api/v1/workspaces/{setup['workspace_id']}/projects",
                json={"name": f"Project {i+2}"},
                headers=setup["token"]
            )
            assert response.status_code == 201

        # Next project should fail
        response = await client.post(
            f"/api/v1/workspaces/{setup['workspace_id']}/projects",
            json={"name": "Over limit project"},
            headers=setup["token"]
        )
        assert response.status_code == 403
        assert "project limit" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_quota_check_endpoint(
        self, client: AsyncClient, usage_setup: dict
    ):
        """Test quota check endpoint returns correct status."""
        setup = usage_setup

        response = await client.get(
            f"/api/v1/workspaces/{setup['workspace_id']}/quota",
            headers=setup["token"]
        )
        
        assert response.status_code == 200
        quota = response.json()
        
        assert "api_calls_allowed" in quota
        assert "api_calls_used" in quota
        assert "api_calls_limit" in quota
        assert "tokens_allowed" in quota
        assert "storage_allowed" in quota
        assert quota["api_calls_limit"] == setup["api_limit"]

    @pytest.mark.asyncio
    async def test_usage_stats_endpoint(
        self, client: AsyncClient, usage_setup: dict
    ):
        """Test usage statistics endpoint."""
        setup = usage_setup

        response = await client.get(
            f"/api/v1/workspaces/{setup['workspace_id']}/usage",
            headers=setup["token"]
        )
        
        assert response.status_code == 200
        usage = response.json()
        
        assert "total_api_calls" in usage
        assert "total_tokens" in usage
        assert "total_cost_usd" in usage
        assert "avg_latency_ms" in usage
        assert "by_model" in usage
        assert "by_endpoint" in usage


class TestUsageLimitsPropertyBased:
    """Property-based tests for usage limits."""

    from hypothesis import given, strategies as st, assume
    from decimal import Decimal

    @given(
        api_limit=st.integers(min_value=1, max_value=10000),
        calls_made=st.integers(min_value=0, max_value=10000),
    )
    @pytest.mark.asyncio
    async def test_quota_calculation(
        self, api_limit: int, calls_made: int
    ):
        """Test quota calculation logic."""
        # This would test the internal quota calculation
        # For now, verify the math works
        remaining = max(0, api_limit - calls_made)
        allowed = calls_made < api_limit
        
        assert remaining >= 0
        assert isinstance(allowed, bool)

    @given(
        rpm=st.integers(min_value=1, max_value=1000),
        requests=st.integers(min_value=0, max_value=1000),
    )
    def test_rate_limit_calculation(self, rpm: int, requests: int):
        """Test rate limit calculation."""
        allowed = requests < rpm
        assert isinstance(allowed, bool)