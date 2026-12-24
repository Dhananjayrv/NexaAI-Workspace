"""
Message model for NexaAI Workspace.

Extends Repo A's Message with citations, tool calls,
attachments, and rich metadata for RAG and agent workflows.
"""

import uuid
from datetime import UTC, datetime
from enum import Enum as PyEnum
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlmodel import Field, Relationship, SQLModel

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.workspace import Workspace
    from app.models.conversation import Conversation
    from app.models.file import File
    from app.models.ai_provider import AIProvider


class MessageRole(str, PyEnum):
    """Message role in conversation."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"
    FUNCTION = "function"  # Legacy OpenAI function calling


class MessageStatus(str, PyEnum):
    """Message processing status."""

    PENDING = "pending"          # Queued for generation
    STREAMING = "streaming"      # Currently streaming
    COMPLETED = "completed"      # Successfully completed
    FAILED = "failed"            # Generation failed
    CANCELLED = "cancelled"      # Cancelled by user
    EDITED = "edited"            # User edited after generation


class MessageType(str, PyEnum):
    """Message content type."""

    TEXT = "text"
    IMAGE = "image"
    AUDIO = "audio"
    VIDEO = "video"
    FILE = "file"
    CODE = "code"
    MARKDOWN = "markdown"
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"


# Citation model (embedded in message metadata)
class CitationBase(SQLModel):
    """Citation/reference for RAG responses."""

    document_id: uuid.UUID = Field(description="Referenced document chunk ID")
    document_title: str | None = Field(default=None, max_length=200, description="Document title for display")
    chunk_index: int = Field(description="Index of chunk within document")
    content: str = Field(max_length=2000, description="Relevant excerpt from chunk")
    score: float = Field(ge=0.0, le=1.0, description="Relevance score")
    start_char: int | None = Field(default=None, description="Start character in chunk")
    end_char: int | None = Field(default=None, description="End character in chunk")


# Tool call model (embedded in message metadata)
class ToolCallBase(SQLModel):
    """Tool/function call made by assistant."""

    id: str = Field(description="Tool call ID from provider")
    name: str = Field(max_length=100, description="Tool/function name")
    arguments: dict = Field(description="Tool arguments as JSON")
    result: dict | None = Field(default=None, description="Tool execution result")
    error: str | None = Field(default=None, description="Error message if tool failed")
    duration_ms: int | None = Field(default=None, description="Execution time in milliseconds")


# Shared properties
class MessageBase(SQLModel):
    role: MessageRole = Field(description="Message role")
    content: str | None = Field(default=None, description="Message text content")
    status: MessageStatus = Field(default=MessageStatus.PENDING, description="Processing status")
    message_type: MessageType = Field(default=MessageType.TEXT, description="Content type")


# Properties to receive via API on creation
class MessageCreate(MessageBase):
    conversation_id: uuid.UUID
    parent_message_id: uuid.UUID | None = None
    metadata: dict | None = None
    citations: list[CitationBase] | None = None
    tool_calls: list[ToolCallBase] | None = None


# Properties to receive via API on update
class MessageUpdate(SQLModel):
    content: str | None = None
    status: MessageStatus | None = None
    metadata: dict | None = None
    citations: list[CitationBase] | None = None
    tool_calls: list[ToolCallBase] | None = None


# Database model
class Message(MessageBase, Base, table=True):
    """Message model with citations, tool calls, and rich metadata."""

    __tablename__ = "messages"
    __rls_policy_name__ = "messages_rls_policy"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    role: Mapped[MessageRole] = mapped_column(
        Enum(MessageRole, name="message_role_enum", create_constraint=True),
        nullable=False,
    )
    content: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[MessageStatus] = mapped_column(
        Enum(MessageStatus, name="message_status_enum", create_constraint=True),
        default=MessageStatus.PENDING,
        nullable=False,
    )
    message_type: Mapped[MessageType] = mapped_column(
        Enum(MessageType, name="message_type_enum", create_constraint=True),
        default=MessageType.TEXT,
        nullable=False,
    )

    # Foreign keys
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    ai_provider_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("ai_providers.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Threading (for branching/editing)
    parent_message_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("messages.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    edit_version: Mapped[int] = mapped_column(default=0, nullable=False)
    is_edited: Mapped[bool] = mapped_column(default=False, nullable=False)

    # Rich metadata (JSONB for flexibility)
    metadata: Mapped[dict] = mapped_column(
        JSONB,
        default=dict,
        nullable=False,
        comment="Extended metadata: model params, finish reason, tokens, etc.",
    )

    # Citations for RAG (stored as JSONB array)
    citations: Mapped[list[dict]] = mapped_column(
        JSONB,
        default=list,
        nullable=False,
        comment="RAG citations: document references with scores",
    )

    # Tool calls for agent workflows
    tool_calls: Mapped[list[dict]] = mapped_column(
        JSONB,
        default=list,
        nullable=False,
        comment="Tool/function calls made by assistant",
    )

    # Token usage (for billing/analytics)
    prompt_tokens: Mapped[int] = mapped_column(default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(default=0, nullable=False)
    total_tokens: Mapped[int] = mapped_column(default=0, nullable=False)
    cost_usd: Mapped[float] = mapped_column(default=0.0, nullable=False)

    # Model info
    model_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    model_provider: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Generation metadata
    finish_reason: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    generation_time_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Relationships
    conversation: Mapped["Conversation"] = relationship(
        "Conversation",
        back_populates="messages",
        lazy="selectin",
    )
    user: Mapped[Optional["User"]] = relationship(
        "User",
        back_populates="messages",
        lazy="selectin",
    )
    ai_provider: Mapped[Optional["AIProvider"]] = relationship(
        "AIProvider",
        lazy="selectin",
    )
    parent_message: Mapped[Optional["Message"]] = relationship(
        "Message",
        remote_side=[id],
        backref="child_messages",
        lazy="selectin",
    )
    files: Mapped[list["File"]] = relationship(
        "File",
        back_populates="message",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    # Table constraints and indexes
    __table_args__ = (
        Index("ix_messages_conversation_created", "conversation_id", "created_at"),
        Index("ix_messages_conversation_role", "conversation_id", "role"),
        Index("ix_messages_user_created", "user_id", "created_at"),
        Index("ix_messages_status", "status"),
        Index("ix_messages_parent", "parent_message_id"),
        Index("ix_messages_ai_provider", "ai_provider_id"),
    )

    def __repr__(self) -> str:
        return f"<Message(id={self.id}, role={self.role}, conversation_id={self.conversation_id})>"


# Properties to return via API
class MessagePublic(MessageBase):
    id: uuid.UUID
    created_at: datetime | None = None
    updated_at: datetime | None = None
    conversation_id: uuid.UUID
    user_id: uuid.UUID | None = None
    ai_provider_id: uuid.UUID | None = None
    parent_message_id: uuid.UUID | None = None
    edit_version: int
    is_edited: bool
    metadata: dict
    citations: list[dict]
    tool_calls: list[dict]
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cost_usd: float
    model_name: str | None = None
    model_provider: str | None = None
    finish_reason: str | None = None
    generation_time_ms: int | None = None


class MessagesPublic(SQLModel):
    data: list[MessagePublic]
    count: int


# Message Reaction (for thumbs up/down, etc.)
class MessageReactionBase(SQLModel):
    reaction: str = Field(max_length=50, description="Reaction type (like, dislike, helpful, etc.)")


class MessageReactionCreate(MessageReactionBase):
    message_id: uuid.UUID


class MessageReaction(MessageReactionBase, Base, table=True):
    """User reactions to messages."""

    __tablename__ = "message_reactions"
    __rls_policy_name__ = "message_reactions_rls_policy"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    message_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("messages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reaction: Mapped[str] = mapped_column(String(50), nullable=False)

    # Relationships
    message: Mapped["Message"] = relationship("Message", lazy="selectin")
    user: Mapped["User"] = relationship("User", lazy="selectin")

    __table_args__ = (
        Index("ix_message_reactions_message_user", "message_id", "user_id", unique=True),
        Index("ix_message_reactions_reaction", "reaction"),
        UniqueConstraint("message_id", "user_id", "reaction", name="uq_message_reactions_message_user_reaction"),
    )

    def __repr__(self) -> str:
        return f"<MessageReaction(message_id={self.message_id}, user_id={self.user_id}, reaction={self.reaction})>"


class MessageReactionPublic(MessageReactionBase):
    id: uuid.UUID
    created_at: datetime | None = None
    message_id: uuid.UUID
    user_id: uuid.UUID