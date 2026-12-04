"""
Billing models for NexaAI Workspace.

Provides subscription management, plan definitions, billing events,
and integration with payment providers (Stripe).
"""

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from enum import Enum as PyEnum
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlmodel import Field, Relationship, SQLModel

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.workspace import Workspace


class BillingInterval(str, PyEnum):
    """Billing interval for subscriptions."""

    MONTHLY = "monthly"
    YEARLY = "yearly"
    ONE_TIME = "one_time"


class SubscriptionStatus(str, PyEnum):
    """Subscription lifecycle status."""

    TRIALING = "trialing"
    ACTIVE = "active"
    PAST_DUE = "past_due"
    CANCELED = "canceled"
    INCOMPLETE = "incomplete"
    INCOMPLETE_EXPIRED = "incomplete_expired"
    PAUSED = "paused"
    UNPAID = "unpaid"


class BillingEventType(str, PyEnum):
    """Types of billing events."""

    SUBSCRIPTION_CREATED = "subscription_created"
    SUBSCRIPTION_UPDATED = "subscription_updated"
    SUBSCRIPTION_CANCELED = "subscription_canceled"
    SUBSCRIPTION_RENEWED = "subscription_renewed"
    SUBSCRIPTION_TRIAL_STARTED = "subscription_trial_started"
    SUBSCRIPTION_TRIAL_ENDED = "subscription_trial_ended"
    PAYMENT_SUCCEEDED = "payment_succeeded"
    PAYMENT_FAILED = "payment_failed"
    PAYMENT_REFUNDED = "payment_refunded"
    INVOICE_CREATED = "invoice_created"
    INVOICE_PAID = "invoice_paid"
    INVOICE_PAYMENT_FAILED = "invoice_payment_failed"
    CREDIT_ADDED = "credit_added"
    CREDIT_USED = "credit_used"
    USAGE_OVERAGE = "usage_overage"
    PLAN_CHANGED = "plan_changed"
    QUANTITY_CHANGED = "quantity_changed"


class PaymentProvider(str, PyEnum):
    """Payment service providers."""

    STRIPE = "stripe"
    MANUAL = "manual"
    INVOICE = "invoice"


# Plan (Pricing Tier)
class PlanBase(SQLModel):
    name: str = Field(min_length=1, max_length=100, description="Plan display name")
    slug: str = Field(min_length=1, max_length=50, pattern=r"^[a-z0-9-]+$", description="URL-friendly identifier")
    description: str | None = Field(default=None, max_length=1000, description="Plan description")
    interval: BillingInterval = Field(default=BillingInterval.MONTHLY, description="Billing interval")
    price_usd: float = Field(default=0.0, ge=0.0, description="Price in USD per interval")
    price_cents: int = Field(default=0, ge=0, description="Price in cents per interval")
    currency: str = Field(default="USD", max_length=3, description="ISO 4217 currency code")
    trial_days: int = Field(default=0, ge=0, description="Free trial days")
    is_active: bool = Field(default=True, description="Whether plan is available for purchase")
    is_public: bool = Field(default=True, description="Whether plan is publicly visible")
    sort_order: int = Field(default=0, description="Display sort order")


class PlanCreate(PlanBase):
    features: list[str] | None = None
    limits: dict | None = None
    stripe_price_id: str | None = None


class PlanUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    price_usd: float | None = Field(default=None, ge=0.0)
    price_cents: int | None = Field(default=None, ge=0)
    trial_days: int | None = Field(default=None, ge=0)
    is_active: bool | None = None
    is_public: bool | None = None
    sort_order: int | None = None
    features: list[str] | None = None
    limits: dict | None = None
    stripe_price_id: str | None = None


class Plan(PlanBase, Base, table=True):
    """Subscription plan/pricing tier."""

    __tablename__ = "plans"
    # No RLS - global catalog

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    slug: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    interval: Mapped[BillingInterval] = mapped_column(
        Enum(BillingInterval, name="billing_interval_enum", create_constraint=True),
        default=BillingInterval.MONTHLY,
        nullable=False,
    )
    price_usd: Mapped[float] = mapped_column(Numeric(10, 2), default=0.0, nullable=False)
    price_cents: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="USD", nullable=False)
    trial_days: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_public: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Features and limits (JSONB for flexibility)
    features: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False, comment="Plan features list")
    limits: Mapped[dict] = mapped_column(
        JSONB,
        default=dict,
        nullable=False,
        comment="Plan limits: max_members, max_projects, max_storage_gb, max_api_calls, etc.",
    )

    # Stripe integration
    stripe_product_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    stripe_price_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # Metadata
    metadata: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    # Relationships
    subscriptions: Mapped[list["Subscription"]] = relationship("Subscription", back_populates="plan", lazy="selectin")

    __table_args__ = (
        Index("ix_plans_active_public", "is_active", "is_public"),
        Index("ix_plans_sort_order", "sort_order"),
        UniqueConstraint("slug", name="uq_plans_slug"),
    )

    def __repr__(self) -> str:
        return f"<Plan(id={self.id}, slug={self.slug}, price=${self.price_usd}/{self.interval})>"


