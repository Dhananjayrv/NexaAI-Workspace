"""
Unit tests for UsageService.

Tests cover:
- Usage recording and tracking
- API key management
- Rate limiting
- Quota enforcement
- Usage analytics and reporting
- Cost calculation
"""
import pytest
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from decimal import Decimal

from app.models.usage import UsageRecord, APIKey, UsageRecordCreate, APIKeyCreate
from app.models.workspace import Workspace
from app.schemas.usage import (
    UsageRecordCreate as UsageRecordCreateSchema,
    APIKeyCreate as APIKeyCreateSchema,
    APIKeyUpdate,
    UsageStats,
    UsageReport,
    QuotaCheck,
)
from app.services.usage_service import UsageService
from app.services.usage_repository import UsageRepository
from app.services.billing_service import BillingService


class TestUsageServiceUnit:
    """Unit tests for UsageService with mocked dependencies."""

    @pytest.fixture
    def mock_usage_repo(self) -> MagicMock:
        """Create a mock UsageRepository."""
        repo = MagicMock(spec=UsageRepository)
        repo.create_usage_record = AsyncMock()
        repo.get_usage_record = AsyncMock()
        repo.list_usage_records = AsyncMock()
        repo.get_workspace_usage = AsyncMock()
        repo.get_user_usage = AsyncMock()
        repo.create_api_key = AsyncMock()
        repo.get_api_key = AsyncMock()
        repo.get_api_key_by_prefix = AsyncMock()
        repo.list_api_keys = AsyncMock()
        repo.update_api_key = AsyncMock()
        repo.delete_api_key = AsyncMock()
        repo.increment_usage = AsyncMock()
        return repo

    @pytest.fixture
    def mock_billing_service(self) -> MagicMock:
        """Create a mock BillingService."""
        service = MagicMock(spec=BillingService)
        service.get_workspace_subscription = AsyncMock()
        return service

    @pytest.fixture
    def usage_service(
        self,
        mock_usage_repo: MagicMock,
        mock_billing_service: MagicMock,
    ) -> UsageService:
        """Create UsageService with mocked dependencies."""
        return UsageService(
            usage_repo=mock_usage_repo,
            billing_service=mock_billing_service,
        )

    @pytest.fixture
    def sample_workspace(self) -> Workspace:
        """Create a sample workspace."""
        return Workspace(
            id=uuid4(),
            name="Test Workspace",
            owner_id=uuid4(),
        )

    @pytest.fixture
    def sample_api_key(self, sample_workspace: Workspace) -> APIKey:
        """Create a sample API key."""
        return APIKey(
            id=uuid4(),
            name="Test API Key",
            key_hash="hashed_key",
            key_prefix="sk_test1",
            workspace_id=sample_workspace.id,
            created_by_id=sample_workspace.owner_id,
            is_active=True,
            rate_limit_rpm=60,
            rate_limit_tpm=10000,
            last_used_at=None,
        )

    @pytest.fixture
    def sample_usage_records(self, sample_workspace: Workspace) -> list[UsageRecord]:
        """Create sample usage records."""
        records = []
        for i in range(10):
            record = UsageRecord(
                id=uuid4(),
                workspace_id=sample_workspace.id,
                user_id=sample_workspace.owner_id,
                api_key_id=None,
                endpoint="/api/v1/chat/completions",
                model="gpt-4",
                prompt_tokens=100 + i * 10,
                completion_tokens=50 + i * 5,
                total_tokens=150 + i * 15,
                cost_usd=Decimal("0.001") * (i + 1),
                request_duration_ms=500 + i * 50,
                status_code=200,
                created_at=datetime.utcnow() - timedelta(hours=i),
            )
            records.append(record)
        return records

    # --- Usage Recording Tests ---

    @pytest.mark.asyncio
    async def test_record_usage_success(
        self, usage_service: UsageService, mock_usage_repo: MagicMock,
        sample_workspace: Workspace
    ):
        """Test successful usage recording."""
        record_data = UsageRecordCreateSchema(
            workspace_id=sample_workspace.id,
            user_id=sample_workspace.owner_id,
            endpoint="/api/v1/chat/completions",
            model="gpt-4",
            prompt_tokens=150,
            completion_tokens=75,
            total_tokens=225,
            cost_usd=Decimal("0.0045"),
            request_duration_ms=800,
            status_code=200,
        )
        
        created = UsageRecord(
            id=uuid4(),
            **record_data.model_dump(),
            created_at=datetime.utcnow(),
        )
        mock_usage_repo.create_usage_record.return_value = created
        
        record = await usage_service.record_usage(record_data)
        
        assert record.workspace_id == sample_workspace.id
        assert record.model == "gpt-4"
        assert record.total_tokens == 225
        assert record.cost_usd == Decimal("0.0045")
        mock_usage_repo.create_usage_record.assert_called_once()

    @pytest.mark.asyncio
    async def test_record_usage_with_api_key(
        self, usage_service: UsageService, mock_usage_repo: MagicMock,
        sample_workspace: Workspace, sample_api_key: APIKey
    ):
        """Test usage recording with API key."""
        record_data = UsageRecordCreateSchema(
            workspace_id=sample_workspace.id,
            user_id=sample_workspace.owner_id,
            api_key_id=sample_api_key.id,
            endpoint="/api/v1/chat/completions",
            model="gpt-3.5-turbo",
            prompt_tokens=100,
            completion_tokens=50,
            total_tokens=150,
            cost_usd=Decimal("0.0003"),
            request_duration_ms=300,
            status_code=200,
        )
        
        created = UsageRecord(
            id=uuid4(),
            **record_data.model_dump(),
            created_at=datetime.utcnow(),
        )
        mock_usage_repo.create_usage_record.return_value = created
        mock_usage_repo.increment_usage.return_value = None
        
        record = await usage_service.record_usage(record_data)
        
        assert record.api_key_id == sample_api_key.id
        mock_usage_repo.increment_usage.assert_called_once_with(sample_api_key.id)

    # --- API Key Management Tests ---

    @pytest.mark.asyncio
    async def test_create_api_key_success(
        self, usage_service: UsageService, mock_usage_repo: MagicMock,
        sample_workspace: Workspace
    ):
        """Test successful API key creation."""
        from app.core.security import get_password_hash
        import secrets
        
        key_data = APIKeyCreateSchema(
            name="Production API Key",
            workspace_id=sample_workspace.id,
            created_by_id=sample_workspace.owner_id,
            rate_limit_rpm=100,
            rate_limit_tpm=50000,
            expires_at=datetime.utcnow() + timedelta(days=365),
        )
        
        raw_key = secrets.token_urlsafe(32)
        with patch("secrets.token_urlsafe", return_value=raw_key):
            with patch("app.core.security.get_password_hash") as mock_hash:
                mock_hash.return_value = "hashed_" + raw_key
                
                created = APIKey(
                    id=uuid4(),
                    **key_data.model_dump(),
                    key_hash="hashed_" + raw_key,
                    key_prefix=raw_key[:8],
                    is_active=True,
                )
                mock_usage_repo.create_api_key.return_value = created
                
                api_key = await usage_service.create_api_key(key_data)
        
        assert api_key.name == "Production API Key"
        assert api_key.key_prefix == raw_key[:8]
        assert api_key.is_active is True
        # Raw key should be returned only once
        assert hasattr(api_key, '_raw_key')
        assert api_key._raw_key == raw_key
        mock_usage_repo.create_api_key.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_api_key(
        self, usage_service: UsageService, mock_usage_repo: MagicMock,
        sample_api_key: APIKey
    ):
        """Test getting API key by ID."""
        mock_usage_repo.get_api_key.return_value = sample_api_key
        
        api_key = await usage_service.get_api_key(sample_api_key.id)
        
        assert api_key.id == sample_api_key.id
        assert api_key.name == "Test API Key"
        mock_usage_repo.get_api_key.assert_called_once_with(sample_api_key.id)

    @pytest.mark.asyncio
    async def test_validate_api_key_success(
        self, usage_service: UsageService, mock_usage_repo: MagicMock,
        sample_api_key: APIKey
    ):
        """Test successful API key validation."""
        mock_usage_repo.get_api_key_by_prefix.return_value = sample_api_key
        
        with patch("app.core.security.verify_password", return_value=True):
            validated = await usage_service.validate_api_key(
                f"{sample_api_key.key_prefix}{'rest_of_key'}"
            )
        
        assert validated == sample_api_key
        mock_usage_repo.get_api_key_by_prefix.assert_called_once_with(sample_api_key.key_prefix)

    @pytest.mark.asyncio
    async def test_validate_api_key_invalid(
        self, usage_service: UsageService, mock_usage_repo: MagicMock,
        sample_api_key: APIKey
    ):
        """Test API key validation fails for wrong key."""
        mock_usage_repo.get_api_key_by_prefix.return_value = sample_api_key
        
        with patch("app.core.security.verify_password", return_value=False):
            validated = await usage_service.validate_api_key(
                f"{sample_api_key.key_prefix}wrong_key"
            )
        
        assert validated is None

    @pytest.mark.asyncio
    async def test_validate_api_key_inactive(
        self, usage_service: UsageService, mock_usage_repo: MagicMock,
        sample_api_key: APIKey
    ):
        """Test API key validation fails for inactive key."""
        sample_api_key.is_active = False
        mock_usage_repo.get_api_key_by_prefix.return_value = sample_api_key
        
        with patch("app.core.security.verify_password", return_value=True):
            validated = await usage_service.validate_api_key(
                f"{sample_api_key.key_prefix}correct_key"
            )
        
        assert validated is None

    @pytest.mark.asyncio
    async def test_validate_api_key_expired(
        self, usage_service: UsageService, mock_usage_repo: MagicMock,
        sample_api_key: APIKey
    ):
        """Test API key validation fails for expired key."""
        sample_api_key.expires_at = datetime.utcnow() - timedelta(days=1)
        mock_usage_repo.get_api_key_by_prefix.return_value = sample_api_key
        
        with patch("app.core.security.verify_password", return_value=True):
            validated = await usage_service.validate_api_key(
                f"{sample_api_key.key_prefix}correct_key"
            )
        
        assert validated is None

    @pytest.mark.asyncio
    async def test_update_api_key(
        self, usage_service: UsageService, mock_usage_repo: MagicMock,
        sample_api_key: APIKey
    ):
        """Test updating API key."""
        mock_usage_repo.get_api_key.return_value = sample_api_key
        
        update = APIKeyUpdate(
            name="Updated Key Name",
            rate_limit_rpm=200,
            is_active=False,
        )
        updated = APIKey(
            **sample_api_key.model_dump(),
            name="Updated Key Name",
            rate_limit_rpm=200,
            is_active=False,
        )
        mock_usage_repo.update_api_key.return_value = updated
        
        api_key = await usage_service.update_api_key(sample_api_key.id, update)
        
        assert api_key.name == "Updated Key Name"
        assert api_key.rate_limit_rpm == 200
        assert api_key.is_active is False
        mock_usage_repo.update_api_key.assert_called_once()

    @pytest.mark.asyncio
    async def test_delete_api_key(
        self, usage_service: UsageService, mock_usage_repo: MagicMock,
        sample_api_key: APIKey
    ):
        """Test deleting (revoking) API key."""
        mock_usage_repo.get_api_key.return_value = sample_api_key
        
        result = await usage_service.delete_api_key(sample_api_key.id)
        
        assert result == {"message": "API key revoked successfully"}
        mock_usage_repo.delete_api_key.assert_called_once_with(sample_api_key.id)

    @pytest.mark.asyncio
    async def test_list_api_keys(
        self, usage_service: UsageService, mock_usage_repo: MagicMock,
        sample_workspace: Workspace, sample_api_key: APIKey
    ):
        """Test listing workspace API keys."""
        mock_usage_repo.list_api_keys.return_value = [sample_api_key]
        
        keys = await usage_service.list_api_keys(sample_workspace.id)
        
        assert len(keys) == 1
        assert keys[0].id == sample_api_key.id
        mock_usage_repo.list_api_keys.assert_called_once_with(sample_workspace.id)

    # --- Quota Checking Tests ---

    @pytest.mark.asyncio
    async def test_check_quota_within_limits(
        self, usage_service: UsageService, mock_usage_repo: MagicMock,
        mock_billing_service: MagicMock, sample_workspace: Workspace,
        sample_usage_records: list[UsageRecord]
    ):
        """Test quota check when within limits."""
        from app.models.billing import Plan, Subscription
        
        plan = Plan(
            id=uuid4(), name="Pro", price_monthly=Decimal("29"), price_yearly=Decimal("290"),
            max_workspaces=10, max_members_per_workspace=50, max_projects_per_workspace=100,
            max_api_calls_per_month=100000, max_storage_gb=10, features={}, is_active=True,
        )
        subscription = Subscription(
            id=uuid4(), workspace_id=sample_workspace.id, plan_id=plan.id,
            status="active", stripe_subscription_id="sub_test",
            current_period_start=datetime.utcnow() - timedelta(days=5),
            current_period_end=datetime.utcnow() + timedelta(days=25),
        )
        
        mock_billing_service.get_workspace_subscription.return_value = subscription
        mock_usage_repo.get_workspace_usage.return_value = {
            "api_calls_this_period": 50000,
            "tokens_this_period": 1000000,
            "storage_used_gb": 2.5,
        }
        
        quota = await usage_service.check_quota(sample_workspace.id)
        
        assert isinstance(quota, QuotaCheck)
        assert quota.api_calls_allowed is True
        assert quota.api_calls_used == 50000
        assert quota.api_calls_limit == 100000
        assert quota.tokens_allowed is True
        assert quota.storage_allowed is True

    @pytest.mark.asyncio
    async def test_check_quota_exceeded_api_calls(
        self, usage_service: UsageService, mock_usage_repo: MagicMock,
        mock_billing_service: MagicMock, sample_workspace: Workspace
    ):
        """Test quota check when API calls exceeded."""
        from app.models.billing import Plan, Subscription
        
        plan = Plan(
            id=uuid4(), name="Pro", price_monthly=Decimal("29"), price_yearly=Decimal("290"),
            max_workspaces=10, max_members_per_workspace=50, max_projects_per_workspace=100,
            max_api_calls_per_month=10000, max_storage_gb=10, features={}, is_active=True,
        )
        subscription = Subscription(
            id=uuid4(), workspace_id=sample_workspace.id, plan_id=plan.id,
            status="active", stripe_subscription_id="sub_test",
            current_period_start=datetime.utcnow() - timedelta(days=5),
            current_period_end=datetime.utcnow() + timedelta(days=25),
        )
        
        mock_billing_service.get_workspace_subscription.return_value = subscription
        mock_usage_repo.get_workspace_usage.return_value = {
            "api_calls_this_period": 10500,  # Exceeds limit
            "tokens_this_period": 1000000,
            "storage_used_gb": 2.5,
        }
        
        quota = await usage_service.check_quota(sample_workspace.id)
        
        assert quota.api_calls_allowed is False
        assert quota.api_calls_used == 10500
        assert quota.api_calls_limit == 10000

    @pytest.mark.asyncio
    async def test_check_quota_no_subscription(
        self, usage_service: UsageService, mock_billing_service: MagicMock,
        sample_workspace: Workspace
    ):
        """Test quota check for workspace without subscription (free tier)."""
        mock_billing_service.get_workspace_subscription.return_value = None
        mock_usage_repo.get_workspace_usage.return_value = {
            "api_calls_this_period": 500,
            "tokens_this_period": 10000,
            "storage_used_gb": 0.1,
        }
        
        quota = await usage_service.check_quota(sample_workspace.id)
        
        # Free tier limits
        assert quota.api_calls_limit == 1000
        assert quota.api_calls_allowed is True  # 500 < 1000
        assert quota.tokens_limit == 100000

    # --- Usage Analytics Tests ---

    @pytest.mark.asyncio
    async def test_get_usage_stats(
        self, usage_service: UsageService, mock_usage_repo: MagicMock,
        sample_workspace: Workspace, sample_usage_records: list[UsageRecord]
    ):
        """Test getting usage statistics."""
        mock_usage_repo.get_workspace_usage.return_value = {
            "total_api_calls": 1000,
            "total_tokens": 500000,
            "total_cost_usd": Decimal("15.50"),
            "avg_latency_ms": 650,
            "by_model": {"gpt-4": 600, "gpt-3.5-turbo": 400},
            "by_endpoint": {"/api/v1/chat/completions": 800, "/api/v1/embeddings": 200},
            "by_day": {str((datetime.utcnow() - timedelta(days=i)).date()): 100 for i in range(10)},
        }
        
        stats = await usage_service.get_usage_stats(
            sample_workspace.id,
            start_date=datetime.utcnow() - timedelta(days=30),
            end_date=datetime.utcnow(),
        )
        
        assert isinstance(stats, UsageStats)
        assert stats.total_api_calls == 1000
        assert stats.total_tokens == 500000
        assert stats.total_cost_usd == Decimal("15.50")
        assert stats.avg_latency_ms == 650
        assert stats.by_model["gpt-4"] == 600

    @pytest.mark.asyncio
    async def test_get_usage_report(
        self, usage_service: UsageService, mock_usage_repo: MagicMock,
        sample_workspace: Workspace, sample_usage_records: list[UsageRecord]
    ):
        """Test generating usage report."""
        mock_usage_repo.list_usage_records.return_value = sample_usage_records
        
        report = await usage_service.generate_usage_report(
            workspace_id=sample_workspace.id,
            start_date=datetime.utcnow() - timedelta(days=7),
            end_date=datetime.utcnow(),
            group_by="day",
        )
        
        assert isinstance(report, UsageReport)
        assert report.workspace_id == sample_workspace.id
        assert len(report.data_points) > 0
        assert report.summary["total_requests"] == 10
        assert report.summary["total_tokens"] == sum(r.total_tokens for r in sample_usage_records)

    @pytest.mark.asyncio
    async def test_get_user_usage(
        self, usage_service: UsageService, mock_usage_repo: MagicMock,
        sample_workspace: Workspace, sample_usage_records: list[UsageRecord]
    ):
        """Test getting usage for a specific user."""
        user_id = sample_workspace.owner_id
        user_records = [r for r in sample_usage_records if r.user_id == user_id]
        
        mock_usage_repo.get_user_usage.return_value = {
            "total_api_calls": len(user_records),
            "total_tokens": sum(r.total_tokens for r in user_records),
            "total_cost_usd": sum(r.cost_usd for r in user_records),
            "by_model": {"gpt-4": 6, "gpt-3.5-turbo": 4},
        }
        
        stats = await usage_service.get_user_usage(
            workspace_id=sample_workspace.id,
            user_id=user_id,
            start_date=datetime.utcnow() - timedelta(days=30),
        )
        
        assert stats.total_api_calls == len(user_records)
        assert stats.by_model["gpt-4"] == 6

    # --- Cost Calculation Tests ---

    def test_calculate_cost_openai(
        self, usage_service: UsageService
    ):
        """Test cost calculation for OpenAI models."""
        # GPT-4: $0.03/1K prompt, $0.06/1K completion
        cost = usage_service.calculate_cost(
            model="gpt-4",
            prompt_tokens=1000,
            completion_tokens=500,
        )
        expected = (1000/1000) * 0.03 + (500/1000) * 0.06
        assert cost == pytest.approx(expected, rel=0.01)

        # GPT-3.5-turbo: $0.0015/1K prompt, $0.002/1K completion
        cost = usage_service.calculate_cost(
            model="gpt-3.5-turbo",
            prompt_tokens=1000,
            completion_tokens=500,
        )
        expected = (1000/1000) * 0.0015 + (500/1000) * 0.002
        assert cost == pytest.approx(expected, rel=0.01)

    def test_calculate_cost_embeddings(
        self, usage_service: UsageService
    ):
        """Test cost calculation for embedding models."""
        # text-embedding-3-small: $0.00002/1K tokens
        cost = usage_service.calculate_cost(
            model="text-embedding-3-small",
            prompt_tokens=10000,  # Embeddings use prompt_tokens for input
            completion_tokens=0,
        )
        expected = (10000/1000) * 0.00002
        assert cost == pytest.approx(expected, rel=0.01)

    def test_calculate_cost_unknown_model(
        self, usage_service: UsageService
    ):
        """Test cost calculation for unknown model uses default."""
        cost = usage_service.calculate_cost(
            model="unknown-model",
            prompt_tokens=1000,
            completion_tokens=500,
        )
        # Should use a default rate
        assert cost > 0


