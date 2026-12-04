"""
Billing repository for NexaAI Workspace.
"""
from datetime: UTC, datetime
from typing: Optional, Sequence
from uuid: UUID

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio: AsyncSession

from app.models import (
    Plan,
    Subscription,
    SubscriptionCreate,
    SubscriptionUpdate,
    Invoice,
    BillingEvent,
    BillingEventType,
    SubscriptionStatus,
)
from app.repositories.base import BaseRepository


class PlanRepository(BaseRepository[Plan, None, None]):
    """Plan repository."""

    def __init__(self, session: AsyncSession):
        super().__init__(session, Plan)

    async def list_public(self, skip: int = 0, limit: int = 100, interval: str | None = None):
        """List public plans."""
        query = select(Plan).where(Plan.is_active == True, Plan.is_public == True)

        if interval:
            query = query.where(Plan.interval == interval)

        query = query.order_by(Plan.sort_order, Plan.price_cents)
        query = query.offset(skip).limit(limit)
        result = await self.session.execute(query)
        return result.scalars().all()


class SubscriptionRepository(BaseRepository[Subscription, SubscriptionCreate, SubscriptionUpdate]):
    """Subscription repository."""

    def __init__(self, session: AsyncSession):
        super().__init__(session, Subscription)

    async def get_current(self, workspace_id: UUID) -> Optional[Subscription]:
        """Get current active subscription for workspace."""
        result = await self.session.execute(
            select(Subscription).where(
                Subscription.workspace_id == workspace_id,
                Subscription.status.in_(["active", "trialing", "past_due"]),
            ).order_by(Subscription.created_at.desc())
        )
        return result.scalar_one_or_none()

    async def get_by_stripe_id(self, stripe_subscription_id: str) -> Optional[Subscription]:
        """Get subscription by Stripe ID."""
        return await self.get_by_field("stripe_subscription_id", stripe_subscription_id)


class InvoiceRepository(BaseRepository[Invoice, None, None]):
    """Invoice repository."""

    def __init__(self, session: AsyncSession):
        super().__init__(session, Invoice)

    async def list_workspace_invoices(
        self,
        workspace_id: UUID,
        skip: int = 0,
        limit: int = 100,
        status: str | None = None,
    ):
        """List invoices for workspace."""
        filters = {"workspace_id": workspace_id}
        if status:
            filters["status"] = status
        return await self.list(skip, limit, filters=filters)


class BillingEventRepository(BaseRepository[BillingEvent, None, None]):
    """Billing event repository."""

    def __init__(self, session: AsyncSession):
        super().__init__(session, BillingEvent)

    async def list_workspace_events(
        self,
        workspace_id: UUID,
        skip: int = 0,
        limit: int = 100,
        event_type: BillingEventType | None = None,
        subscription_id: UUID | None = None,
    ):
        """List billing events for workspace."""
        query = select(BillingEvent).where(BillingEvent.workspace_id == workspace_id)

        if event_type:
            query = query.where(BillingEvent.event_type == event_type)
        if subscription_id:
            query = query.where(BillingEvent.subscription_id == subscription_id)

        query = query.order_by(BillingEvent.created_at.desc())
        query = query.offset(skip).limit(limit)
        result = await self.session.execute(query)
        return result.scalars().all()