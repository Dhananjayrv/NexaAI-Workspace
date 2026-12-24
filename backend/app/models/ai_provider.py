"""
AI Provider model for NexaAI Workspace.

Extends Repo A's Agent concept with provider configurations,
model management, and cost tracking.
"""

import uuid
from datetime import UTC, datetime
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
    from app.models.project import Project
    from app.models.conversation import Conversation
    from app.models.message import Message
    from app.models.usage import UsageRecord


class AIProviderType(str, PyEnum):
    """Supported AI provider types."""

    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GOOGLE = "google"          # Gemini
    MISTRAL = "mistral"
    COHERE = "cohere"
    TOGETHER = "together"
    PERPLEXITY = "perplexity"
    GROQ = "groq"
    OLLAMA = "ollama"          # Local models
    CUSTOM = "custom"          # Custom OpenAI-compatible endpoint


class AIProviderStatus(str, PyEnum):
    """Provider configuration status."""

    ACTIVE = "active"
    INACTIVE = "inactive"
    ERROR = "error"
    DEPRECATED = "deprecated"


class ModelCapability(str, PyEnum):
    """Model capabilities."""

    CHAT = "chat"
    COMPLETION = "completion"
    EMBEDDING = "embedding"
    IMAGE_GENERATION = "image_generation"
    IMAGE_ANALYSIS = "image_analysis"
    AUDIO_TRANSCRIPTION = "audio_transcription"
    AUDIO_GENERATION = "audio_generation"
    VIDEO_GENERATION = "video_generation"
    TOOL_CALLING = "tool_calling"
    VISION = "vision"
    REASONING = "reasoning"


# Shared properties
class AIProviderBase(SQLModel):
    name: str = Field(min_length=1, max_length=100, description="Display name for this provider config")
    provider_type: AIProviderType = Field(description="AI provider type")
    description: str | None = Field(default=None, max_length=500, description="Description of this configuration")
    is_default: bool = Field(default=False, description="Whether this is the default provider for workspace")


# Properties to receive via API on creation
class AIProviderCreate(AIProviderBase):
    workspace_id: uuid.UUID
    api_key: str = Field(min_length=1, description="API key (will be encrypted)")
    base_url: str | None = Field(default=None, max_length=500, description="Custom base URL for OpenAI-compatible APIs")
    organization_id: str | None = Field(default=None, max_length=100, description="Organization ID (for OpenAI)")
    default_model: str | None = Field(default=None, max_length=100, description="Default model to use")
    models: list[str] | None = Field(default=None, description="Available models for this provider")
    settings: dict | None = Field(default=None, description="Provider-specific settings")


# Properties to receive via API on update
class AIProviderUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    is_default: bool | None = None
    api_key: str | None = Field(default=None, min_length=1)
    base_url: str | None = Field(default=None, max_length=500)
    organization_id: str | None = Field(default=None, max_length=100)
    default_model: str | None = Field(default=None, max_length=100)
    models: list[str] | None = None
    settings: dict | None = None
    status: AIProviderStatus | None = None


# Database model
class AIProvider(AIProviderBase, Base, table=True):
    """AI Provider configuration for workspace."""

    __tablename__ = "ai_providers"
    __rls_policy_name__ = "ai_providers_rls_policy"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    provider_type: Mapped[AIProviderType] = mapped_column(
        Enum(AIProviderType, name="ai_provider_type_enum", create_constraint=True),
        nullable=False,
    )
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Foreign keys
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    # Credentials (encrypted in application layer)
    api_key_encrypted: Mapped[str] = mapped_column(Text, nullable=False, comment="Encrypted API key")
    base_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    organization_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # Model configuration
    default_model: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    models: Mapped[list[str]] = mapped_column(
        JSONB,
        default=list,
        nullable=False,
        comment="List of available model identifiers",
    )
    model_capabilities: Mapped[dict[str, list[str]]] = mapped_column(
        JSONB,
        default=dict,
        nullable=False,
        comment="Mapping of model -> list of capabilities",
    )

    # Settings (JSONB for flexibility)
    settings: Mapped[dict] = mapped_column(
        JSONB,
        default=dict,
        nullable=False,
        comment="Provider settings: timeouts, retries, parameters, etc.",
    )

    # Status and health
    status: Mapped[AIProviderStatus] = mapped_column(
        Enum(AIProviderStatus, name="ai_provider_status_enum", create_constraint=True),
        default=AIProviderStatus.ACTIVE,
        nullable=False,
    )
    last_health_check: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    health_check_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    consecutive_failures: Mapped[int] = mapped_column(default=0, nullable=False)

    # Cost tracking (per 1M tokens)
    default_input_cost_per_million: Mapped[float] = mapped_column(Numeric(10, 4), default=0.0, nullable=False)
    default_output_cost_per_million: Mapped[float] = mapped_column(Numeric(10, 4), default=0.0, nullable=False)
    model_costs: Mapped[dict[str, dict[str, float]]] = mapped_column(
        JSONB,
        default=dict,
        nullable=False,
        comment="Per-model cost overrides: {model: {input, output}}",
    )

    # Rate limits
    requests_per_minute: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    tokens_per_minute: Mapped[int] = mapped_column(Integer, default=100000, nullable=False)

    # Usage statistics
    total_requests: Mapped[int] = mapped_column(default=0, nullable=False)
    total_tokens: Mapped[int] = mapped_column(default=0, nullable=False)
    total_cost_usd: Mapped[float] = mapped_column(Numeric(12, 4), default=0.0, nullable=False)
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    workspace: Mapped["Workspace"] = relationship(
        "Workspace",
        back_populates="ai_providers",
        lazy="selectin",
    )
    created_by: Mapped["User"] = relationship(
        "User",
        foreign_keys=[created_by_id],
        lazy="selectin",
    )
    conversations: Mapped[list["Conversation"]] = relationship(
        "Conversation",
        back_populates="ai_provider",
        lazy="selectin",
    )
    messages: Mapped[list["Message"]] = relationship(
        "Message",
        back_populates="ai_provider",
        lazy="selectin",
    )
    usage_records: Mapped[list["UsageRecord"]] = relationship(
        "UsageRecord",
        back_populates="ai_provider",
        lazy="selectin",
    )

    # Table constraints and indexes
    __table_args__ = (
        Index("ix_ai_providers_workspace_default", "workspace_id", "is_default"),
        Index("ix_ai_providers_workspace_type", "workspace_id", "provider_type"),
        Index("ix_ai_providers_status", "status"),
        UniqueConstraint("workspace_id", "name", name="uq_ai_providers_workspace_name"),
    )

    def __repr__(self) -> str:
        return f"<AIProvider(id={self.id}, name={self.name}, type={self.provider_type}, workspace_id={self.workspace_id})>"


