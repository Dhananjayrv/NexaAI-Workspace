"""
Unit tests for BillingService.

Tests cover:
- Plan management
- Subscription lifecycle (create, update, cancel, renew)
- Payment processing with Stripe
- Invoice generation
- Webhook handling
- Proration calculations
- Usage-based billing
"""
import pytest
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from decimal import Decimal

from app.models.billing import Plan, Subscription, BillingEvent, PlanCreate, SubscriptionCreate
from app.models.workspace import Workspace
from app.schemas.billing import (
    PlanCreate as PlanCreateSchema,
    PlanUpdate,
    SubscriptionCreate as SubscriptionCreateSchema,
    SubscriptionUpdate,
    CheckoutSessionRequest,
    PortalSessionRequest,
    InvoiceResponse,
)
from app.services.billing_service import BillingService
from app.services.billing_repository import BillingRepository
from app.services.stripe_service import StripeService


class TestBillingServiceUnit:
    """Unit tests for BillingService with mocked dependencies."""

    @pytest.fixture
    def mock_billing_repo(self) -> MagicMock:
        """Create a mock BillingRepository."""
        repo = MagicMock(spec=BillingRepository)
        repo.create_plan = AsyncMock()
        repo.get_plan = AsyncMock()
        repo.list_plans = AsyncMock()
        repo.update_plan = AsyncMock()
        repo.delete_plan = AsyncMock()
        repo.create_subscription = AsyncMock()
        repo.get_subscription = AsyncMock()
        repo.get_workspace_subscription = AsyncMock()
        repo.update_subscription = AsyncMock()
        repo.list_subscriptions = AsyncMock()
        repo.create_billing_event = AsyncMock()
        repo.list_billing_events = AsyncMock()
        return repo

    @pytest.fixture
    def mock_stripe_service(self) -> MagicMock:
        """Create a mock StripeService."""
        service = MagicMock(spec=StripeService)
        service.create_customer = AsyncMock()
        service.create_checkout_session = AsyncMock()
        service.create_portal_session = AsyncMock()
        service.cancel_subscription = AsyncMock()
        service.get_subscription = AsyncMock()
        service.create_price = AsyncMock()
        service.create_product = AsyncMock()
        service.construct_webhook_event = MagicMock()
        return service

    @pytest.fixture
    def billing_service(
        self,
        mock_billing_repo: MagicMock,
        mock_stripe_service: MagicMock,
    ) -> BillingService:
        """Create BillingService with mocked dependencies."""
        return BillingService(
            billing_repo=mock_billing_repo,
            stripe_service=mock_stripe_service,
        )

    @pytest.fixture
    def sample_plan(self) -> Plan:
        """Create a sample billing plan."""
        return Plan(
            id=uuid4(),
            name="Pro",
            description="Professional plan",
            price_monthly=Decimal("29.00"),
            price_yearly=Decimal("290.00"),
            currency="usd",
            interval="month",
            max_workspaces=10,
            max_members_per_workspace=50,
            max_projects_per_workspace=100,
            max_api_calls_per_month=100000,
            max_storage_gb=10,
            features={"rag": True, "analytics": True, "api_access": True, "priority_support": False},
            stripe_product_id="prod_test123",
            stripe_price_id_monthly="price_monthly123",
            stripe_price_id_yearly="price_yearly123",
            is_active=True,
            is_popular=True,
            sort_order=1,
        )

    @pytest.fixture
    def sample_workspace(self) -> Workspace:
        """Create a sample workspace."""
        return Workspace(
            id=uuid4(),
            name="Test Workspace",
            owner_id=uuid4(),
            stripe_customer_id="cus_test123",
        )

    @pytest.fixture
    def sample_subscription(self, sample_workspace: Workspace, sample_plan: Plan) -> Subscription:
        """Create a sample subscription."""
        return Subscription(
            id=uuid4(),
            workspace_id=sample_workspace.id,
            plan_id=sample_plan.id,
            status="active",
            stripe_subscription_id="sub_test123",
            stripe_customer_id=sample_workspace.stripe_customer_id,
            current_period_start=datetime.utcnow(),
            current_period_end=datetime.utcnow() + timedelta(days=30),
            cancel_at_period_end=False,
            trial_end=None,
        )

    # --- Plan Management Tests ---

    @pytest.mark.asyncio
    async def test_create_plan_success(
        self, billing_service: BillingService, mock_billing_repo: MagicMock,
        mock_stripe_service: MagicMock
    ):
        """Test successful plan creation."""
        plan_data = PlanCreateSchema(
            name="Enterprise",
            description="Enterprise plan",
            price_monthly=Decimal("99.00"),
            price_yearly=Decimal("990.00"),
            max_workspaces=50,
            max_members_per_workspace=200,
            max_projects_per_workspace=500,
            max_api_calls_per_month=1000000,
            max_storage_gb=100,
            features={"rag": True, "analytics": True, "api_access": True, "priority_support": True, "sso": True},
        )
        
        mock_stripe_service.create_product.return_value = "prod_enterprise"
        mock_stripe_service.create_price.side_effect = ["price_ent_monthly", "price_ent_yearly"]
        
        created = Plan(
            id=uuid4(),
            **plan_data.model_dump(),
            stripe_product_id="prod_enterprise",
            stripe_price_id_monthly="price_ent_monthly",
            stripe_price_id_yearly="price_ent_yearly",
            is_active=True,
        )
        mock_billing_repo.create_plan.return_value = created
        
        plan = await billing_service.create_plan(plan_data)
        
        assert plan.name == "Enterprise"
        assert plan.stripe_product_id == "prod_enterprise"
        assert plan.stripe_price_id_monthly == "price_ent_monthly"
        mock_stripe_service.create_product.assert_called_once()
        assert mock_stripe_service.create_price.call_count == 2
        mock_billing_repo.create_plan.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_plan(
        self, billing_service: BillingService, mock_billing_repo: MagicMock,
        sample_plan: Plan
    ):
        """Test getting a plan by ID."""
        mock_billing_repo.get_plan.return_value = sample_plan
        
        plan = await billing_service.get_plan(sample_plan.id)
        
        assert plan.id == sample_plan.id
        assert plan.name == "Pro"
        mock_billing_repo.get_plan.assert_called_once_with(sample_plan.id)

    @pytest.mark.asyncio
    async def test_list_plans(
        self, billing_service: BillingService, mock_billing_repo: MagicMock,
        sample_plan: Plan
    ):
        """Test listing active plans."""
        mock_billing_repo.list_plans.return_value = [sample_plan]
        
        plans = await billing_service.list_plans(active_only=True)
        
        assert len(plans) == 1
        assert plans[0].id == sample_plan.id
        mock_billing_repo.list_plans.assert_called_once_with(active_only=True)

    @pytest.mark.asyncio
    async def test_update_plan(
        self, billing_service: BillingService, mock_billing_repo: MagicMock,
        mock_stripe_service: MagicMock, sample_plan: Plan
    ):
        """Test updating a plan."""
        mock_billing_repo.get_plan.return_value = sample_plan
        
        update = PlanUpdate(
            name="Pro Updated",
            price_monthly=Decimal("39.00"),
            features={"rag": True, "analytics": True, "api_access": True, "priority_support": True},
        )
        
        # Create new price in Stripe
        mock_stripe_service.create_price.return_value = "price_pro_updated"
        
        updated = Plan(
            **sample_plan.model_dump(),
            name="Pro Updated",
            price_monthly=Decimal("39.00"),
            features={"rag": True, "analytics": True, "api_access": True, "priority_support": True},
            stripe_price_id_monthly="price_pro_updated",
        )
        mock_billing_repo.update_plan.return_value = updated
        
        plan = await billing_service.update_plan(sample_plan.id, update)
        
        assert plan.name == "Pro Updated"
        assert plan.price_monthly == Decimal("39.00")
        assert plan.stripe_price_id_monthly == "price_pro_updated"
        mock_stripe_service.create_price.assert_called_once()

    # --- Subscription Tests ---

    @pytest.mark.asyncio
    async def test_create_subscription_success(
        self, billing_service: BillingService, mock_billing_repo: MagicMock,
        mock_stripe_service: MagicMock, sample_workspace: Workspace, sample_plan: Plan
    ):
        """Test successful subscription creation."""
        mock_billing_repo.get_plan.return_value = sample_plan
        mock_billing_repo.get_workspace_subscription.return_value = None  # No existing subscription
        
        mock_stripe_service.create_checkout_session.return_value = {
            "session_id": "cs_test123",
            "url": "https://checkout.stripe.com/pay/cs_test123",
        }
        
        request = SubscriptionCreateSchema(
            workspace_id=sample_workspace.id,
            plan_id=sample_plan.id,
            interval="month",
            trial_days=14,
        )
        
        subscription = await billing_service.create_subscription(request)
        
        assert subscription.workspace_id == sample_workspace.id
        assert subscription.plan_id == sample_plan.id
        assert subscription.status == "trialing"
        assert subscription.trial_end is not None
        mock_stripe_service.create_checkout_session.assert_called_once()
        mock_billing_repo.create_subscription.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_subscription_existing_active(
        self, billing_service: BillingService, mock_billing_repo: MagicMock,
        sample_workspace: Workspace, sample_plan: Plan, sample_subscription: Subscription
    ):
        """Test subscription creation fails when active subscription exists."""
        mock_billing_repo.get_plan.return_value = sample_plan
        mock_billing_repo.get_workspace_subscription.return_value = sample_subscription
        
        request = SubscriptionCreateSchema(
            workspace_id=sample_workspace.id,
            plan_id=sample_plan.id,
        )
        
        with pytest.raises(ValueError, match="Workspace already has an active subscription"):
            await billing_service.create_subscription(request)

    @pytest.mark.asyncio
    async def test_get_subscription(
        self, billing_service: BillingService, mock_billing_repo: MagicMock,
        sample_subscription: Subscription
    ):
        """Test getting subscription by ID."""
        mock_billing_repo.get_subscription.return_value = sample_subscription
        
        subscription = await billing_service.get_subscription(sample_subscription.id)
        
        assert subscription.id == sample_subscription.id
        assert subscription.status == "active"
        mock_billing_repo.get_subscription.assert_called_once_with(sample_subscription.id)

    @pytest.mark.asyncio
    async def test_get_workspace_subscription(
        self, billing_service: BillingService, mock_billing_repo: MagicMock,
        sample_workspace: Workspace, sample_subscription: Subscription
    ):
        """Test getting workspace's current subscription."""
        mock_billing_repo.get_workspace_subscription.return_value = sample_subscription
        
        subscription = await billing_service.get_workspace_subscription(sample_workspace.id)
        
        assert subscription.id == sample_subscription.id
        mock_billing_repo.get_workspace_subscription.assert_called_once_with(sample_workspace.id)

    @pytest.mark.asyncio
    async def test_cancel_subscription(
        self, billing_service: BillingService, mock_billing_repo: MagicMock,
        mock_stripe_service: MagicMock, sample_subscription: Subscription
    ):
        """Test canceling a subscription."""
        mock_billing_repo.get_subscription.return_value = sample_subscription
        mock_stripe_service.cancel_subscription.return_value = {"status": "canceled"}
        
        updated = Subscription(
            **sample_subscription.model_dump(),
            status="canceled",
            cancel_at_period_end=True,
        )
        mock_billing_repo.update_subscription.return_value = updated
        
        result = await billing_service.cancel_subscription(
            sample_subscription.id, at_period_end=True
        )
        
        assert result == {"message": "Subscription canceled"}
        assert sample_subscription.cancel_at_period_end is True
        mock_stripe_service.cancel_subscription.assert_called_once_with(
            sample_subscription.stripe_subscription_id, at_period_end=True
        )

    @pytest.mark.asyncio
    async def test_cancel_subscription_immediately(
        self, billing_service: BillingService, mock_billing_repo: MagicMock,
        mock_stripe_service: MagicMock, sample_subscription: Subscription
    ):
        """Test immediate subscription cancellation."""
        mock_billing_repo.get_subscription.return_value = sample_subscription
        mock_stripe_service.cancel_subscription.return_value = {"status": "canceled"}
        
        updated = Subscription(
            **sample_subscription.model_dump(),
            status="canceled",
            current_period_end=datetime.utcnow(),
        )
        mock_billing_repo.update_subscription.return_value = updated
        
        result = await billing_service.cancel_subscription(
            sample_subscription.id, at_period_end=False
        )
        
        assert result == {"message": "Subscription canceled immediately"}
        mock_stripe_service.cancel_subscription.assert_called_once_with(
            sample_subscription.stripe_subscription_id, at_period_end=False
        )

    @pytest.mark.asyncio
    async def test_update_subscription_plan(
        self, billing_service: BillingService, mock_billing_repo: MagicMock,
        mock_stripe_service: MagicMock, sample_subscription: Subscription, sample_plan: Plan
    ):
        """Test upgrading/downgrading subscription plan."""
        new_plan = Plan(
            **sample_plan.model_dump(),
            id=uuid4(),
            name="Enterprise",
            price_monthly=Decimal("99.00"),
            stripe_price_id_monthly="price_ent_monthly",
        )
        
        mock_billing_repo.get_subscription.return_value = sample_subscription
        mock_billing_repo.get_plan.return_value = new_plan
        mock_stripe_service.get_subscription.return_value = {
            "id": sample_subscription.stripe_subscription_id,
            "items": {"data": [{"id": "si_test", "price": {"id": sample_plan.stripe_price_id_monthly}}]},
        }
        
        update = SubscriptionUpdate(plan_id=new_plan.id, prorate=True)
        updated = Subscription(
            **sample_subscription.model_dump(),
            plan_id=new_plan.id,
        )
        mock_billing_repo.update_subscription.return_value = updated
        
        subscription = await billing_service.update_subscription(
            sample_subscription.id, update
        )
        
        assert subscription.plan_id == new_plan.id
        mock_stripe_service.get_subscription.assert_called_once()

    @pytest.mark.asyncio
    async def test_resume_subscription(
        self, billing_service: BillingService, mock_billing_repo: MagicMock,
        mock_stripe_service: MagicMock, sample_subscription: Subscription
    ):
        """Test resuming a canceled subscription."""
        sample_subscription.status = "canceled"
        sample_subscription.cancel_at_period_end = True
        
        mock_billing_repo.get_subscription.return_value = sample_subscription
        mock_stripe_service.get_subscription.return_value = {
            "id": sample_subscription.stripe_subscription_id,
            "cancel_at_period_end": True,
        }
        
        updated = Subscription(
            **sample_subscription.model_dump(),
            status="active",
            cancel_at_period_end=False,
        )
        mock_billing_repo.update_subscription.return_value = updated
        
        result = await billing_service.resume_subscription(sample_subscription.id)
        
        assert result == {"message": "Subscription resumed"}
        assert sample_subscription.cancel_at_period_end is False
        assert sample_subscription.status == "active"

    # --- Checkout & Portal Sessions ---

    @pytest.mark.asyncio
    async def test_create_checkout_session(
        self, billing_service: BillingService, mock_stripe_service: MagicMock,
        sample_workspace: Workspace, sample_plan: Plan
    ):
        """Test creating a Stripe checkout session."""
        mock_stripe_service.create_checkout_session.return_value = {
            "session_id": "cs_test123",
            "url": "https://checkout.stripe.com/pay/cs_test123",
        }
        
        request = CheckoutSessionRequest(
            workspace_id=sample_workspace.id,
            plan_id=sample_plan.id,
            interval="month",
            success_url="https://app.example.com/success",
            cancel_url="https://app.example.com/cancel",
        )
        
        session = await billing_service.create_checkout_session(request)
        
        assert session.session_id == "cs_test123"
        assert session.url == "https://checkout.stripe.com/pay/cs_test123"
        mock_stripe_service.create_checkout_session.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_portal_session(
        self, billing_service: BillingService, mock_stripe_service: MagicMock,
        sample_workspace: Workspace
    ):
        """Test creating a Stripe billing portal session."""
        mock_stripe_service.create_portal_session.return_value = {
            "url": "https://billing.stripe.com/p/session/test123",
        }
        
        request = PortalSessionRequest(
            workspace_id=sample_workspace.id,
            return_url="https://app.example.com/billing",
        )
        
        session = await billing_service.create_portal_session(request)
        
        assert session.url == "https://billing.stripe.com/p/session/test123"
        mock_stripe_service.create_portal_session.assert_called_once()

    # --- Webhook Handling Tests ---

    @pytest.mark.asyncio
    async def test_handle_webhook_subscription_created(
        self, billing_service: BillingService, mock_billing_repo: MagicMock,
        mock_stripe_service: MagicMock, sample_workspace: Workspace, sample_plan: Plan
    ):
        """Test handling subscription.created webhook."""
        from stripe import Event
        
        event_data = {
            "id": "evt_test123",
            "type": "customer.subscription.created",
            "data": {
                "object": {
                    "id": "sub_new123",
                    "customer": sample_workspace.stripe_customer_id,
                    "status": "active",
                    "current_period_start": int(datetime.utcnow().timestamp()),
                    "current_period_end": int((datetime.utcnow() + timedelta(days=30)).timestamp()),
                    "cancel_at_period_end": False,
                    "items": {"data": [{"price": {"id": sample_plan.stripe_price_id_monthly}}]},
                }
            },
        }
        
        mock_stripe_service.construct_webhook_event.return_value = Event.construct_from(event_data, "sk_test")
        mock_billing_repo.get_workspace_subscription.return_value = None
        mock_billing_repo.get_plan_by_stripe_price.return_value = sample_plan
        
        created = Subscription(
            id=uuid4(),
            workspace_id=sample_workspace.id,
            plan_id=sample_plan.id,
            status="active",
            stripe_subscription_id="sub_new123",
            stripe_customer_id=sample_workspace.stripe_customer_id,
            current_period_start=datetime.utcnow(),
            current_period_end=datetime.utcnow() + timedelta(days=30),
        )
        mock_billing_repo.create_subscription.return_value = created
        
        result = await billing_service.handle_webhook(
            payload=b"{}", sig_header="sig_test"
        )
        
        assert result == {"received": True}
        mock_billing_repo.create_subscription.assert_called_once()
        mock_billing_repo.create_billing_event.assert_called_once()

    @pytest.mark.asyncio
    async def test_handle_webhook_subscription_updated(
        self, billing_service: BillingService, mock_billing_repo: MagicMock,
        mock_stripe_service: MagicMock, sample_subscription: Subscription
    ):
        """Test handling subscription.updated webhook."""
        from stripe import Event
        
        event_data = {
            "id": "evt_test456",
            "type": "customer.subscription.updated",
            "data": {
                "object": {
                    "id": sample_subscription.stripe_subscription_id,
                    "status": "past_due",
                    "current_period_start": int(datetime.utcnow().timestamp()),
                    "current_period_end": int((datetime.utcnow() + timedelta(days=30)).timestamp()),
                    "cancel_at_period_end": False,
                }
            },
        }
        
        mock_stripe_service.construct_webhook_event.return_value = Event.construct_from(event_data, "sk_test")
        mock_billing_repo.get_subscription_by_stripe_id.return_value = sample_subscription
        
        updated = Subscription(
            **sample_subscription.model_dump(),
            status="past_due",
        )
        mock_billing_repo.update_subscription.return_value = updated
        
        result = await billing_service.handle_webhook(
            payload=b"{}", sig_header="sig_test"
        )
        
        assert result == {"received": True}
        mock_billing_repo.update_subscription.assert_called_once()

    @pytest.mark.asyncio
    async def test_handle_webhook_subscription_deleted(
        self, billing_service: BillingService, mock_billing_repo: MagicMock,
        mock_stripe_service: MagicMock, sample_subscription: Subscription
    ):
        """Test handling subscription.deleted webhook."""
        from stripe import Event
        
        event_data = {
            "id": "evt_test789",
            "type": "customer.subscription.deleted",
            "data": {
                "object": {
                    "id": sample_subscription.stripe_subscription_id,
                }
            },
        }
        
        mock_stripe_service.construct_webhook_event.return_value = Event.construct_from(event_data, "sk_test")
        mock_billing_repo.get_subscription_by_stripe_id.return_value = sample_subscription
        
        updated = Subscription(
            **sample_subscription.model_dump(),
            status="canceled",
        )
        mock_billing_repo.update_subscription.return_value = updated
        
        result = await billing_service.handle_webhook(
            payload=b"{}", sig_header="sig_test"
        )
        
        assert result == {"received": True}
        mock_billing_repo.update_subscription.assert_called_once()

    @pytest.mark.asyncio
    async def test_handle_webhook_invalid_signature(
        self, billing_service: BillingService, mock_stripe_service: MagicMock
    ):
        """Test handling webhook with invalid signature."""
        from stripe import SignatureVerificationError
        
        mock_stripe_service.construct_webhook_event.side_effect = SignatureVerificationError(
            "Invalid signature", "sig_test"
        )
        
        with pytest.raises(SignatureVerificationError):
            await billing_service.handle_webhook(
                payload=b"{}", sig_header="invalid_sig"
            )

    # --- Invoice Tests ---

    @pytest.mark.asyncio
    async def test_list_invoices(
        self, billing_service: BillingService, mock_stripe_service: MagicMock,
        sample_workspace: Workspace
    ):
        """Test listing invoices for a workspace."""
        mock_stripe_service.list_invoices = AsyncMock(return_value=[
            {
                "id": "in_test1",
                "amount_paid": 2900,
                "currency": "usd",
                "status": "paid",
                "created": int(datetime.utcnow().timestamp()),
                "hosted_invoice_url": "https://invoice.stripe.com/test1",
                "invoice_pdf": "https://invoice.stripe.com/test1/pdf",
            },
            {
                "id": "in_test2",
                "amount_paid": 2900,
                "currency": "usd",
                "status": "paid",
                "created": int((datetime.utcnow() - timedelta(days=30)).timestamp()),
                "hosted_invoice_url": "https://invoice.stripe.com/test2",
                "invoice_pdf": "https://invoice.stripe.com/test2/pdf",
            },
        ])
        
        invoices = await billing_service.list_invoices(sample_workspace.id)
        
        assert len(invoices) == 2
        assert all(isinstance(inv, InvoiceResponse) for inv in invoices)
        assert invoices[0].amount_paid == 29.00

    # --- Proration Tests ---

    def test_calculate_proration(
        self, billing_service: BillingService, sample_plan: Plan
    ):
        """Test proration calculation."""
        new_plan = Plan(
            **sample_plan.model_dump(),
            id=uuid4(),
            price_monthly=Decimal("99.00"),
        )
        
        # 15 days into a 30-day month, upgrading from $29 to $99
        current_period_start = datetime.utcnow() - timedelta(days=15)
        current_period_end = datetime.utcnow() + timedelta(days=15)
        
        proration = billing_service.calculate_proration(
            current_plan=sample_plan,
            new_plan=new_plan,
            current_period_start=current_period_start,
            current_period_end=current_period_end,
            subscription_interval="month",
        )
        
        # Should credit unused portion of old plan and charge for new plan
        assert proration["credit_amount"] > 0
        assert proration["charge_amount"] > 0
        assert proration["net_amount"] == proration["charge_amount"] - proration["credit_amount"]