# Property-based tests
from hypothesis import given, strategies as st, assume
from decimal import Decimal

class TestUsageServicePropertyBased:
    """Property-based tests for UsageService."""

    @given(
        prompt_tokens=st.integers(min_value=0, max_value=100000),
        completion_tokens=st.integers(min_value=0, max_value=100000),
    )
    def test_calculate_cost_non_negative(
        self, prompt_tokens: int, completion_tokens: int,
        usage_service: UsageService
    ):
        """Test cost calculation always returns non-negative."""
        cost = usage_service.calculate_cost(
            model="gpt-4",
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )
        assert cost >= 0

    @given(
        prompt_tokens=st.integers(min_value=1, max_value=10000),
        completion_tokens=st.integers(min_value=1, max_value=10000),
    )
    def test_calculate_cost_monotonic(
        self, prompt_tokens: int, completion_tokens: int,
        usage_service: UsageService
    ):
        """Test cost increases with more tokens."""
        cost1 = usage_service.calculate_cost(
            model="gpt-4",
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )
        cost2 = usage_service.calculate_cost(
            model="gpt-4",
            prompt_tokens=prompt_tokens * 2,
            completion_tokens=completion_tokens * 2,
        )
        assert cost2 >= cost1

    @given(
        rpm=st.integers(min_value=1, max_value=10000),
        tpm=st.integers(min_value=1, max_value=1000000),
    )
    @pytest.mark.asyncio
    async def test_api_key_rate_limits(
        self, rpm: int, tpm: int,
        usage_service: UsageService, mock_usage_repo: MagicMock,
        sample_workspace: Workspace
    ):
        """Test API key creation with various rate limits."""
        from app.core.security import get_password_hash
        import secrets
        
        key_data = APIKeyCreateSchema(
            name="Test Key",
            workspace_id=sample_workspace.id,
            created_by_id=sample_workspace.owner_id,
            rate_limit_rpm=rpm,
            rate_limit_tpm=tpm,
        )
        
        raw_key = secrets.token_urlsafe(32)
        with patch("secrets.token_urlsafe", return_value=raw_key):
            with patch("app.core.security.get_password_hash") as mock_hash:
                mock_hash.return_value = "hashed"
                
                created = APIKey(
                    id=uuid4(), **key_data.model_dump(),
                    key_hash="hashed", key_prefix=raw_key[:8], is_active=True,
                )
                mock_usage_repo.create_api_key.return_value = created
                
                api_key = await usage_service.create_api_key(key_data)
        
        assert api_key.rate_limit_rpm == rpm
        assert api_key.rate_limit_tpm == tpm