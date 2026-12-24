"""
Usage tracking and API Key models for NexaAI Workspace.

Provides detailed usage analytics, cost tracking, and API key management
for programmatic access.
"""

import uuid
import secrets
from datetime import UTC, datetime
from enum import Enum as PyEnum
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlmodel import Field, Relationship, SQLModel

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.workspace import Workspace
    from app.models.ai_provider import AIProvider


class UsageType(str, PyEnum):
    """Type of usage being tracked."""

    CHAT_COMPLETION = "chat_completion"
    COMPLETION = "completion"
    EMBEDDING = "embedding"
    IMAGE_GENERATION = "image_generation"
    IMAGE_ANALYSIS = "image_analysis"
    AUDIO_TRANSCRIPTION = "audio_transcription"
    AUDIO_GENERATION = "audio_generation"
    VIDEO_GENERATION = "video_generation"
    MODERATION = "moderation"
    FINE_TUNING = "fine_tuning"
    RAG_QUERY = "rag_query"
    RAG_INDEXING = "rag_indexing"
    TOOL_CALL = "tool_call"
    FILE_UPLOAD = "file_upload"
    FILE_PROCESSING = "file_processing"
    STORAGE = "storage"
    API_CALL = "api_call"


class UsageAggregationPeriod(str, PyEnum):
    """Time period for usage aggregation."""

    MINUTE = "minute"
    HOUR = "hour"
    DAY = "day"
    WEEK = "week"
    MONTH = "month"
    YEAR = "year"


# Shared properties
class UsageRecordBase(SQLModel):
    usage_type: UsageType = Field(description="Type of usage")
    quantity: int = Field(default=1, ge=1, description="Quantity of units consumed")
    unit: str = Field(default="tokens", max_length=50, description="Unit of measurement")
    cost_usd: float = Field(default=0.0, ge=0.0, description="Cost in USD")


# Properties to receive via API
class UsageRecordCreate(UsageRecordBase):
    workspace_id: uuid.UUID
    user_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    conversation_id: uuid.UUID | None = None
    ai_provider_id: uuid.UUID | None = None
    model_name: str | None = Field(default=None, max_length=100)
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    total_tokens: int = Field(default=0, ge=0)
    request_id: str | None = Field(default=None, max_length=100)
    metadata: dict | None = None