# Property-based tests
from hypothesis import given, strategies as st, assume
from decimal import Decimal

class TestBillingServicePropertyBased:
    """Property-based tests for BillingService."""

    @given(
        price_monthly=st.decimals(min_value=0, max_value=10000, places=2),
        price_yearly=st.decimals(min_value=0, max_value=100000, places=2),
    )
    @pytest.mark.asyncio
    async def test_create_plan_valid_prices(
        self, price_monthly: Decimal, price_yearly: Decimal,
        billing_service: BillingService, mock_billing_repo: MagicMock,
        mock_stripe_service: MagicMock
    ):
        """Test plan creation with various valid prices."""
        assume(price_monthly >= 0)
        assume(price_yearly >= 0)
        
        plan_data = PlanCreateSchema(
            name="Test Plan",
            price_monthly=price_monthly,
            price_yearly=price_yearly,
            max_workspaces=1,
            max_members_per_workspace=1,
            max_projects_per_workspace=1,
            max_api_calls_per_month=1000,
            max_storage_gb=1,
        )
        
        mock_stripe_service.create_product.return_value = "prod_test"
        mock_stripe_service.create_price.side_effect = ["price_m", "price_y"]
        
        created = Plan(
            id=uuid4(), **plan_data.model_dump(),
            stripe_product_id="prod_test", stripe_price_id_monthly="price_m",
            stripe_price_id_yearly="price_y", is_active=True,
        )
        mock_billing_repo.create_plan.return_value = created
        
        plan = await billing_service.create_plan(plan_data)
        
        assert plan.price_monthly == price_monthly
        assert plan.price_yearly == price_yearly

    @given(
        days_into_period=st.integers(min_value=0, max_value=30),
        old_price=st.decimals(min_value=1, max_value=1000, places=2),
        new_price=st.decimals(min_value=1, max_value=1000, places=2),
    )
    def test_proration_calculation_valid(
        self, days_into_period: int, old_price: Decimal, new_price: Decimal,
        billing_service: BillingService
    ):
        """Test proration calculation with various inputs."""
        old_plan = Plan(id=uuid4(), name="Old", price_monthly=old_price, price_yearly=old_price*10,
                       max_workspaces=1, max_members_per_workspace=1, max_projects_per_workspace=1,
                       max_api_calls_per_month=1000, max_storage_gb=1, features={}, is_active=True)
        new_plan = Plan(id=uuid4(), name="New", price_monthly=new_price, price_yearly=new_price*10,
                       max_workspaces=1, max_members_per_workspace=1, max_projects_per_workspace=1,
                       max_api_calls_per_month=1000, max_storage_gb=1, features={}, is_active=True)
        
        current_period_start = datetime.utcnow() - timedelta(days=days_into_period)
        current_period_end = current_period_start + timedelta(days=30)
        
        proration = billing_service.calculate_proration(
            current_plan=old_plan, new_plan=new_plan,
            current_period_start=current_period_start,
            current_period_end=current_period_end,
            subscription_interval="month",
        )
        
        # Net amount should be proportional to price difference and remaining time
        remaining_days = 30 - days_into_period
        expected_daily_old = old_price / 30
        expected_daily_new = new_price / 30
        expected_credit = expected_daily_old * remaining_days
        expected_charge = expected_daily_new * remaining_days
        expected_net = expected_charge - expected_credit
        
        assert proration["credit_amount"] == pytest.approx(expected_credit, rel=0.01)
        assert proration["charge_amount"] == pytest.approx(expected_charge, rel=0.01)
        assert proration["net_amount"] == pytest.approx(expected_net, rel=0.01)