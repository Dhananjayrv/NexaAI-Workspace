"""
Billing and subscription routes for NexaAI Workspace.

Handles plans, subscriptions, invoices, and Stripe webhooks.
"""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    AdminWorkspace,
    AsyncSessionDep,
    CurrentUser,
    CurrentWorkspace,
    PaginationDep,
)
from app.core.config import settings
from app.core.exceptions import NotFoundError, ForbiddenError, BillingError, ErrorCode
from app.models import (
    Plan,
    PlanPublic,
    PlansPublic,
    Subscription,
    SubscriptionCreate,
    SubscriptionUpdate,
    SubscriptionPublic,
    SubscriptionsPublic,
    Invoice,
    InvoicePublic,
    InvoicesPublic,
    BillingEvent,
    BillingEventPublic,
    BillingEventsPublic,
)
from app.services.billing_service import BillingService

router = APIRouter(prefix="/billing", tags=["billing"])


# ============================================================
# PLANS (Public catalog)
# ============================================================

@router.get(
    "/plans",
    response_model=PlansPublic,
    summary="List available plans",
    description="List all publicly available subscription plans.",
)
async def list_plans(
    session: AsyncSessionDep,
    pagination: PaginationDep,
    interval: str | None = Query(None, pattern="^(monthly|yearly)$"),
) -> PlansPublic:
    """List available plans."""
    billing_service = BillingService(session)
    plans, count = await billing_service.list_plans(pagination, interval)
    return PlansPublic(data=plans, count=count)


@router.get(
    "/plans/{plan_id}",
    response_model=PlanPublic,
    summary="Get plan details",
    description="Get detailed information about a plan.",
)
async def get_plan(
    session: AsyncSessionDep,
    plan_id: UUID,
) -> PlanPublic:
    """Get plan details."""
    billing_service = BillingService(session)
    plan = await billing_service.get_plan(plan_id)
    if not plan:
        raise NotFoundError("Plan", plan_id)
    return plan


# ============================================================
# SUBSCRIPTIONS
# ============================================================

@router.post(
    "/subscriptions",
    response_model=SubscriptionPublic,
    status_code=status.HTTP_201_CREATED,
    summary="Create subscription",
    description="Create a new subscription for the workspace. Requires admin/owner role.",
)
async def create_subscription(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: AdminWorkspace,
    subscription_in: SubscriptionCreate,
) -> SubscriptionPublic:
    """Create subscription."""
    billing_service = BillingService(session)
    subscription = await billing_service.create_subscription(
        current_user, workspace, subscription_in
    )
    return subscription


@router.get(
    "/subscriptions",
    response_model=SubscriptionsPublic,
    summary="List workspace subscriptions",
    description="List all subscriptions for the workspace. Requires admin/owner role.",
)
async def list_subscriptions(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    pagination: PaginationDep,
    status: str | None = Query(None),
) -> SubscriptionsPublic:
    """List workspace subscriptions."""
    billing_service = BillingService(session)
    subscriptions, count = await billing_service.list_subscriptions(
        workspace, pagination, status
    )
    return SubscriptionsPublic(data=subscriptions, count=count)


@router.get(
    "/subscriptions/current",
    response_model=SubscriptionPublic | None,
    summary="Get current subscription",
    description="Get the current active subscription for the workspace.",
)
async def get_current_subscription(
    session: AsyncSessionDep,
    workspace: CurrentWorkspace,
) -> SubscriptionPublic | None:
    """Get current subscription."""
    billing_service = BillingService(session)
    subscription = await billing_service.get_current_subscription(workspace)
    return subscription


@router.get(
    "/subscriptions/{subscription_id}",
    response_model=SubscriptionPublic,
    summary="Get subscription",
    description="Get subscription details. Requires admin/owner role.",
)
async def get_subscription(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    subscription_id: UUID,
) -> SubscriptionPublic:
    """Get subscription details."""
    billing_service = BillingService(session)
    subscription = await billing_service.get_subscription(subscription_id)
    if not subscription:
        raise NotFoundError("Subscription", subscription_id)
    if subscription.workspace_id != workspace.id:
        raise ForbiddenError("Subscription not in this workspace")
    return subscription


@router.patch(
    "/subscriptions/{subscription_id}",
    response_model=SubscriptionPublic,
    summary="Update subscription",
    description="Update subscription (change plan, quantity, cancel). Requires admin/owner role.",
)
async def update_subscription(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    subscription_id: UUID,
    subscription_in: SubscriptionUpdate,
) -> SubscriptionPublic:
    """Update subscription."""
    billing_service = BillingService(session)
    subscription = await billing_service.update_subscription(
        subscription_id, subscription_in
    )
    if not subscription:
        raise NotFoundError("Subscription", subscription_id)
    return subscription


@router.post(
    "/subscriptions/{subscription_id}/cancel",
    response_model=SubscriptionPublic,
    summary="Cancel subscription",
    description="Cancel subscription at period end. Requires admin/owner role.",
)
async def cancel_subscription(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    subscription_id: UUID,
    immediately: bool = False,
) -> SubscriptionPublic:
    """Cancel subscription."""
    billing_service = BillingService(session)
    subscription = await billing_service.cancel_subscription(
        subscription_id, immediately
    )
    if not subscription:
        raise NotFoundError("Subscription", subscription_id)
    return subscription