# Database model
class UsageRecord(UsageRecordBase, Base, table=True):
    """Granular usage tracking for billing and analytics."""

    __tablename__ = "usage_records"
    __rls_policy_name__ = "usage_records_rls_policy"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    usage_type: Mapped[UsageType] = mapped_column(
        Enum(UsageType, name="usage_type_enum", create_constraint=True),
        nullable=False,
    )
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    unit: Mapped[str] = mapped_column(String(50), default="tokens", nullable=False)
    cost_usd: Mapped[float] = mapped_column(Numeric(12, 6), default=0.0, nullable=False)

    # Foreign keys
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    project_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    conversation_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="SET NULL"),
        nullable=True,
    )
    ai_provider_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("ai_providers.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Model details
    model_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    model_provider: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Token breakdown
    input_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Request tracking
    request_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    response_time_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    status_code: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Metadata
    metadata: Mapped[dict] = mapped_column(
        JSONB,
        default=dict,
        nullable=False,
        comment="Additional context: parameters, finish_reason, etc.",
    )

    # Relationships
    workspace: Mapped["Workspace"] = relationship(
        "Workspace",
        back_populates="usage_records",
        lazy="selectin",
    )
    user: Mapped[Optional["User"]] = relationship(
        "User",
        back_populates="usage_records",
        lazy="selectin",
    )
    ai_provider: Mapped[Optional["AIProvider"]] = relationship(
        "AIProvider",
        back_populates="usage_records",
        lazy="selectin",
    )

    # Table constraints and indexes
    __table_args__ = (
        Index("ix_usage_records_workspace_created", "workspace_id", "created_at"),
        Index("ix_usage_records_workspace_type", "workspace_id", "usage_type"),
        Index("ix_usage_records_user_created", "user_id", "created_at"),
        Index("ix_usage_records_provider_created", "ai_provider_id", "created_at"),
        Index("ix_usage_records_request_id", "request_id"),
        Index("ix_usage_records_model", "model_name"),
        Index("ix_usage_records_cost", "cost_usd"),
    )

    def __repr__(self) -> str:
        return f"<UsageRecord(id={self.id}, type={self.usage_type}, tokens={self.total_tokens}, cost=${self.cost_usd})>"


class UsageRecordPublic(UsageRecordBase):
    id: uuid.UUID
    created_at: datetime | None = None
    workspace_id: uuid.UUID
    user_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    conversation_id: uuid.UUID | None = None
    ai_provider_id: uuid.UUID | None = None
    model_name: str | None = None
    model_provider: str | None = None
    input_tokens: int
    output_tokens: int
    total_tokens: int
    request_id: str | None = None
    response_time_ms: int | None = None
    status_code: int | None = None
    error_message: str | None = None
    metadata: dict


class UsageRecordsPublic(SQLModel):
    data: list[UsageRecordPublic]
    count: int


# Aggregated usage for billing/reporting
class UsageSummaryBase(SQLModel):
    period: UsageAggregationPeriod = Field(description="Aggregation period")
    period_start: datetime = Field(description="Period start timestamp")
    period_end: datetime = Field(description="Period end timestamp")
    usage_type: UsageType = Field(description="Usage type")
    total_quantity: int = Field(default=0)
    total_cost_usd: float = Field(default=0.0)
    total_tokens: int = Field(default=0)
    request_count: int = Field(default=0)
    unique_users: int = Field(default=0)
    unique_models: int = Field(default=0)


class UsageSummary(UsageSummaryBase, Base, table=True):
    """Pre-aggregated usage summaries for fast reporting."""

    __tablename__ = "usage_summaries"
    __rls_policy_name__ = "usage_summaries_rls_policy"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    project_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="SET NULL"),
        nullable=True,
    )
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    ai_provider_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("ai_providers.id", ondelete="SET NULL"),
        nullable=True,
    )
    model_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    period: Mapped[UsageAggregationPeriod] = mapped_column(
        Enum(UsageAggregationPeriod, name="usage_aggregation_period_enum", create_constraint=True),
        nullable=False,
    )
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    usage_type: Mapped[UsageType] = mapped_column(
        Enum(UsageType, name="usage_type_enum", create_constraint=True),
        nullable=False,
    )
    total_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_cost_usd: Mapped[float] = mapped_column(Numeric(12, 6), default=0.0, nullable=False)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    request_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    unique_users: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    unique_models: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    __table_args__ = (
        Index("ix_usage_summaries_workspace_period", "workspace_id", "period", "period_start"),
        Index("ix_usage_summaries_workspace_type_period", "workspace_id", "usage_type", "period", "period_start"),
        UniqueConstraint(
            "workspace_id", "project_id", "user_id", "ai_provider_id", "model_name",
            "period", "period_start", "usage_type",
            name="uq_usage_summaries_unique"
        ),
    )

    def __repr__(self) -> str:
        return f"<UsageSummary(workspace={self.workspace_id}, period={self.period}, type={self.usage_type})>"


class UsageSummaryPublic(UsageSummaryBase):
    id: uuid.UUID
    created_at: datetime | None = None
    workspace_id: uuid.UUID
    project_id: uuid.UUID | None = None
    user_id: uuid.UUID | None = None
    ai_provider_id: uuid.UUID | None = None
    model_name: str | None = None


# API Key for programmatic access
class APIKeyBase(SQLModel):
    name: str = Field(min_length=1, max_length=100, description="API key display name")
    description: str | None = Field(default=None, max_length=500, description="Key description")
    scopes: list[str] = Field(default=[], description="Permission scopes")
    rate_limit: int = Field(default=1000, ge=1, description="Requests per minute")
    expires_at: datetime | None = Field(default=None, description="Expiration timestamp")


class APIKeyCreate(APIKeyBase):
    workspace_id: uuid.UUID


class APIKeyUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    scopes: list[str] | None = None
    rate_limit: int | None = Field(default=None, ge=1)
    is_active: bool | None = None
    expires_at: datetime | None = None


