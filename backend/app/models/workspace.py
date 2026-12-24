"""
Workspace and WorkspaceMember models for NexaAI Workspace.

Provides multi-tenancy support with workspaces, membership roles,
and invitations.
"""

import uuid
from datetime import UTC, datetime
from enum import Enum as PyEnum
from typing import TYPE_CHECKING, Optional

from pydantic import EmailStr
from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlmodel import Field, Relationship, SQLModel

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.project import Project
    from app.models.conversation import Conversation
    from app.models.ai_provider import AIProvider
    from app.models.file import File
    from app.models.usage import UsageRecord
    from app.models.billing import Subscription
    from app.models.audit import AuditLog


class WorkspaceRole(str, PyEnum):
    """Workspace member roles with increasing permissions."""

    OWNER = "owner"           # Full access, can delete workspace, manage billing
    ADMIN = "admin"           # Manage members, projects, providers, settings
    MEMBER = "member"         # Create/use projects, conversations, files
    VIEWER = "viewer"         # Read-only access to projects and conversations
    GUEST = "guest"           # Limited access to specific projects only


class WorkspacePlan(str, PyEnum):
    """Workspace subscription plan tiers."""

    FREE = "free"
    STARTER = "starter"
    PROFESSIONAL = "professional"
    ENTERPRISE = "enterprise"


class WorkspaceStatus(str, PyEnum):
    """Workspace lifecycle status."""

    ACTIVE = "active"
    SUSPENDED = "suspended"
    ARCHIVED = "archived"
    DELETED = "deleted"


# Shared properties
class WorkspaceBase(SQLModel):
    name: str = Field(min_length=1, max_length=100, description="Workspace display name")
    slug: str = Field(
        min_length=3,
        max_length=50,
        pattern=r"^[a-z0-9-]+$",
        description="URL-friendly workspace identifier",
    )
    description: str | None = Field(default=None, max_length=500, description="Workspace description")
    avatar_url: str | None = Field(default=None, max_length=512, description="Workspace avatar image URL")
    plan: WorkspacePlan = Field(default=WorkspacePlan.FREE, description="Current subscription plan")
    status: WorkspaceStatus = Field(default=WorkspaceStatus.ACTIVE, description="Workspace status")


# Properties to receive via API on creation
class WorkspaceCreate(WorkspaceBase):
    pass


# Properties to receive via API on update
class WorkspaceUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    avatar_url: str | None = Field(default=None, max_length=512)
    plan: WorkspacePlan | None = None
    status: WorkspaceStatus | None = None


