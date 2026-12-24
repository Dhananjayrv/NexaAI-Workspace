"""
Conversation model for NexaAI Workspace.

Extends Repo A's Session concept with workspace/project context,
branching, and multi-modal support.
"""

import uuid
from datetime import UTC, datetime
from enum import Enum as PyEnum
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlmodel import Field, Relationship, SQLModel

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.workspace import Workspace
    from app.models.project import Project
    from app.models.message import Message
    from app.models.ai_provider import AIProvider
    from app.models.file import File
    from app.models.audit import AuditLog


class ConversationStatus(str, PyEnum):
    """Conversation lifecycle status."""

    ACTIVE = "active"
    ARCHIVED = "archived"
    DELETED = "deleted"
    PINNED = "pinned"


class ConversationMode(str, PyEnum):
    """Conversation interaction mode."""

    CHAT = "chat"              # Standard chat
    COMPLETION = "completion"  # Single completion
    AGENT = "agent"            # Agent/autonomous mode
    RAG = "rag"                # Retrieval-augmented generation


# Shared properties
class ConversationBase(SQLModel):
    title: str | None = Field(default=None, max_length=200, description="Conversation title (auto-generated if empty)")
    status: ConversationStatus = Field(default=ConversationStatus.ACTIVE, description="Conversation status")
    mode: ConversationMode = Field(default=ConversationMode.CHAT, description="Interaction mode")
    system_prompt: str | None = Field(default=None, max_length=10000, description="System prompt for this conversation")
    temperature: float = Field(default=0.7, ge=0.0, le=2.0, description="Sampling temperature")
    max_tokens: int | None = Field(default=None, ge=1, le=100000, description="Max tokens per response")
    top_p: float = Field(default=1.0, ge=0.0, le=1.0, description="Nucleus sampling parameter")


# Properties to receive via API on creation
class ConversationCreate(ConversationBase):
    workspace_id: uuid.UUID
    project_id: uuid.UUID | None = None
    ai_provider_id: uuid.UUID | None = None
    parent_conversation_id: uuid.UUID | None = None
    branch_from_message_id: uuid.UUID | None = None


# Properties to receive via API on update
class ConversationUpdate(SQLModel):
    title: str | None = Field(default=None, max_length=200)
    status: ConversationStatus | None = None
    mode: ConversationMode | None = None
    system_prompt: str | None = Field(default=None, max_length=10000)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=1, le=100000)
    top_p: float | None = Field(default=None, ge=0.0, le=1.0)
    settings: dict | None = None
    pinned: bool | None = None