# Properties to return via API (without encrypted key)
class AIProviderPublic(AIProviderBase):
    id: uuid.UUID
    created_at: datetime | None = None
    updated_at: datetime | None = None
    workspace_id: uuid.UUID
    created_by_id: uuid.UUID
    base_url: str | None = None
    organization_id: str | None = None
    default_model: str | None = None
    models: list[str]
    model_capabilities: dict[str, list[str]]
    settings: dict
    status: AIProviderStatus
    last_health_check: datetime | None = None
    health_check_error: str | None = None
    consecutive_failures: int
    default_input_cost_per_million: float
    default_output_cost_per_million: float
    model_costs: dict[str, dict[str, float]]
    requests_per_minute: int
    tokens_per_minute: int
    total_requests: int
    total_tokens: int
    total_cost_usd: float
    last_used_at: datetime | None = None


class AIProvidersPublic(SQLModel):
    data: list[AIProviderPublic]
    count: int


# AI Model Registry (global model catalog)
class AIModelBase(SQLModel):
    """Global AI model catalog entry."""

    model_id: str = Field(max_length=100, description="Unique model identifier (e.g., gpt-4o)")
    display_name: str = Field(max_length=100, description="Human-readable name")
    provider_type: AIProviderType = Field(description="Provider type")
    capabilities: list[ModelCapability] = Field(default=[], description="Model capabilities")
    context_window: int = Field(default=4096, description="Max context tokens")
    max_output_tokens: int = Field(default=4096, description="Max output tokens")
    input_cost_per_million: float = Field(default=0.0, description="Cost per 1M input tokens (USD)")
    output_cost_per_million: float = Field(default=0.0, description="Cost per 1M output tokens (USD)")
    is_deprecated: bool = Field(default=False, description="Whether model is deprecated")
    release_date: datetime | None = Field(default=None, description="Model release date")
    description: str | None = Field(default=None, max_length=1000, description="Model description")


class AIModel(AIModelBase, Base, table=True):
    """Global AI model registry."""

    __tablename__ = "ai_models"
    # No RLS - global catalog

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    model_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    provider_type: Mapped[AIProviderType] = mapped_column(
        Enum(AIProviderType, name="ai_provider_type_enum", create_constraint=True),
        nullable=False,
    )
    capabilities: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    context_window: Mapped[int] = mapped_column(Integer, default=4096, nullable=False)
    max_output_tokens: Mapped[int] = mapped_column(Integer, default=4096, nullable=False)
    input_cost_per_million: Mapped[float] = mapped_column(Numeric(10, 4), default=0.0, nullable=False)
    output_cost_per_million: Mapped[float] = mapped_column(Numeric(10, 4), default=0.0, nullable=False)
    is_deprecated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    release_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metadata: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    __table_args__ = (
        Index("ix_ai_models_provider_type", "provider_type"),
        Index("ix_ai_models_deprecated", "is_deprecated"),
    )

    def __repr__(self) -> str:
        return f"<AIModel(model_id={self.model_id}, provider={self.provider_type})>"


class AIModelPublic(AIModelBase):
    id: uuid.UUID
    created_at: datetime | None = None
    metadata: dict