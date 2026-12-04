"""
Audit log model for NexaAI Workspace.

Provides comprehensive audit trail for compliance, security monitoring,
and debugging. Immutable append-only log with structured event data.
"""

import uuid
from datetime import UTC, datetime
from enum import Enum as PyEnum
from typing import TYPE_CHECKING, Optional

from sqlalchemy import DateTime, Enum, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlmodel import Field, Relationship, SQLModel

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.workspace import Workspace
    from app.models.project import Project
    from app.models.conversation import Conversation


class AuditAction(str, PyEnum):
    """Standardized audit action categories."""

    # Authentication
    LOGIN = "login"
    LOGOUT = "logout"
    LOGIN_FAILED = "login_failed"
    PASSWORD_CHANGED = "password_changed"
    PASSWORD_RESET_REQUESTED = "password_reset_requested"
    PASSWORD_RESET_COMPLETED = "password_reset_completed"
    MFA_ENABLED = "mfa_enabled"
    MFA_DISABLED = "mfa_disabled"
    MFA_CHALLENGED = "mfa_challenged"

    # User management
    USER_CREATED = "user_created"
    USER_UPDATED = "user_updated"
    USER_DELETED = "user_deleted"
    USER_SUSPENDED = "user_suspended"
    USER_REACTIVATED = "user_reactivated"
    USER_ROLE_CHANGED = "user_role_changed"

    # Workspace management
    WORKSPACE_CREATED = "workspace_created"
    WORKSPACE_UPDATED = "workspace_updated"
    WORKSPACE_DELETED = "workspace_deleted"
    WORKSPACE_ARCHIVED = "workspace_archived"
    WORKSPACE_RESTORED = "workspace_restored"
    WORKSPACE_SETTINGS_CHANGED = "workspace_settings_changed"
    WORKSPACE_PLAN_CHANGED = "workspace_plan_changed"

    # Workspace membership
    MEMBER_INVITED = "member_invited"
    MEMBER_JOINED = "member_joined"
    MEMBER_REMOVED = "member_removed"
    MEMBER_ROLE_CHANGED = "member_role_changed"
    MEMBER_SUSPENDED = "member_suspended"
    MEMBER_REACTIVATED = "member_reactivated"
    INVITATION_ACCEPTED = "invitation_accepted"
    INVITATION_DECLINED = "invitation_declined"
    INVITATION_REVOKED = "invitation_revoked"

    # Project management
    PROJECT_CREATED = "project_created"
    PROJECT_UPDATED = "project_updated"
    PROJECT_DELETED = "project_deleted"
    PROJECT_ARCHIVED = "project_archived"
    PROJECT_RESTORED = "project_restored"
    PROJECT_VISIBILITY_CHANGED = "project_visibility_changed"
    PROJECT_SETTINGS_CHANGED = "project_settings_changed"

    # Conversation management
    CONVERSATION_CREATED = "conversation_created"
    CONVERSATION_UPDATED = "conversation_updated"
    CONVERSATION_DELETED = "conversation_deleted"
    CONVERSATION_ARCHIVED = "conversation_archived"
    CONVERSATION_PINNED = "conversation_pinned"
    CONVERSATION_UNPINNED = "conversation_unpinned"
    CONVERSATION_SHARED = "conversation_shared"
    CONVERSATION_UNSHARED = "conversation_unshared"
    CONVERSATION_BRANCHED = "conversation_branched"

    # Message management
    MESSAGE_CREATED = "message_created"
    MESSAGE_UPDATED = "message_updated"
    MESSAGE_DELETED = "message_deleted"
    MESSAGE_REACTION_ADDED = "message_reaction_added"
    MESSAGE_REACTION_REMOVED = "message_reaction_removed"

    # AI Provider management
    AI_PROVIDER_CREATED = "ai_provider_created"
    AI_PROVIDER_UPDATED = "ai_provider_updated"
    AI_PROVIDER_DELETED = "ai_provider_deleted"
    AI_PROVIDER_TESTED = "ai_provider_tested"
    AI_PROVIDER_SET_DEFAULT = "ai_provider_set_default"

    # File management
    FILE_UPLOADED = "file_uploaded"
    FILE_DOWNLOADED = "file_downloaded"
    FILE_DELETED = "file_deleted"
    FILE_PROCESSED = "file_processed"
    FILE_SHARED = "file_shared"
    FILE_UNSHARED = "file_unshared"

    # Document/RAG management
    DOCUMENT_CREATED = "document_created"
    DOCUMENT_UPDATED = "document_updated"
    DOCUMENT_DELETED = "document_deleted"
    DOCUMENT_INDEXED = "document_indexed"
    DOCUMENT_REINDEXED = "document_reindexed"
    RAG_QUERY_EXECUTED = "rag_query_executed"

    # API Key management
    API_KEY_CREATED = "api_key_created"
    API_KEY_UPDATED = "api_key_updated"
    API_KEY_REVOKED = "api_key_revoked"
    API_KEY_USED = "api_key_used"
    API_KEY_EXPIRED = "api_key_expired"

    # Billing
    SUBSCRIPTION_CREATED = "subscription_created"
    SUBSCRIPTION_UPDATED = "subscription_updated"
    SUBSCRIPTION_CANCELED = "subscription_canceled"
    SUBSCRIPTION_RENEWED = "subscription_renewed"
    PAYMENT_SUCCEEDED = "payment_succeeded"
    PAYMENT_FAILED = "payment_failed"
    INVOICE_CREATED = "invoice_created"
    INVOICE_PAID = "invoice_paid"
    PLAN_CHANGED = "plan_changed"

    # Settings & Configuration
    SETTINGS_CHANGED = "settings_changed"
    PREFERENCES_UPDATED = "preferences_updated"
    INTEGRATION_CONNECTED = "integration_connected"
    INTEGRATION_DISCONNECTED = "integration_disconnected"
    WEBHOOK_REGISTERED = "webhook_registered"
    WEBHOOK_UNREGISTERED = "webhook_unregistered"

    # Security
    SUSPICIOUS_ACTIVITY = "suspicious_activity"
    RATE_LIMIT_EXCEEDED = "rate_limit_exceeded"
    PERMISSION_DENIED = "permission_denied"
    DATA_EXPORT_REQUESTED = "data_export_requested"
    DATA_EXPORT_COMPLETED = "data_export_completed"
    DATA_DELETION_REQUESTED = "data_deletion_requested"
    DATA_DELETION_COMPLETED = "data_deletion_completed"

    # System
    SYSTEM_ERROR = "system_error"
    SYSTEM_MAINTENANCE = "system_maintenance"
    FEATURE_FLAG_CHANGED = "feature_flag_changed"