class PlanPublic(PlanBase):
    id: uuid.UUID
    created_at: datetime | None = None
    updated_at: datetime | None = None
    features: list[str]
    limits: dict
    stripe_product_id: str | None = None
    stripe_price_id: str | None = None


class PlansPublic(SQLModel):
    data: list[PlanPublic]
    count: int


# Subscription
class SubscriptionBase(SQLModel):
    status: SubscriptionStatus = Field(default=SubscriptionStatus.INCOMPLETE, description="Subscription status")
    quantity: int = Field(default=1, ge=1, description="Number of seats/licenses")
    cancel_at_period_end: bool = Field(default=False, description="Cancel at period end")
    canceled_at: datetime | None = Field(default=None, description="Cancellation timestamp")
    trial_start: datetime | None = Field(default=None, description="Trial start timestamp")
    trial_end: datetime | None = Field(default=None, description="Trial end timestamp")
    current_period_start: datetime | None = Field(default=None, description="Current billing period start")
    current_period_end: datetime | None = Field(default=None, description="Current billing period end")


class SubscriptionCreate(SubscriptionBase):
    workspace_id: uuid.UUID
    plan_id: uuid.UUID
    user_id: uuid.UUID  # Owner who initiated


class SubscriptionUpdate(SQLModel):
    status: SubscriptionStatus | None = None
    quantity: int | None = Field(default=None, ge=1)
    cancel_at_period_end: bool | None = None
    trial_end: datetime | None = None
    metadata: dict | None = None


