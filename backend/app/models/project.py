"""
Project model for NexaAI Workspace.

Projects are containers within workspaces that group related
conversations, files, and AI configurations.
"""

import uuid
from datetime import UTC, datetime
from enum import Enum as PyEnum
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlmodel import Field, Relationship, SQLModel

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.workspace import Workspace
    from app.models.conversation import Conversation
    from app.models.file import File
    from app.models.ai_provider import AIProvider
    from app.models.audit import AuditLog


class ProjectStatus(str, PyEnum):
    """Project lifecycle status."""

    ACTIVE = "active"
    ARCHIVED = "archived"
    DELETED = "deleted"


class ProjectVisibility(str, PyEnum):
    """Project visibility within workspace."""

    PRIVATE = "private"      # Only explicit members
    WORKSPACE = "workspace"  # All workspace members can view
    PUBLIC = "public"        # Publicly accessible (if workspace allows)


# Shared properties
class ProjectBase(SQLModel):
    name: str = Field(min_length=1, max_length=100, description="Project display name")
    description: str | None = Field(default=None, max_length=1000, description="Project description")
    status: ProjectStatus = Field(default=ProjectStatus.ACTIVE, description="Project status")
    visibility: ProjectVisibility = Field(
        default=ProjectVisibility.PRIVATE,
        description="Project visibility within workspace",
    )
    icon: str | None = Field(default=None, max_length=50, description="Icon identifier (emoji or lucide name)")
    color: str | None = Field(default=None, max_length=7, pattern=r"^#[0-9a-fA-F]{6}$", description="Hex color code")


# Properties to receive via API on creation
class ProjectCreate(ProjectBase):
    workspace_id: uuid.UUID


# Properties to receive via API on update
class ProjectUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    status: ProjectStatus | None = None
    visibility: ProjectVisibility | None = None
    icon: str | None = Field(default=None, max_length=50)
    color: str | None = Field(default=None, max_length=7)
    settings: dict | None = None


# Database model
class Project(ProjectBase, Base, table=True):
    """Project model for organizing work within a workspace."""

    __tablename__ = "projects"
    __rls_policy_name__ = "projects_rls_policy"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[ProjectStatus] = mapped_column(
        Enum(ProjectStatus, name="project_status_enum", create_constraint=True),
        default=ProjectStatus.ACTIVE,
        nullable=False,
    )
    visibility: Mapped[ProjectVisibility] = mapped_column(
        Enum(ProjectVisibility, name="project_visibility_enum", create_constraint=True),
        default=ProjectVisibility.PRIVATE,
        nullable=False,
    )
    icon: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    color: Mapped[Optional[str]] = mapped_column(String(7), nullable=True)

    # Foreign keys
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    # Settings (JSONB for flexibility)
    settings: Mapped[dict] = mapped_column(
        default=dict,
        nullable=False,
        comment="Project settings: default model, temperature, system prompt, etc.",
    )

    # Default AI provider for this project
    default_ai_provider_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("ai_providers.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Statistics (denormalized for performance)
    conversation_count: Mapped[int] = mapped_column(default=0, nullable=False)
    message_count: Mapped[int] = mapped_column(default=0, nullable=False)
    file_count: Mapped[int] = mapped_column(default=0, nullable=False)
    total_tokens_used: Mapped[int] = mapped_column(default=0, nullable=False)
    total_cost_usd: Mapped[float] = mapped_column(default=0.0, nullable=False)

    # Relationships
    workspace: Mapped["Workspace"] = relationship(
        "Workspace",
        back_populates="projects",
        lazy="selectin",
    )
    owner: Mapped["User"] = relationship(
        "User",
        back_populates="projects",
        foreign_keys=[owner_id],
        lazy="selectin",
    )
    conversations: Mapped[list["Conversation"]] = relationship(
        "Conversation",
        back_populates="project",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    files: Mapped[list["File"]] = relationship(
        "File",
        back_populates="project",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    default_ai_provider: Mapped[Optional["AIProvider"]] = relationship(
        "AIProvider",
        foreign_keys=[default_ai_provider_id],
        lazy="selectin",
    )
    audit_logs: Mapped[list["AuditLog"]] = relationship(
        "AuditLog",
        back_populates="project",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    # Table constraints and indexes
    __table_args__ = (
        Index("ix_projects_workspace_status", "workspace_id", "status"),
        Index("ix_projects_workspace_visibility", "workspace_id", "visibility"),
        Index("ix_projects_owner_id", "owner_id"),
        Index("ix_projects_created_at", "created_at"),
        UniqueConstraint("workspace_id", "name", name="uq_projects_workspace_name"),
    )

    def __repr__(self) -> str:
        return f"<Project(id={self.id}, name={self.name}, workspace_id={self.workspace_id})>"


# Properties to return via API
class ProjectPublic(ProjectBase):
    id: uuid.UUID
    created_at: datetime | None = None
    updated_at: datetime | None = None
    workspace_id: uuid.UUID
    owner_id: uuid.UUID
    settings: dict
    default_ai_provider_id: uuid.UUID | None = None
    conversation_count: int
    message_count: int
    file_count: int
    total_tokens_used: int
    total_cost_usd: float


class ProjectsPublic(SQLModel):
    data: list[ProjectPublic]
    count: int