class AuditSeverity(str, PyEnum):
    """Audit event severity levels."""

    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


# Shared properties
class AuditLogBase(SQLModel):
    action: AuditAction = Field(description="Action performed")
    severity: AuditSeverity = Field(default=AuditSeverity.INFO, description="Event severity")
    description: str | None = Field(default=None, max_length=500, description="Human-readable description")
    metadata: dict | None = Field(default=None, description="Structured event metadata")


# Properties to receive via API (for manual logging)
class AuditLogCreate(AuditLogBase):
    workspace_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    conversation_id: uuid.UUID | None = None
    user_id: uuid.UUID | None = None
    actor_id: uuid.UUID | None = None  # Who performed the action (may differ from user_id)
    actor_type: str = Field(default="user", max_length=50, description="Actor type: user, system, api_key, webhook")
    actor_ip: str | None = Field(default=None, max_length=45, description="Actor IP address")
    actor_user_agent: str | None = Field(default=None, max_length=500, description="Actor user agent")
    resource_type: str | None = Field(default=None, max_length=100, description="Resource type affected")
    resource_id: str | None = Field(default=None, max_length=100, description="Resource ID affected")
    old_values: dict | None = None
    new_values: dict | None = None
    request_id: str | None = Field(default=None, max_length=100, description="Correlation request ID")
    session_id: str | None = Field(default=None, max_length=100, description="Session ID")