class Subscription(SubscriptionBase, Base, table=True):
    """Workspace subscription to a plan."""

    __tablename__ = "subscriptions"
    __rls_policy_name__ = "subscriptions_rls_policy"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    status: Mapped[SubscriptionStatus] = mapped_column(
        Enum(SubscriptionStatus, name="subscription_status_enum", create_constraint=True),
        default=SubscriptionStatus.INCOMPLETE,
        nullable=False,
    )
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    canceled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    trial_start: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    trial_end: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    current_period_start: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    current_period_end: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Foreign keys
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("plans.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    # Stripe integration
    stripe_customer_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    stripe_subscription_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, unique=True)
    stripe_price_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    stripe_payment_method_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # Payment provider
    payment_provider: Mapped[PaymentProvider] = mapped_column(
        Enum(PaymentProvider, name="payment_provider_enum", create_constraint=True),
        default=PaymentProvider.STRIPE,
        nullable=False,
    )

    # Metadata
    metadata: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    # Relationships
    workspace: Mapped["Workspace"] = relationship("Workspace", back_populates="subscriptions", lazy="selectin")
    plan: Mapped["Plan"] = relationship("Plan", back_populates="subscriptions", lazy="selectin")
    user: Mapped["User"] = relationship("User", back_populates="subscriptions", lazy="selectin")
    billing_events: Mapped[list["BillingEvent"]] = relationship(
        "BillingEvent",
        back_populates="subscription",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    __table_args__ = (
        Index("ix_subscriptions_workspace_status", "workspace_id", "status"),
        Index("ix_subscriptions_plan", "plan_id"),
        Index("ix_subscriptions_user", "user_id"),
        Index("ix_subscriptions_stripe_sub", "stripe_subscription_id"),
        Index("ix_subscriptions_period_end", "current_period_end"),
    )

    def __repr__(self) -> str:
        return f"<Subscription(id={self.id}, workspace_id={self.workspace_id}, plan_id={self.plan_id}, status={self.status})>"


class SubscriptionPublic(SubscriptionBase):
    id: uuid.UUID
    created_at: datetime | None = None
    updated_at: datetime | None = None
    workspace_id: uuid.UUID
    plan_id: uuid.UUID
    user_id: uuid.UUID
    stripe_customer_id: str | None = None
    stripe_subscription_id: str | None = None
    payment_provider: PaymentProvider
    plan: PlanPublic | None = None


class SubscriptionsPublic(SQLModel):
    data: list[SubscriptionPublic]
    count: int


# Billing Event (Audit trail for all billing activity)
class BillingEventBase(SQLModel):
    event_type: BillingEventType = Field(description="Type of billing event")
    description: str | None = Field(default=None, max_length=500, description="Human-readable description")
    amount_usd: float = Field(default=0.0, description="Amount in USD (positive for charges, negative for refunds)")
    currency: str = Field(default="USD", max_length=3, description="ISO 4217 currency code")


class BillingEventCreate(BillingEventBase):
    workspace_id: uuid.UUID
    subscription_id: uuid.UUID | None = None
    user_id: uuid.UUID | None = None
    provider_event_id: str | None = Field(default=None, max_length=100, description="External provider event ID")
    metadata: dict | None = None


class BillingEvent(BillingEventBase, Base, table=True):
    """Immutable audit log of all billing events."""

    __tablename__ = "billing_events"
    __rls_policy_name__ = "billing_events_rls_policy"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    event_type: Mapped[BillingEventType] = mapped_column(
        Enum(BillingEventType, name="billing_event_type_enum", create_constraint=True),
        nullable=False,
    )
    description: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    amount_usd: Mapped[float] = mapped_column(Numeric(12, 4), default=0.0, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="USD", nullable=False)

    # Foreign keys
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    subscription_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("subscriptions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Provider reference
    provider: Mapped[PaymentProvider] = mapped_column(
        Enum(PaymentProvider, name="payment_provider_enum", create_constraint=True),
        default=PaymentProvider.STRIPE,
        nullable=False,
    )
    provider_event_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    provider_invoice_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # Metadata
    metadata: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    # Relationships
    workspace: Mapped["Workspace"] = relationship("Workspace", back_populates="billing_events", lazy="selectin")
    subscription: Mapped[Optional["Subscription"]] = relationship("Subscription", back_populates="billing_events", lazy="selectin")
    user: Mapped[Optional["User"]] = relationship("User", lazy="selectin")

    __table_args__ = (
        Index("ix_billing_events_workspace_created", "workspace_id", "created_at"),
        Index("ix_billing_events_subscription_created", "subscription_id", "created_at"),
        Index("ix_billing_events_type_created", "event_type", "created_at"),
        Index("ix_billing_events_provider_event", "provider_event_id"),
    )

    def __repr__(self) -> str:
        return f"<BillingEvent(id={self.id}, type={self.event_type}, amount=${self.amount_usd})>"


class BillingEventPublic(BillingEventBase):
    id: uuid.UUID
    created_at: datetime | None = None
    workspace_id: uuid.UUID
    subscription_id: uuid.UUID | None = None
    user_id: uuid.UUID | None = None
    provider: PaymentProvider
    provider_event_id: str | None = None
    provider_invoice_id: str | None = None
    metadata: dict


class BillingEventsPublic(SQLModel):
    data: list[BillingEventPublic]
    count: int


# Invoice (for record keeping)
class InvoiceBase(SQLModel):
    invoice_number: str = Field(max_length=50, description="Human-readable invoice number")
    status: str = Field(max_length=20, description="Invoice status (draft, open, paid, void, uncollectible)")
    amount_due_usd: float = Field(default=0.0, description="Amount due in USD")
    amount_paid_usd: float = Field(default=0.0, description="Amount paid in USD")
    amount_remaining_usd: float = Field(default=0.0, description="Remaining amount in USD")
    currency: str = Field(default="USD", max_length=3)
    period_start: datetime = Field(description="Billing period start")
    period_end: datetime = Field(description="Billing period end")
    due_date: datetime | None = Field(default=None, description="Payment due date")
    paid_at: datetime | None = Field(default=None, description="Payment timestamp")


class InvoiceCreate(InvoiceBase):
    workspace_id: uuid.UUID
    subscription_id: uuid.UUID | None = None


class Invoice(InvoiceBase, Base, table=True):
    """Invoice records for billing history."""

    __tablename__ = "invoices"
    __rls_policy_name__ = "invoices_rls_policy"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    invoice_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    amount_due_usd: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0, nullable=False)
    amount_paid_usd: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0, nullable=False)
    amount_remaining_usd: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="USD", nullable=False)
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    due_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    paid_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Foreign keys
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    subscription_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("subscriptions.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Provider reference
    provider: Mapped[PaymentProvider] = mapped_column(
        Enum(PaymentProvider, name="payment_provider_enum", create_constraint=True),
        default=PaymentProvider.STRIPE,
        nullable=False,
    )
    provider_invoice_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, unique=True)
    provider_invoice_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    provider_invoice_pdf_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # Line items (JSONB)
    line_items: Mapped[list[dict]] = mapped_column(JSONB, default=list, nullable=False)

    # Metadata
    metadata: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    __table_args__ = (
        Index("ix_invoices_workspace_period", "workspace_id", "period_start"),
        Index("ix_invoices_status", "status"),
        Index("ix_invoices_provider_invoice", "provider_invoice_id"),
        UniqueConstraint("invoice_number", name="uq_invoices_number"),
    )

    def __repr__(self) -> str:
        return f"<Invoice(id={self.id}, number={self.invoice_number}, status={self.status})>"


class InvoicePublic(InvoiceBase):
    id: uuid.UUID
    created_at: datetime | None = None
    workspace_id: uuid.UUID
    subscription_id: uuid.UUID | None = None
    provider: PaymentProvider
    provider_invoice_id: str | None = None
    provider_invoice_url: str | None = None
    provider_invoice_pdf_url: str | None = None
    line_items: list[dict]
    metadata: dict


class InvoicesPublic(SQLModel):
    data: list[InvoicePublic]
    count: int