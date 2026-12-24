"""
Integration tests for billing flows.

Tests cover:
- Plan listing and selection
- Subscription creation and management
- Checkout session creation
- Webhook handling
- Invoice retrieval
- Proration calculations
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
from app.models.billing import Plan, Subscription, BillingEvent


class TestBillingFlowIntegration:
    """Integration tests for billing flows with real database and mocked Stripe."""

    @pytest.fixture
    async def billing_setup(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Set up test user, workspace, and plans."""
        # Create user
        user = User(
            email="billing@test.com",
            hashed_password=get_password_hash("password123"),
            full_name="Billing Test User",
            is_active=True,
        )
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)

        # Create workspace
        workspace = Workspace(name="Billing Workspace", owner_id=user.id)
        db_session.add(workspace)
        await db_session.commit()
        await db_session.refresh(workspace)

        member = WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner")
        db_session.add(member)

        # Create plans
        free_plan = Plan(
            name="Free",
            description="Free tier",
            price_monthly=Decimal("0"),
            price_yearly=Decimal("0"),
            max_workspaces=1,
            max_members_per_workspace=5,
            max_projects_per_workspace=3,
            max_api_calls_per_month=1000,
            max_storage_gb=1,
            features={"rag": False, "analytics": False, "api_access": False},
            is_active=True,
            sort_order=0,
        )
        pro_plan = Plan(
            name="Pro",
            description="Professional plan",
            price_monthly=Decimal("29"),
            price_yearly=Decimal("290"),
            max_workspaces=10,
            max_members_per_workspace=50,
            max_projects_per_workspace=100,
            max_api_calls_per_month=100000,
            max_storage_gb=10,
            features={"rag": True, "analytics": True, "api_access": True},
            is_active=True,
            is_popular=True,
            sort_order=1,
        )
        enterprise_plan = Plan(
            name="Enterprise",
            description="Enterprise plan",
            price_monthly=Decimal("99"),
            price_yearly=Decimal("990"),
            max_workspaces=50,
            max_members_per_workspace=200,
            max_projects_per_workspace=500,
            max_api_calls_per_month=1000000,
            max_storage_gb=100,
            features={"rag": True, "analytics": True, "api_access": True, "priority_support": True, "sso": True},
            is_active=True,
            sort_order=2,
        )
        db_session.add_all([free_plan, pro_plan, enterprise_plan])
        await db_session.commit()

        # Login
        login_response = await client.post(
            "/api/v1/auth/login",
            data={"username": user.email, "password": "password123"}
        )
        token = {"Authorization": f"Bearer {login_response.json()['access_token']}"}

        return {
            "user_id": user.id,
            "workspace_id": workspace.id,
            "free_plan_id": free_plan.id,
            "pro_plan_id": pro_plan.id,
            "enterprise_plan_id": enterprise_plan.id,
            "token": token,
        }

    @pytest.mark.asyncio
    async def test_list_plans(
        self, client: AsyncClient, billing_setup: dict
    ):
        """Test listing available plans."""
        response = await client.get("/api/v1/billing/plans", headers=billing_setup["token"])
        
        assert response.status_code == 200
        plans = response.json()
        assert len(plans) == 3
        plan_names = {p["name"] for p in plans}
        assert plan_names == {"Free", "Pro", "Enterprise"}

    @pytest.mark.asyncio
    async def test_create_subscription_checkout(
        self, client: AsyncClient, billing_setup: dict
    ):
        """Test creating a Stripe checkout session for subscription."""
        with patch("app.services.stripe_service.StripeService.create_checkout_session") as mock_checkout:
            mock_checkout.return_value = {
                "session_id": "cs_test123",
                "url": "https://checkout.stripe.com/pay/cs_test123",
            }
            
            response = await client.post(
                f"/api/v1/billing/checkout",
                json={
                    "workspace_id": billing_setup["workspace_id"],
                    "plan_id": billing_setup["pro_plan_id"],
                    "interval": "month",
                    "success_url": "https://app.example.com/success",
                    "cancel_url": "https://app.example.com/cancel",
                },
                headers=billing_setup["token"]
            )
        
        assert response.status_code == 200
        data = response.json()
        assert "session_id" in data
        assert "url" in data
        assert data["url"].startswith("https://checkout.stripe.com")

    @pytest.mark.asyncio
    async def test_create_subscription_checkout_invalid_plan(
        self, client: AsyncClient, billing_setup: dict
    ):
        """Test checkout fails for non-existent plan."""
        response = await client.post(
            f"/api/v1/billing/checkout",
            json={
                "workspace_id": billing_setup["workspace_id"],
                "plan_id": str(uuid4()),  # Non-existent
                "interval": "month",
            },
            headers=billing_setup["token"]
        )
        
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_create_billing_portal_session(
        self, client: AsyncClient, billing_setup: dict
    ):
        """Test creating a Stripe billing portal session."""
        with patch("app.services.stripe_service.StripeService.create_portal_session") as mock_portal:
            mock_portal.return_value = {
                "url": "https://billing.stripe.com/p/session/test123",
            }
            
            response = await client.post(
                f"/api/v1/billing/portal",
                json={
                    "workspace_id": billing_setup["workspace_id"],
                    "return_url": "https://app.example.com/billing",
                },
                headers=billing_setup["token"]
            )
        
        assert response.status_code == 200
        data = response.json()
        assert "url" in data
        assert data["url"].startswith("https://billing.stripe.com")

    @pytest.mark.asyncio
    async def test_get_workspace_subscription(
        self, client: AsyncClient, db_session: AsyncSession, billing_setup: dict
    ):
        """Test retrieving workspace subscription."""
        # No subscription initially
        response = await client.get(
            f"/api/v1/workspaces/{billing_setup['workspace_id']}/subscription",
            headers=billing_setup["token"]
        )
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_list_invoices(
        self, client: AsyncClient, billing_setup: dict
    ):
        """Test listing invoices for workspace."""
        with patch("app.services.stripe_service.StripeService.list_invoices") as mock_invoices:
            mock_invoices.return_value = [
                {
                    "id": "in_1",
                    "amount_paid": 2900,
                    "currency": "usd",
                    "status": "paid",
                    "created": int(datetime.utcnow().timestamp()),
                    "hosted_invoice_url": "https://invoice.stripe.com/1",
                    "invoice_pdf": "https://invoice.stripe.com/1/pdf",
                },
                {
                    "id": "in_2",
                    "amount_paid": 2900,
                    "currency": "usd",
                    "status": "paid",
                    "created": int((datetime.utcnow() - timedelta(days=30)).timestamp()),
                    "hosted_invoice_url": "https://invoice.stripe.com/2",
                    "invoice_pdf": "https://invoice.stripe.com/2/pdf",
                },
            ]
            
            response = await client.get(
                f"/api/v1/workspaces/{billing_setup['workspace_id']}/invoices",
                headers=billing_setup["token"]
            )
        
        assert response.status_code == 200
        invoices = response.json()
        assert len(invoices) == 2
        assert invoices[0]["amount_paid"] == 29.00

    @pytest.mark.asyncio
    async def test_subscription_cancel_at_period_end(
        self, client: AsyncClient, db_session: AsyncSession, billing_setup: dict
    ):
        """Test canceling subscription at period end."""
        # Create active subscription
        pro_plan = await db_session.get(Plan, billing_setup["pro_plan_id"])
        subscription = Subscription(
            workspace_id=billing_setup["workspace_id"],
            plan_id=pro_plan.id,
            status="active",
            stripe_subscription_id="sub_test123",
            stripe_customer_id="cus_test123",
            current_period_start=datetime.utcnow(),
            current_period_end=datetime.utcnow() + timedelta(days=30),
            cancel_at_period_end=False,
        )
        db_session.add(subscription)
        await db_session.commit()
        await db_session.refresh(subscription)

        with patch("app.services.stripe_service.StripeService.cancel_subscription") as mock_cancel:
            mock_cancel.return_value = {"status": "canceled"}
            
            response = await client.post(
                f"/api/v1/billing/subscriptions/{subscription.id}/cancel",
                json={"at_period_end": True},
                headers=billing_setup["token"]
            )
        
        assert response.status_code == 200
        data = response.json()
        assert "canceled" in data["message"].lower()

    @pytest.mark.asyncio
    async def test_subscription_cancel_immediately(
        self, client: AsyncClient, db_session: AsyncSession, billing_setup: dict
    ):
        """Test immediate subscription cancellation."""
        pro_plan = await db_session.get(Plan, billing_setup["pro_plan_id"])
        subscription = Subscription(
            workspace_id=billing_setup["workspace_id"],
            plan_id=pro_plan.id,
            status="active",
            stripe_subscription_id="sub_test456",
            stripe_customer_id="cus_test123",
            current_period_start=datetime.utcnow(),
            current_period_end=datetime.utcnow() + timedelta(days=30),
            cancel_at_period_end=False,
        )
        db_session.add(subscription)
        await db_session.commit()
        await db_session.refresh(subscription)

        with patch("app.services.stripe_service.StripeService.cancel_subscription") as mock_cancel:
            mock_cancel.return_value = {"status": "canceled"}
            
            response = await client.post(
                f"/api/v1/billing/subscriptions/{subscription.id}/cancel",
                json={"at_period_end": False},
                headers=billing_setup["token"]
            )
        
        assert response.status_code == 200
        data = response.json()
        assert "immediately" in data["message"].lower()

    @pytest.mark.asyncio
    async def test_upgrade_subscription(
        self, client: AsyncClient, db_session: AsyncSession, billing_setup: dict
    ):
        """Test upgrading subscription plan."""
        # Create subscription on Free plan
        free_plan = await db_session.get(Plan, billing_setup["free_plan_id"])
        pro_plan = await db_session.get(Plan, billing_setup["pro_plan_id"])
        
        subscription = Subscription(
            workspace_id=billing_setup["workspace_id"],
            plan_id=free_plan.id,
            status="active",
            stripe_subscription_id="sub_free123",
            stripe_customer_id="cus_test123",
            current_period_start=datetime.utcnow(),
            current_period_end=datetime.utcnow() + timedelta(days=30),
        )
        db_session.add(subscription)
        await db_session.commit()
        await db_session.refresh(subscription)

        with patch("app.services.stripe_service.StripeService.get_subscription") as mock_get:
            mock_get.return_value = {
                "id": subscription.stripe_subscription_id,
                "items": {"data": [{"id": "si_test", "price": {"id": "price_free"}}]},
            }
            
            response = await client.patch(
                f"/api/v1/billing/subscriptions/{subscription.id}",
                json={"plan_id": str(pro_plan.id), "prorate": True},
                headers=billing_setup["token"]
            )
        
        assert response.status_code == 200
        data = response.json()
        assert data["plan_id"] == str(pro_plan.id)

    @pytest.mark.asyncio
    async def test_downgrade_subscription(
        self, client: AsyncClient, db_session: AsyncSession, billing_setup: dict
    ):
        """Test downgrading subscription plan."""
        pro_plan = await db_session.get(Plan, billing_setup["pro_plan_id"])
        free_plan = await db_session.get(Plan, billing_setup["free_plan_id"])
        
        subscription = Subscription(
            workspace_id=billing_setup["workspace_id"],
            plan_id=pro_plan.id,
            status="active",
            stripe_subscription_id="sub_pro123",
            stripe_customer_id="cus_test123",
            current_period_start=datetime.utcnow(),
            current_period_end=datetime.utcnow() + timedelta(days=30),
        )
        db_session.add(subscription)
        await db_session.commit()
        await db_session.refresh(subscription)

        with patch("app.services.stripe_service.StripeService.get_subscription") as mock_get:
            mock_get.return_value = {
                "id": subscription.stripe_subscription_id,
                "items": {"data": [{"id": "si_test", "price": {"id": "price_pro"}}]},
            }
            
            response = await client.patch(
                f"/api/v1/billing/subscriptions/{subscription.id}",
                json={"plan_id": str(free_plan.id), "prorate": True},
                headers=billing_setup["token"]
            )
        
        assert response.status_code == 200
        data = response.json()
        assert data["plan_id"] == str(free_plan.id)

    @pytest.mark.asyncio
    async def test_webhook_subscription_created(
        self, client: AsyncClient, db_session: AsyncSession, billing_setup: dict
    ):
        """Test handling subscription.created webhook."""
        from stripe import Event
        
        pro_plan = await db_session.get(Plan, billing_setup["pro_plan_id"])
        
        event_data = {
            "id": "evt_test123",
            "type": "customer.subscription.created",
            "data": {
                "object": {
                    "id": "sub_new123",
                    "customer": "cus_test123",
                    "status": "active",
                    "current_period_start": int(datetime.utcnow().timestamp()),
                    "current_period_end": int((datetime.utcnow() + timedelta(days=30)).timestamp()),
                    "cancel_at_period_end": False,
                    "items": {"data": [{"price": {"id": pro_plan.stripe_price_id_monthly}}]},
                }
            },
        }
        
        with patch("app.services.stripe_service.StripeService.construct_webhook_event") as mock_construct:
            mock_construct.return_value = Event.construct_from(event_data, "sk_test")
            
            response = await client.post(
                "/api/v1/billing/webhook",
                content=b"{}",
                headers={"stripe-signature": "sig_test"}
            )
        
        assert response.status_code == 200
        assert response.json() == {"received": True}

    @pytest.mark.asyncio
    async def test_webhook_subscription_updated(
        self, client: AsyncClient, db_session: AsyncSession, billing_setup: dict
    ):
        """Test handling subscription.updated webhook."""
        from stripe import Event
        
        pro_plan = await db_session.get(Plan, billing_setup["pro_plan_id"])
        subscription = Subscription(
            workspace_id=billing_setup["workspace_id"],
            plan_id=pro_plan.id,
            status="active",
            stripe_subscription_id="sub_existing123",
            stripe_customer_id="cus_test123",
            current_period_start=datetime.utcnow(),
            current_period_end=datetime.utcnow() + timedelta(days=30),
        )
        db_session.add(subscription)
        await db_session.commit()

        event_data = {
            "id": "evt_test456",
            "type": "customer.subscription.updated",
            "data": {
                "object": {
                    "id": "sub_existing123",
                    "status": "past_due",
                    "current_period_start": int(datetime.utcnow().timestamp()),
                    "current_period_end": int((datetime.utcnow() + timedelta(days=30)).timestamp()),
                }
            },
        }
        
        with patch("app.services.stripe_service.StripeService.construct_webhook_event") as mock_construct:
            mock_construct.return_value = Event.construct_from(event_data, "sk_test")
            
            response = await client.post(
                "/api/v1/billing/webhook",
                content=b"{}",
                headers={"stripe-signature": "sig_test"}
            )
        
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_webhook_subscription_deleted(
        self, client: AsyncClient, db_session: AsyncSession, billing_setup: dict
    ):
        """Test handling subscription.deleted webhook."""
        from stripe import Event
        
        subscription = Subscription(
            workspace_id=billing_setup["workspace_id"],
            plan_id=billing_setup["pro_plan_id"],
            status="active",
            stripe_subscription_id="sub_deleted123",
            stripe_customer_id="cus_test123",
            current_period_start=datetime.utcnow(),
            current_period_end=datetime.utcnow() + timedelta(days=30),
        )
        db_session.add(subscription)
        await db_session.commit()

        event_data = {
            "id": "evt_test789",
            "type": "customer.subscription.deleted",
            "data": {
                "object": {
                    "id": "sub_deleted123",
                }
            },
        }
        
        with patch("app.services.stripe_service.StripeService.construct_webhook_event") as mock_construct:
            mock_construct.return_value = Event.construct_from(event_data, "sk_test")
            
            response = await client.post(
                "/api/v1/billing/webhook",
                content=b"{}",
                headers={"stripe-signature": "sig_test"}
            )
        
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_webhook_invalid_signature(
        self, client: AsyncClient, billing_setup: dict
    ):
        """Test webhook with invalid signature."""
        from stripe import SignatureVerificationError
        
        with patch("app.services.stripe_service.StripeService.construct_webhook_event") as mock_construct:
            mock_construct.side_effect = SignatureVerificationError("Invalid signature", "sig_test")
            
            response = await client.post(
                "/api/v1/billing/webhook",
                content=b"{}",
                headers={"stripe-signature": "invalid"}
            )
        
        assert response.status_code == 400


class TestBillingPropertyBased:
    """Property-based tests for billing."""

    from hypothesis import given, strategies as st, assume
    from decimal import Decimal

    @given(
        price_monthly=st.decimals(min_value=0, max_value=10000, places=2),
        price_yearly=st.decimals(min_value=0, max_value=100000, places=2),
    )
    @pytest.mark.asyncio
    async def test_plan_creation_valid_prices(
        self, price_monthly: Decimal, price_yearly: Decimal,
        client: AsyncClient, db_session: AsyncSession
    ):
        """Test plan creation with various prices."""
        # Would require admin token - placeholder
        assume(True)