# Database model (immutable - no update)
class AuditLog(AuditLogBase, Base, table=True):
    """Immutable audit log for compliance and security monitoring."""

    __tablename__ = "audit_logs"
    __rls_policy_name__ = "audit_logs_rls_policy"

    # No updated_at for audit logs - they are immutable
    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    action: Mapped[AuditAction] = mapped_column(
        Enum(AuditAction, name="audit_action_enum", create_constraint=True),
        nullable=False,
    )
    severity: Mapped[AuditSeverity] = mapped_column(
        Enum(AuditSeverity, name="audit_severity_enum", create_constraint=True),
        default=AuditSeverity.INFO,
        nullable=False,
    )
    description: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    metadata: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    # Context
    workspace_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="SET NULL"),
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

    # Actor (who performed the action)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    actor_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
        comment="Actor identifier (user_id, api_key_id, system, etc.)",
    )
    actor_type: Mapped[str] = mapped_column(String(50), default="user", nullable=False)
    actor_ip: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    actor_user_agent: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # Resource affected
    resource_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    resource_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # Change tracking
    old_values: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    new_values: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)

    # Correlation
    request_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    session_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)

    # Relationships
    workspace: Mapped[Optional["Workspace"]] = relationship("Workspace", back_populates="audit_logs", lazy="selectin")
    project: Mapped[Optional["Project"]] = relationship("Project", back_populates="audit_logs", lazy="selectin")
    conversation: Mapped[Optional["Conversation"]] = relationship("Conversation", back_populates="audit_logs", lazy="selectin")
    user: Mapped[Optional["User"]] = relationship("User", back_populates="audit_logs", lazy="selectin")

    # Table constraints and indexes
    __table_args__ = (
        Index("ix_audit_logs_workspace_created", "workspace_id", "created_at"),
        Index("ix_audit_logs_user_created", "user_id", "created_at"),
        Index("ix_audit_logs_action_created", "action", "created_at"),
        Index("ix_audit_logs_severity_created", "severity", "created_at"),
        Index("ix_audit_logs_resource", "resource_type", "resource_id"),
        Index("ix_audit_logs_request_id", "request_id"),
        Index("ix_audit_logs_actor", "actor_type", "actor_id"),
    )

    def __repr__(self) -> str:
        return f"<AuditLog(id={self.id}, action={self.action}, workspace_id={self.workspace_id}, user_id={self.user_id})>"


class AuditLogPublic(AuditLogBase):
    id: uuid.UUID
    created_at: datetime | None = None
    workspace_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    conversation_id: uuid.UUID | None = None
    user_id: uuid.UUID | None = None
    actor_id: uuid.UUID | None = None
    actor_type: str
    actor_ip: str | None = None
    resource_type: str | None = None
    resource_id: str | None = None
    old_values: dict | None = None
    new_values: dict | None = None
    request_id: str | None = None
    session_id: str | None = None


class AuditLogsPublic(SQLModel):
    data: list[AuditLogPublic]
    count: int


# Audit Log Query Helper (for building filters)
class AuditLogFilter(SQLModel):
    """Filter parameters for audit log queries."""

    workspace_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    conversation_id: uuid.UUID | None = None
    user_id: uuid.UUID | None = None
    actor_id: uuid.UUID | None = None
    actor_type: str | None = None
    action: AuditAction | None = None
    severity: AuditSeverity | None = None
    resource_type: str | None = None
    resource_id: str | None = None
    request_id: str | None = None
    session_id: str | None = None
    start_date: datetime | None = None
    end_date: datetime | None = None
    limit: int = Field(default=100, ge=1, le=1000)
    offset: int = Field(default=0, ge=0)


# Export format for compliance
class AuditLogExport(SQLModel):
    """Audit log export format."""

    logs: list[AuditLogPublic]
    total_count: int
    filter_applied: AuditLogFilter
    exported_at: datetime
    exported_by: str  # User ID or "system"