# Database model
class Workspace(WorkspaceBase, Base, table=True):
    """Workspace model for multi-tenancy."""

    __tablename__ = "workspaces"
    __rls_policy_name__ = "workspaces_rls_policy"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    slug: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    avatar_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    plan: Mapped[WorkspacePlan] = mapped_column(
        Enum(WorkspacePlan, name="workspace_plan_enum", create_constraint=True),
        default=WorkspacePlan.FREE,
        nullable=False,
    )
    status: Mapped[WorkspaceStatus] = mapped_column(
        Enum(WorkspaceStatus, name="workspace_status_enum", create_constraint=True),
        default=WorkspaceStatus.ACTIVE,
        nullable=False,
    )

    # Owner reference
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
        comment="Workspace settings: branding, features, limits, etc.",
    )

    # Usage limits (enforced by plan)
    max_members: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    max_projects: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    max_storage_gb: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    max_api_calls_per_month: Mapped[int] = mapped_column(Integer, default=10000, nullable=False)

    # Billing
    stripe_customer_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, unique=True)
    stripe_subscription_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Trial
    trial_ends_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    owner: Mapped["User"] = relationship(
        "User",
        back_populates="owned_workspaces",
        foreign_keys=[owner_id],
        lazy="selectin",
    )
    members: Mapped[list["WorkspaceMember"]] = relationship(
        "WorkspaceMember",
        back_populates="workspace",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    projects: Mapped[list["Project"]] = relationship(
        "Project",
        back_populates="workspace",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    conversations: Mapped[list["Conversation"]] = relationship(
        "Conversation",
        back_populates="workspace",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    ai_providers: Mapped[list["AIProvider"]] = relationship(
        "AIProvider",
        back_populates="workspace",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    files: Mapped[list["File"]] = relationship(
        "File",
        back_populates="workspace",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    usage_records: Mapped[list["UsageRecord"]] = relationship(
        "UsageRecord",
        back_populates="workspace",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    subscriptions: Mapped[list["Subscription"]] = relationship(
        "Subscription",
        back_populates="workspace",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    audit_logs: Mapped[list["AuditLog"]] = relationship(
        "AuditLog",
        back_populates="workspace",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    # Table constraints and indexes
    __table_args__ = (
        Index("ix_workspaces_owner_id", "owner_id"),
        Index("ix_workspaces_status_plan", "status", "plan"),
        Index("ix_workspaces_created_at", "created_at"),
        UniqueConstraint("slug", name="uq_workspaces_slug"),
    )

    def __repr__(self) -> str:
        return f"<Workspace(id={self.id}, name={self.name}, slug={self.slug}, plan={self.plan})>"


# Properties to return via API
class WorkspacePublic(WorkspaceBase):
    id: uuid.UUID
    created_at: datetime | None = None
    updated_at: datetime | None = None
    owner_id: uuid.UUID
    status: WorkspaceStatus
    settings: dict
    max_members: int
    max_projects: int
    max_storage_gb: int
    max_api_calls_per_month: int
    trial_ends_at: datetime | None = None


# Workspace Member
class WorkspaceMemberBase(SQLModel):
    role: WorkspaceRole = Field(default=WorkspaceRole.MEMBER, description="Member role in workspace")
    is_active: bool = Field(default=True, description="Whether membership is active")


class WorkspaceMemberCreate(WorkspaceMemberBase):
    user_id: uuid.UUID
    workspace_id: uuid.UUID
    invited_by_id: uuid.UUID | None = None


class WorkspaceMemberUpdate(SQLModel):
    role: WorkspaceRole | None = None
    is_active: bool | None = None


class WorkspaceMember(WorkspaceMemberBase, Base, table=True):
    """Workspace membership with role-based access control."""

    __tablename__ = "workspace_members"
    __rls_policy_name__ = "workspace_members_rls_policy"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[WorkspaceRole] = mapped_column(
        Enum(WorkspaceRole, name="workspace_role_enum", create_constraint=True),
        default=WorkspaceRole.MEMBER,
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Invitation tracking
    invited_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    invited_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    accepted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    user: Mapped["User"] = relationship(
        "User",
        back_populates="workspace_memberships",
        foreign_keys=[user_id],
        lazy="selectin",
    )
    workspace: Mapped["Workspace"] = relationship(
        "Workspace",
        back_populates="members",
        lazy="selectin",
    )
    invited_by: Mapped[Optional["User"]] = relationship(
        "User",
        foreign_keys=[invited_by_id],
        lazy="selectin",
    )

    # Table constraints and indexes
    __table_args__ = (
        Index("ix_workspace_members_user_workspace", "user_id", "workspace_id", unique=True),
        Index("ix_workspace_members_workspace_role", "workspace_id", "role"),
        Index("ix_workspace_members_active", "workspace_id", "is_active"),
        UniqueConstraint("user_id", "workspace_id", name="uq_workspace_members_user_workspace"),
    )

    def __repr__(self) -> str:
        return f"<WorkspaceMember(user_id={self.user_id}, workspace_id={self.workspace_id}, role={self.role})>"


class WorkspaceMemberPublic(WorkspaceMemberBase):
    id: uuid.UUID
    created_at: datetime | None = None
    updated_at: datetime | None = None
    user_id: uuid.UUID
    workspace_id: uuid.UUID
    role: WorkspaceRole
    invited_by_id: uuid.UUID | None = None
    invited_at: datetime
    accepted_at: datetime | None = None
    user: UserPublic | None = None  # Populated when needed


class WorkspaceMembersPublic(SQLModel):
    data: list[WorkspaceMemberPublic]
    count: int


# Workspace Invitation
class WorkspaceInvitationBase(SQLModel):
    email: EmailStr = Field(max_length=255, description="Email to invite")
    role: WorkspaceRole = Field(default=WorkspaceRole.MEMBER, description="Role for the invited user")
    message: str | None = Field(default=None, max_length=500, description="Personal message")


class WorkspaceInvitationCreate(WorkspaceInvitationBase):
    workspace_id: uuid.UUID


class WorkspaceInvitationUpdate(SQLModel):
    role: WorkspaceRole | None = None
    status: str | None = None  # pending, accepted, declined, expired


class WorkspaceInvitation(WorkspaceInvitationBase, Base, table=True):
    """Workspace invitation for new members."""

    __tablename__ = "workspace_invitations"
    __rls_policy_name__ = "workspace_invitations_rls_policy"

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
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    role: Mapped[WorkspaceRole] = mapped_column(
        Enum(WorkspaceRole, name="workspace_role_enum", create_constraint=True),
        default=WorkspaceRole.MEMBER,
        nullable=False,
    )
    message: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)  # pending, accepted, declined, expired

    invited_by_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    token: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    accepted_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Relationships
    workspace: Mapped["Workspace"] = relationship("Workspace", lazy="selectin")
    invited_by: Mapped["User"] = relationship("User", foreign_keys=[invited_by_id], lazy="selectin")
    accepted_by: Mapped[Optional["User"]] = relationship("User", foreign_keys=[accepted_by_id], lazy="selectin")

    __table_args__ = (
        Index("ix_workspace_invitations_workspace_email", "workspace_id", "email", unique=True),
        Index("ix_workspace_invitations_token", "token", unique=True),
        Index("ix_workspace_invitations_status_expires", "status", "expires_at"),
    )

    def __repr__(self) -> str:
        return f"<WorkspaceInvitation(id={self.id}, workspace_id={self.workspace_id}, email={self.email}, status={self.status})>"


class WorkspaceInvitationPublic(WorkspaceInvitationBase):
    id: uuid.UUID
    created_at: datetime | None = None
    workspace_id: uuid.UUID
    status: str
    invited_by_id: uuid.UUID
    expires_at: datetime
    accepted_at: datetime | None = None