@router.post(
    "/subscriptions/{subscription_id}/resume",
    response_model=SubscriptionPublic,
    summary="Resume subscription",
    description="Resume a canceled subscription. Requires admin/owner role.",
)
async def resume_subscription(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    subscription_id: UUID,
) -> SubscriptionPublic:
    """Resume subscription."""
    billing_service = BillingService(session)
    subscription = await billing_service.resume_subscription(subscription_id)
    if not subscription:
        raise NotFoundError("Subscription", subscription_id)
    return subscription


# ============================================================
# CHECKOUT / PAYMENT
# ============================================================

@router.post(
    "/checkout",
    summary="Create checkout session",
    description="Create a Stripe checkout session for subscription purchase.",
)
async def create_checkout_session(
    request: Request,
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: AdminWorkspace,
    plan_id: UUID,
    success_url: str | None = None,
    cancel_url: str | None = None,
) -> dict:
    """Create Stripe checkout session."""
    billing_service = BillingService(session)
    checkout = await billing_service.create_checkout_session(
        current_user, workspace, plan_id, success_url, cancel_url
    )
    return checkout


@router.post(
    "/portal",
    summary="Create billing portal session",
    description="Create a Stripe billing portal session for subscription management.",
)
async def create_portal_session(
    request: Request,
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: AdminWorkspace,
    return_url: str | None = None,
) -> dict:
    """Create Stripe billing portal session."""
    billing_service = BillingService(session)
    portal = await billing_service.create_portal_session(
        current_user, workspace, return_url
    )
    return portal


# ============================================================
# INVOICES
# ============================================================

@router.get(
    "/invoices",
    response_model=InvoicesPublic,
    summary="List invoices",
    description="List all invoices for the workspace. Requires admin/owner role.",
)
async def list_invoices(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    pagination: PaginationDep,
    status: str | None = Query(None),
) -> InvoicesPublic:
    """List invoices."""
    billing_service = BillingService(session)
    invoices, count = await billing_service.list_invoices(workspace, pagination, status)
    return InvoicesPublic(data=invoices, count=count)


@router.get(
    "/invoices/{invoice_id}",
    response_model=InvoicePublic,
    summary="Get invoice",
    description="Get invoice details. Requires admin/owner role.",
)
async def get_invoice(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    invoice_id: UUID,
) -> InvoicePublic:
    """Get invoice details."""
    billing_service = BillingService(session)
    invoice = await billing_service.get_invoice(invoice_id)
    if not invoice:
        raise NotFoundError("Invoice", invoice_id)
    if invoice.workspace_id != workspace.id:
        raise ForbiddenError("Invoice not in this workspace")
    return invoice


@router.get(
    "/invoices/{invoice_id}/pdf",
    summary="Download invoice PDF",
    description="Download invoice as PDF.",
)
async def download_invoice_pdf(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    invoice_id: UUID,
):
    """Download invoice PDF."""
    billing_service = BillingService(session)
    pdf_content = await billing_service.get_invoice_pdf(invoice_id)
    if not pdf_content:
        raise NotFoundError("Invoice", invoice_id)

    from fastapi.responses import StreamingResponse
    return StreamingResponse(
        iter([pdf_content]),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="invoice_{invoice_id}.pdf"'},
    )


# ============================================================
# BILLING EVENTS
# ============================================================

@router.get(
    "/events",
    response_model=BillingEventsPublic,
    summary="List billing events",
    description="List all billing events for the workspace. Requires admin/owner role.",
)
async def list_billing_events(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    pagination: PaginationDep,
    event_type: str | None = Query(None),
    subscription_id: UUID | None = Query(None),
) -> BillingEventsPublic:
    """List billing events."""
    billing_service = BillingService(session)
    events, count = await billing_service.list_events(
        workspace, pagination, event_type, subscription_id
    )
    return BillingEventsPublic(data=events, count=count)


# ============================================================
# STRIPE WEBHOOK
# ============================================================

@router.post(
    "/webhooks/stripe",
    summary="Stripe webhook",
    description="Handle Stripe webhook events.",
    include_in_schema=False,
)
async def stripe_webhook(
    request: Request,
    session: AsyncSessionDep,
    stripe_signature: str = Header(None, alias="Stripe-Signature"),
):
    """Handle Stripe webhook."""
    if not settings.STRIPE_WEBHOOK_SECRET:
        raise BillingError(
            message="Stripe webhook not configured",
            error_code=ErrorCode.STRIPE_ERROR,
        )

    payload = await request.body()
    billing_service = BillingService(session)
    await billing_service.handle_stripe_webhook(payload, stripe_signature)
    return {"status": "ok"}


# ============================================================
# USAGE-BASED BILLING
# ============================================================

@router.get(
    "/usage-report",
    summary="Get usage report",
    description="Get detailed usage report for billing period. Requires admin/owner role.",
)
async def get_usage_report(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    start_date: str,
    end_date: str,
) -> dict:
    """Get usage report for billing."""
    from datetime import datetime
    billing_service = BillingService(session)
    report = await billing_service.get_usage_report(
        workspace,
        datetime.fromisoformat(start_date),
        datetime.fromisoformat(end_date),
    )
    return report