# Database model
class Conversation(ConversationBase, Base, table=True):
    """Conversation model for AI chat sessions with branching support."""

    __tablename__ = "conversations"
    __rls_policy_name__ = "conversations_rls_policy"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    title: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    status: Mapped[ConversationStatus] = mapped_column(
        Enum(ConversationStatus, name="conversation_status_enum", create_constraint=True),
        default=ConversationStatus.ACTIVE,
        nullable=False,
    )
    mode: Mapped[ConversationMode] = mapped_column(
        Enum(ConversationMode, name="conversation_mode_enum", create_constraint=True),
        default=ConversationMode.CHAT,
        nullable=False,
    )
    system_prompt: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    temperature: Mapped[float] = mapped_column(default=0.7, nullable=False)
    max_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    top_p: Mapped[float] = mapped_column(default=1.0, nullable=False)

    # Foreign keys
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
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ai_provider_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("ai_providers.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Branching support
    parent_conversation_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    branch_from_message_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("messages.id", ondelete="SET NULL"),
        nullable=True,
    )
    branch_depth: Mapped[int] = mapped_column(default=0, nullable=False)

    # Settings (JSONB for flexibility)
    settings: Mapped[dict] = mapped_column(
        default=dict,
        nullable=False,
        comment="Conversation settings: tools, plugins, response format, etc.",
    )

    # Statistics (denormalized)
    message_count: Mapped[int] = mapped_column(default=0, nullable=False)
    total_tokens_used: Mapped[int] = mapped_column(default=0, nullable=False)
    total_cost_usd: Mapped[float] = mapped_column(default=0.0, nullable=False)

    # Pinned/starred
    is_pinned: Mapped[bool] = mapped_column(default=False, nullable=False)
    pinned_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Last activity
    last_message_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_message_preview: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # Relationships
    workspace: Mapped["Workspace"] = relationship(
        "Workspace",
        back_populates="conversations",
        lazy="selectin",
    )
    project: Mapped[Optional["Project"]] = relationship(
        "Project",
        back_populates="conversations",
        lazy="selectin",
    )
    user: Mapped["User"] = relationship(
        "User",
        back_populates="conversations",
        lazy="selectin",
    )
    ai_provider: Mapped[Optional["AIProvider"]] = relationship(
        "AIProvider",
        lazy="selectin",
    )
    messages: Mapped[list["Message"]] = relationship(
        "Message",
        back_populates="conversation",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="Message.created_at",
    )
    parent_conversation: Mapped[Optional["Conversation"]] = relationship(
        "Conversation",
        remote_side=[id],
        backref="child_conversations",
        lazy="selectin",
    )
    branch_from_message: Mapped[Optional["Message"]] = relationship(
        "Message",
        foreign_keys=[branch_from_message_id],
        lazy="selectin",
    )
    files: Mapped[list["File"]] = relationship(
        "File",
        back_populates="conversation",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    audit_logs: Mapped[list["AuditLog"]] = relationship(
        "AuditLog",
        back_populates="conversation",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    # Table constraints and indexes
    __table_args__ = (
        Index("ix_conversations_workspace_user", "workspace_id", "user_id"),
        Index("ix_conversations_workspace_status", "workspace_id", "status"),
        Index("ix_conversations_project_id", "project_id"),
        Index("ix_conversations_user_created", "user_id", "created_at"),
        Index("ix_conversations_last_message", "last_message_at"),
        Index("ix_conversations_pinned", "workspace_id", "is_pinned", "pinned_at"),
        Index("ix_conversations_parent_branch", "parent_conversation_id", "branch_depth"),
    )

    def __repr__(self) -> str:
        return f"<Conversation(id={self.id}, title={self.title}, workspace_id={self.workspace_id})>"


# Properties to return via API
class ConversationPublic(ConversationBase):
    id: uuid.UUID
    created_at: datetime | None = None
    updated_at: datetime | None = None
    workspace_id: uuid.UUID
    project_id: uuid.UUID | None = None
    user_id: uuid.UUID
    ai_provider_id: uuid.UUID | None = None
    parent_conversation_id: uuid.UUID | None = None
    branch_from_message_id: uuid.UUID | None = None
    branch_depth: int
    settings: dict
    message_count: int
    total_tokens_used: int
    total_cost_usd: float
    is_pinned: bool
    pinned_at: datetime | None = None
    last_message_at: datetime | None = None
    last_message_preview: str | None = None


class ConversationsPublic(SQLModel):
    data: list[ConversationPublic]
    count: int


# Conversation Share Link
class ConversationShareBase(SQLModel):
    permission: str = Field(default="view", pattern="^(view|edit)$", description="Share permission")
    expires_at: datetime | None = Field(default=None, description="Share link expiration")


class ConversationShareCreate(ConversationShareBase):
    conversation_id: uuid.UUID


class ConversationShare(ConversationShareBase, Base, table=True):
    """Shareable links for conversations."""

    __tablename__ = "conversation_shares"
    __rls_policy_name__ = "conversation_shares_rls_policy"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    permission: Mapped[str] = mapped_column(String(10), default="view", nullable=False)
    token: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    access_count: Mapped[int] = mapped_column(default=0, nullable=False)
    last_accessed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    conversation: Mapped["Conversation"] = relationship("Conversation", lazy="selectin")
    created_by: Mapped["User"] = relationship("User", foreign_keys=[created_by_id], lazy="selectin")

    __table_args__ = (
        Index("ix_conversation_shares_conversation", "conversation_id"),
        Index("ix_conversation_shares_token", "token", unique=True),
    )

    def __repr__(self) -> str:
        return f"<ConversationShare(id={self.id}, conversation_id={self.conversation_id})>"


class ConversationSharePublic(ConversationShareBase):
    id: uuid.UUID
    created_at: datetime | None = None
    conversation_id: uuid.UUID
    token: str
    access_count: int
    last_accessed_at: datetime | None = None