class APIKey(APIKeyBase, Base, table=True):
    """API keys for programmatic workspace access."""

    __tablename__ = "api_keys"
    __rls_policy_name__ = "api_keys_rls_policy"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    scopes: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    rate_limit: Mapped[int] = mapped_column(Integer, default=1000, nullable=False)

    # Foreign keys
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Key storage (hashed, not encrypted - we only need to verify)
    key_hash: Mapped[str] = mapped_column(String(255), nullable=False, comment="Bcrypt hash of API key")
    key_prefix: Mapped[str] = mapped_column(String(20), nullable=False, comment="First 8-12 chars for identification")
    key_suffix: Mapped[str] = mapped_column(String(8), nullable=False, comment="Last 4-8 chars for display")

    # Status
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_ip: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    use_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Relationships
    workspace: Mapped["Workspace"] = relationship("Workspace", lazy="selectin")
    user: Mapped["User"] = relationship("User", back_populates="api_keys", lazy="selectin")

    __table_args__ = (
        Index("ix_api_keys_workspace_user", "workspace_id", "user_id"),
        Index("ix_api_keys_key_prefix", "key_prefix"),
        Index("ix_api_keys_active_expires", "is_active", "expires_at"),
        Index("ix_api_keys_last_used", "last_used_at"),
    )

    def __repr__(self) -> str:
        return f"<APIKey(id={self.id}, name={self.name}, prefix={self.key_prefix})>"

    @staticmethod
    def generate_key() -> tuple[str, str, str, str]:
        """Generate a new API key and return (full_key, prefix, suffix, hash)."""
        # Format: nxk_<workspace_prefix>_<random>
        random_part = secrets.token_urlsafe(32)
        full_key = f"nxk_{random_part}"
        prefix = full_key[:12]  # nxk_XXXXXXXX
        suffix = full_key[-8:]
        # Hash will be computed by the service layer using bcrypt
        return full_key, prefix, suffix, ""

    def verify_key(self, provided_key: str) -> bool:
        """Verify a provided key against the stored hash."""
        import bcrypt
        return bcrypt.checkpw(provided_key.encode(), self.key_hash.encode())


class APIKeyPublic(APIKeyBase):
    id: uuid.UUID
    created_at: datetime | None = None
    updated_at: datetime | None = None
    workspace_id: uuid.UUID
    user_id: uuid.UUID
    key_prefix: str
    key_suffix: str
    is_active: bool
    last_used_at: datetime | None = None
    use_count: int
    expires_at: datetime | None = None
    revoked_at: datetime | None = None


class APIKeysPublic(SQLModel):
    data: list[APIKeyPublic]
    count: int


# API Key usage tracking
class APIKeyUsageBase(SQLModel):
    endpoint: str = Field(max_length=200, description="API endpoint called")
    method: str = Field(max_length=10, description="HTTP method")
    status_code: int = Field(description="Response status code")
    response_time_ms: int = Field(description="Response time in milliseconds")
    request_size_bytes: int = Field(default=0, description="Request body size")
    response_size_bytes: int = Field(default=0, description="Response body size")


class APIKeyUsage(APIKeyUsageBase, Base, table=True):
    """API key usage tracking for rate limiting and analytics."""

    __tablename__ = "api_key_usage"
    __rls_policy_name__ = "api_key_usage_rls_policy"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    api_key_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("api_keys.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    endpoint: Mapped[str] = mapped_column(String(200), nullable=False)
    method: Mapped[str] = mapped_column(String(10), nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    response_time_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    request_size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    response_size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    __table_args__ = (
        Index("ix_api_key_usage_key_created", "api_key_id", "created_at"),
        Index("ix_api_key_usage_workspace_created", "workspace_id", "created_at"),
        Index("ix_api_key_usage_endpoint", "endpoint"),
    )

    def __repr__(self) -> str:
        return f"<APIKeyUsage(api_key_id={self.api_key_id}, endpoint={self.endpoint})>"


class APIKeyUsagePublic(APIKeyUsageBase):
    id: uuid.UUID
    created_at: datetime | None = None
    api_key_id: uuid.UUID
    workspace_id: uuid.UUID
    ip_address: str | None = None