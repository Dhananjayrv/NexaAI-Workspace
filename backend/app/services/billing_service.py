"""
Billing service for NexaAI Workspace.

Handles Stripe integration, subscription management, invoices, and webhooks.
"""
from datetime import UTC, datetime
from typing import Optional
from uuid import UUID

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import NotFoundError, BillingError, ErrorCode
from app.models import (
    Plan,
    Subscription,
    SubscriptionCreate,
    SubscriptionUpdate,
    SubscriptionStatus,
    Invoice,
    BillingEvent,
    BillingEventType,
    PaymentProvider,
    Workspace,
    User,
)


class BillingService:
    """Billing and subscription management service."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self._stripe_client = None

    def _get_stripe_client(self):
        """Get Stripe client."""
        if self._stripe_client is None and settings.STRIPE_API_KEY:
            import stripe
            self._stripe_client = stripe
            stripe.api_key = settings.STRIPE_API_KEY
        return self._stripe_client

    # ============================================================
    # PLANS
    # ============================================================

    async def list_plans(self, pagination, interval: str | None = None) -> tuple[list[Plan], int]:
        """List available plans."""
        query = select(Plan).where(Plan.is_active == True, Plan.is_public == True)

        if interval:
            query = query.where(Plan.interval == interval)

        # Count
        count_result = await self.session.execute(
            select(func.count()).select_from(query.subquery())
        )
        count = count_result.scalar_one()

        # Paginate
        query = query.order_by(Plan.sort_order, Plan.price_cents)
        query = query.offset(pagination.offset).limit(pagination.limit)
        result = await self.session.execute(query)
        plans = list(result.scalars().all())

        return plans, count

    async def get_plan(self, plan_id: UUID) -> Plan | None:
        """Get plan by ID."""
        result = await self.session.execute(
            select(Plan).where(Plan.id == plan_id)
        )
        return result.scalar_one_or_none()

    # ============================================================
    # SUBSCRIPTIONS
    # ============================================================

    async def create_subscription(
        self, user: User, workspace: Workspace, subscription_in: SubscriptionCreate
    ) -> Subscription:
        """Create a new subscription."""
        plan = await self.get_plan(subscription_in.plan_id)
        if not plan:
            raise NotFoundError("Plan", subscription_in.plan_id)

        # Check if workspace already has active subscription
        existing = await self.get_current_subscription(workspace)
        if existing and existing.status in [SubscriptionStatus.ACTIVE, SubscriptionStatus.TRIALING]:
            raise BillingError(
                message="Workspace already has an active subscription",
                error_code=ErrorCode.CONFLICT,
            )

        # Create Stripe customer if needed
        stripe_customer_id = workspace.stripe_customer_id
        if not stripe_customer_id:
            stripe_customer_id = await self._create_stripe_customer(user, workspace)

        # Create Stripe subscription
        stripe_subscription = await self._create_stripe_subscription(
            stripe_customer_id, plan, subscription_in
        )

        # Create local subscription
        subscription = Subscription(
            workspace_id=workspace.id,
            plan_id=plan.id,
            user_id=user.id,
            status=SubscriptionStatus.INCOMPLETE,
            stripe_customer_id=stripe_customer_id,
            stripe_subscription_id=stripe_subscription.id,
            stripe_price_id=plan.stripe_price_id,
            payment_provider=PaymentProvider.STRIPE,
        )

        self.session.add(subscription)
        await self.session.commit()
        await self.session.refresh(subscription)

        # Log billing event
        await self._log_billing_event(
            workspace=workspace,
            event_type=BillingEventType.SUBSCRIPTION_CREATED,
            subscription=subscription,
            user=user,
            amount_usd=0,
        )

        return subscription

    async def list_subscriptions(
        self, workspace: Workspace, pagination, status: str | None = None
    ) -> tuple[list[Subscription], int]:
        """List workspace subscriptions."""
        query = select(Subscription).where(Subscription.workspace_id == workspace.id)

        if status:
            query = query.where(Subscription.status == status)

        # Count
        count_result = await self.session.execute(
            select(func.count()).select_from(query.subquery())
        )
        count = count_result.scalar_one()

        # Paginate
        query = query.order_by(Subscription.created_at.desc())
        query = query.offset(pagination.offset).limit(pagination.limit)
        result = await self.session.execute(query)
        subscriptions = list(result.scalars().all())

        return subscriptions, count

    async def get_current_subscription(self, workspace: Workspace) -> Subscription | None:
        """Get current active subscription for workspace."""
        result = await self.session.execute(
            select(Subscription)
            .where(Subscription.workspace_id == workspace.id)
            .where(Subscription.status.in_([
                SubscriptionStatus.ACTIVE,
                SubscriptionStatus.TRIALING,
                SubscriptionStatus.PAST_DUE,
            ]))
            .order_by(Subscription.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def get_subscription(self, subscription_id: UUID) -> Subscription | None:
        """Get subscription by ID."""
        result = await self.session.execute(
            select(Subscription).where(Subscription.id == subscription_id)
        )
        return result.scalar_one_or_none()

    async def update_subscription(
        self, subscription_id: UUID, subscription_in: SubscriptionUpdate
    ) -> Subscription | None:
        """Update subscription."""
        subscription = await self.get_subscription(subscription_id)
        if not subscription:
            return None

        update_data = subscription_in.model_dump(exclude_unset=True)

        if "plan_id" in update_data:
            # Change plan
            await self._change_subscription_plan(subscription, update_data["plan_id"])

        if "cancel_at_period_end" in update_data:
            subscription.cancel_at_period_end = update_data["cancel_at_period_end"]
            if update_data["cancel_at_period_end"]:
                await self._cancel_stripe_subscription(subscription)

        for field, value in update_data.items():
            if field not in ["plan_id", "cancel_at_period_end"]:
                setattr(subscription, field, value)

        self.session.add(subscription)
        await self.session.commit()
        await self.session.refresh(subscription)

        return subscription

    async def cancel_subscription(self, subscription_id: UUID, immediately: bool = False) -> Subscription | None:
        """Cancel subscription."""
        subscription = await self.get_subscription(subscription_id)
        if not subscription:
            return None

        if immediately:
            await self._cancel_stripe_subscription(subscription, immediately=True)
            subscription.status = SubscriptionStatus.CANCELED
            subscription.canceled_at = datetime.now(UTC)
        else:
            subscription.cancel_at_period_end = True
            await self._cancel_stripe_subscription(subscription)

        self.session.add(subscription)
        await self.session.commit()
        await self.session.refresh(subscription)

        await self._log_billing_event(
            workspace_id=subscription.workspace_id,
            event_type=BillingEventType.SUBSCRIPTION_CANCELED,
            subscription=subscription,
            amount_usd=0,
        )

        return subscription

    async def resume_subscription(self, subscription_id: UUID) -> Subscription | None:
        """Resume canceled subscription."""
        subscription = await self.get_subscription(subscription_id)
        if not subscription:
            return None

        subscription.cancel_at_period_end = False
        subscription.canceled_at = None
        subscription.status = SubscriptionStatus.ACTIVE

        # Resume in Stripe
        stripe = self._get_stripe_client()
        if stripe and subscription.stripe_subscription_id:
            stripe.Subscription.modify(
                subscription.stripe_subscription_id,
                cancel_at_period_end=False,
            )

        self.session.add(subscription)
        await self.session.commit()
        await self.session.refresh(subscription)

        return subscription

    # ============================================================
    # CHECKOUT & PORTAL
    # ============================================================

    async def create_checkout_session(
        self,
        user: User,
        workspace: Workspace,
        plan_id: UUID,
        success_url: str | None = None,
        cancel_url: str | None = None,
    ) -> dict:
        """Create Stripe checkout session."""
        plan = await self.get_plan(plan_id)
        if not plan:
            raise NotFoundError("Plan", plan_id)

        stripe = self._get_stripe_client()
        if not stripe:
            raise BillingError("Stripe not configured", error_code=ErrorCode.STRIPE_ERROR)

        # Get or create Stripe customer
        customer_id = workspace.stripe_customer_id
        if not customer_id:
            customer_id = await self._create_stripe_customer(user, workspace)

        session = stripe.checkout.Session.create(
            customer=customer_id,
            payment_method_types=["card"],
            line_items=[{
                "price": plan.stripe_price_id,
                "quantity": 1,
            }],
            mode="subscription",
            success_url=success_url or f"{settings.FRONTEND_HOST}/billing/success",
            cancel_url=cancel_url or f"{settings.FRONTEND_HOST}/billing/cancel",
            metadata={
                "workspace_id": str(workspace.id),
                "plan_id": str(plan_id),
                "user_id": str(user.id),
            },
        )

        return {"checkout_url": session.url, "session_id": session.id}

    async def create_portal_session(
        self,
        user: User,
        workspace: Workspace,
        return_url: str | None = None,
    ) -> dict:
        """Create Stripe billing portal session."""
        stripe = self._get_stripe_client()
        if not stripe:
            raise BillingError("Stripe not configured", error_code=ErrorCode.STRIPE_ERROR)

        customer_id = workspace.stripe_customer_id
        if not customer_id:
            raise BillingError("No Stripe customer found", error_code=ErrorCode.STRIPE_ERROR)

        portal_session = stripe.billing_portal.Session.create(
            customer=customer_id,
            return_url=return_url or f"{settings.FRONTEND_HOST}/billing",
        )

        return {"portal_url": portal_session.url}

    # ============================================================
    # INVOICES
    # ============================================================

    async def list_invoices(
        self, workspace: Workspace, pagination, status: str | None = None
    ) -> tuple[list[Invoice], int]:
        """List workspace invoices."""
        query = select(Invoice).where(Invoice.workspace_id == workspace.id)

        if status:
            query = query.where(Invoice.status == status)

        # Count
        count_result = await self.session.execute(
            select(func.count()).select_from(query.subquery())
        )
        count = count_result.scalar_one()

        # Paginate
        query = query.order_by(Invoice.created_at.desc())
        query = query.offset(pagination.offset).limit(pagination.limit)
        result = await self.session.execute(query)
        invoices = list(result.scalars().all())

        return invoices, count

    async def get_invoice(self, invoice_id: UUID) -> Invoice | None:
        """Get invoice by ID."""
        result = await self.session.execute(
            select(Invoice).where(Invoice.id == invoice_id)
        )
        return result.scalar_one_or_none()

    async def get_invoice_pdf(self, invoice_id: UUID) -> bytes | None:
        """Get invoice PDF from Stripe."""
        invoice = await self.get_invoice(invoice_id)
        if not invoice or not invoice.provider_invoice_id:
            return None

        stripe = self._get_stripe_client()
        if not stripe:
            return None

        try:
            stripe_invoice = stripe.Invoice.retrieve(invoice.provider_invoice_id)
            if stripe_invoice.invoice_pdf:
                import httpx
                async with httpx.AsyncClient() as client:
                    response = await client.get(stripe_invoice.invoice_pdf)
                    return response.content
        except Exception:
            pass

        return None

    # ============================================================
    # BILLING EVENTS
    # ============================================================

    async def list_events(
        self,
        workspace: Workspace,
        pagination,
        event_type: str | None = None,
        subscription_id: UUID | None = None,
    ) -> tuple[list[BillingEvent], int]:
        """List billing events."""
        query = select(BillingEvent).where(BillingEvent.workspace_id == workspace.id)

        if event_type:
            query = query.where(BillingEvent.event_type == event_type)
        if subscription_id:
            query = query.where(BillingEvent.subscription_id == subscription_id)

        # Count
        count_result = await self.session.execute(
            select(func.count()).select_from(query.subquery())
        )
        count = count_result.scalar_one()

        # Paginate
        query = query.order_by(BillingEvent.created_at.desc())
        query = query.offset(pagination.offset).limit(pagination.limit)
        result = await self.session.execute(query)
        events = list(result.scalars().all())

        return events, count

    # ============================================================
    # STRIPE WEBHOOK
    # ============================================================

    async def handle_stripe_webhook(self, payload: bytes, signature: str) -> None:
        """Handle Stripe webhook event."""
        stripe = self._get_stripe_client()
        if not stripe:
            raise BillingError("Stripe not configured", error_code=ErrorCode.STRIPE_ERROR)

        if not settings.STRIPE_WEBHOOK_SECRET:
            raise BillingError("Webhook secret not configured", error_code=ErrorCode.STRIPE_ERROR)

        try:
            event = stripe.Webhook.construct_event(
                payload, signature, settings.STRIPE_WEBHOOK_SECRET
            )
        except Exception as e:
            raise BillingError(f"Invalid webhook signature: {e}", error_code=ErrorCode.INVALID_WEBHOOK_SIGNATURE)

        # Process event
        await self._process_stripe_event(event)

    async def _process_stripe_event(self, event) -> None:
        """Process Stripe event."""
        event_type = event["type"]
        data = event["data"]["object"]

        # Map Stripe events to our billing events
        event_mapping = {
            "customer.subscription.created": BillingEventType.SUBSCRIPTION_CREATED,
            "customer.subscription.updated": BillingEventType.SUBSCRIPTION_UPDATED,
            "customer.subscription.deleted": BillingEventType.SUBSCRIPTION_CANCELED,
            "invoice.payment_succeeded": BillingEventType.PAYMENT_SUCCEEDED,
            "invoice.payment_failed": BillingEventType.PAYMENT_FAILED,
            "invoice.created": BillingEventType.INVOICE_CREATED,
        }

        if event_type not in event_mapping:
            return

        # Find workspace by customer ID
        customer_id = data.get("customer")
        if not customer_id:
            return

        result = await self.session.execute(
            select(Workspace).where(Workspace.stripe_customer_id == customer_id)
        )
        workspace = result.scalar_one_or_none()
        if not workspace:
            return

        # Find subscription
        subscription_id = data.get("subscription")
        subscription = None
        if subscription_id:
            result = await self.session.execute(
                select(Subscription).where(Subscription.stripe_subscription_id == subscription_id)
            )
            subscription = result.scalar_one_or_none()

        # Log billing event
        await self._log_billing_event(
            workspace=workspace,
            event_type=event_mapping[event_type],
            subscription=subscription,
            amount_usd=data.get("amount_paid", 0) / 100,
            provider_event_id=event["id"],
            metadata=data,
        )

        # Update subscription status if needed
        if subscription and event_type in ["customer.subscription.updated", "customer.subscription.deleted"]:
            await self._sync_subscription_from_stripe(subscription, data)

    # ============================================================
    # USAGE REPORT
    # ============================================================

    async def get_usage_report(
        self, workspace: Workspace, start_date: datetime, end_date: datetime
    ) -> dict:
        """Get usage report for billing period."""
        from app.models import UsageRecord, UsageType

        result = await self.session.execute(
            select(
                UsageRecord.usage_type,
                func.sum(UsageRecord.total_tokens).label("total_tokens"),
                func.sum(UsageRecord.cost_usd).label("total_cost"),
                func.count(UsageRecord.id).label("request_count"),
            )
            .where(
                UsageRecord.workspace_id == workspace.id,
                UsageRecord.created_at >= start_date,
                UsageRecord.created_at <= end_date,
            )
            .group_by(UsageRecord.usage_type)
        )

        usage_by_type = {}
        for row in result.mappings().all():
            usage_by_type[row["usage_type"]] = {
                "tokens": row["total_tokens"] or 0,
                "cost": float(row["total_cost"] or 0),
                "requests": row["request_count"] or 0,
            }

        return {
            "workspace_id": str(workspace.id),
            "period_start": start_date.isoformat(),
            "period_end": end_date.isoformat(),
            "usage_by_type": usage_by_type,
        }

    # ============================================================
    # HELPER METHODS
    # ============================================================

    async def _create_stripe_customer(self, user: User, workspace: Workspace) -> str:
        """Create Stripe customer."""
        stripe = self._get_stripe_client()
        if not stripe:
            raise BillingError("Stripe not configured", error_code=ErrorCode.STRIPE_ERROR)

        customer = stripe.Customer.create(
            email=user.email,
            name=user.full_name or user.email,
            metadata={
                "workspace_id": str(workspace.id),
                "user_id": str(user.id),
            },
        )

        workspace.stripe_customer_id = customer.id
        self.session.add(workspace)
        await self.session.commit()

        return customer.id

    async def _create_stripe_subscription(
        self, customer_id: str, plan: Plan, subscription_in: SubscriptionCreate
    ):
        """Create Stripe subscription."""
        stripe = self._get_stripe_client()
        if not stripe:
            raise BillingError("Stripe not configured", error_code=ErrorCode.STRIPE_ERROR)

        return stripe.Subscription.create(
            customer=customer_id,
            items=[{"price": plan.stripe_price_id}],
            trial_period_days=plan.trial_days if plan.trial_days > 0 else None,
            metadata={
                "workspace_id": str(subscription_in.workspace_id),
                "plan_id": str(plan.id),
            },
        )

    async def _cancel_stripe_subscription(
        self, subscription: Subscription, immediately: bool = False
    ) -> None:
        """Cancel Stripe subscription."""
        stripe = self._get_stripe_client()
        if not stripe or not subscription.stripe_subscription_id:
            return

        if immediately:
            stripe.Subscription.delete(subscription.stripe_subscription_id)
        else:
            stripe.Subscription.modify(
                subscription.stripe_subscription_id,
                cancel_at_period_end=True,
            )

    async def _change_subscription_plan(self, subscription: Subscription, new_plan_id: UUID) -> None:
        """Change subscription plan."""
        new_plan = await self.get_plan(new_plan_id)
        if not new_plan:
            raise NotFoundError("Plan", new_plan_id)

        stripe = self._get_stripe_client()
        if stripe and subscription.stripe_subscription_id:
            # Get current subscription from Stripe
            stripe_sub = stripe.Subscription.retrieve(subscription.stripe_subscription_id)

            # Update subscription items
            stripe.Subscription.modify(
                subscription.stripe_subscription_id,
                items=[{
                    "id": stripe_sub.items.data[0].id,
                    "price": new_plan.stripe_price_id,
                }],
                proration_behavior="create_prorations",
            )

        subscription.plan_id = new_plan.id
        subscription.stripe_price_id = new_plan.stripe_price_id

    async def _sync_subscription_from_stripe(self, subscription: Subscription, stripe_data: dict) -> None:
        """Sync local subscription with Stripe data."""
        status_mapping = {
            "active": SubscriptionStatus.ACTIVE,
            "trialing": SubscriptionStatus.TRIALING,
            "past_due": SubscriptionStatus.PAST_DUE,
            "canceled": SubscriptionStatus.CANCELED,
            "incomplete": SubscriptionStatus.INCOMPLETE,
            "incomplete_expired": SubscriptionStatus.INCOMPLETE_EXPIRED,
            "paused": SubscriptionStatus.PAUSED,
            "unpaid": SubscriptionStatus.UNPAID,
        }

        stripe_status = stripe_data.get("status")
        if stripe_status in status_mapping:
            subscription.status = status_mapping[stripe_status]

        subscription.current_period_start = datetime.fromtimestamp(
            stripe_data.get("current_period_start", 0), UTC
        )
        subscription.current_period_end = datetime.fromtimestamp(
            stripe_data.get("current_period_end", 0), UTC
        )
        subscription.cancel_at_period_end = stripe_data.get("cancel_at_period_end", False)

        if stripe_data.get("canceled_at"):
            subscription.canceled_at = datetime.fromtimestamp(
                stripe_data["canceled_at"], UTC
            )

        if stripe_data.get("trial_start"):
            subscription.trial_start = datetime.fromtimestamp(
                stripe_data["trial_start"], UTC
            )
        if stripe_data.get("trial_end"):
            subscription.trial_end = datetime.fromtimestamp(
                stripe_data["trial_end"], UTC
            )

        self.session.add(subscription)
        await self.session.commit()

    async def _log_billing_event(
        self,
        workspace: Workspace,
        event_type: BillingEventType,
        subscription: Subscription | None = None,
        user: User | None = None,
        amount_usd: float = 0,
        provider_event_id: str | None = None,
        metadata: dict | None = None,
    ) -> None:
        """Log billing event."""
        event = BillingEvent(
            workspace_id=workspace.id,
            subscription_id=subscription.id if subscription else None,
            user_id=user.id if user else None,
            event_type=event_type,
            amount_usd=amount_usd,
            provider=PaymentProvider.STRIPE,
            provider_event_id=provider_event_id,
            metadata=metadata or {},
        )

        self.session.add(event)
        await self.session.commit()