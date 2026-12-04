"""
Initial unified schema for NexaAI Workspace.

Revision ID: 001_initial_schema
Revises:
Create Date: 2024-01-15 00:00:00.000000

This migration creates the complete database schema including:
- User authentication and profiles
- Workspace multi-tenancy with memberships and invitations
- Project management
- Conversations and messages with citations/tool calls
- AI Provider configurations
- File storage, documents, and RAG chunks with pgvector
- Usage tracking and API keys
- Billing (plans, subscriptions, invoices, events)
- Audit logging

Features:
- UUID primary keys
- Proper foreign keys with CASCADE/SET NULL
- Composite indexes for query patterns
- Row-Level Security (RLS) policies for multi-tenancy
- pgvector HNSW index for document chunk embeddings
- Enum types for constrained values
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID as PG_UUID

# revision identifiers, used by Alembic.
revision = "001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Enable required extensions
    op.execute('CREATE EXTENSION IF NOT EXISTS "uuid-ossp"')
    op.execute('CREATE EXTENSION IF NOT EXISTS "pgcrypto"')
    op.execute('CREATE EXTENSION IF NOT EXISTS "vector"')

    # ============================================================
    # ENUM TYPES
    # ============================================================

    # User enums (inline in tables)

    # Workspace enums
    workspace_role_enum = sa.Enum(
        "owner", "admin", "member", "viewer", "guest",
        name="workspace_role_enum", create_constraint=True
    )
    workspace_plan_enum = sa.Enum(
        "free", "starter", "professional", "enterprise",
        name="workspace_plan_enum", create_constraint=True
    )
    workspace_status_enum = sa.Enum(
        "active", "suspended", "archived", "deleted",
        name="workspace_status_enum", create_constraint=True
    )

    # Project enums
    project_status_enum = sa.Enum(
        "active", "archived", "deleted",
        name="project_status_enum", create_constraint=True
    )
    project_visibility_enum = sa.Enum(
        "private", "workspace", "public",
        name="project_visibility_enum", create_constraint=True
    )

    # Conversation enums
    conversation_status_enum = sa.Enum(
        "active", "archived", "deleted", "pinned",
        name="conversation_status_enum", create_constraint=True
    )
    conversation_mode_enum = sa.Enum(
        "chat", "completion", "agent", "rag",
        name="conversation_mode_enum", create_constraint=True
    )

    # Message enums
    message_role_enum = sa.Enum(
        "system", "user", "assistant", "tool", "function",
        name="message_role_enum", create_constraint=True
    )
    message_status_enum = sa.Enum(
        "pending", "streaming", "completed", "failed", "cancelled", "edited",
        name="message_status_enum", create_constraint=True
    )
    message_type_enum = sa.Enum(
        "text", "image", "audio", "video", "file", "code", "markdown",
        "tool_call", "tool_result",
        name="message_type_enum", create_constraint=True
    )

    # AI Provider enums
    ai_provider_type_enum = sa.Enum(
        "openai", "anthropic", "google", "mistral", "cohere",
        "together", "perplexity", "groq", "ollama", "custom",
        name="ai_provider_type_enum", create_constraint=True
    )
    ai_provider_status_enum = sa.Enum(
        "active", "inactive", "error", "deprecated",
        name="ai_provider_status_enum", create_constraint=True
    )
    model_capability_enum = sa.Enum(
        "chat", "completion", "embedding", "image_generation", "image_analysis",
        "audio_transcription", "audio_generation", "video_generation",
        "tool_calling", "vision", "reasoning",
        name="model_capability_enum", create_constraint=True
    )

    # File enums
    file_status_enum = sa.Enum(
        "uploading", "uploaded", "processing", "processed", "failed", "deleted",
        name="file_status_enum", create_constraint=True
    )
    file_type_enum = sa.Enum(
        "document", "image", "audio", "video", "archive", "code", "data", "other",
        name="file_type_enum", create_constraint=True
    )

    # Document enums
    document_status_enum = sa.Enum(
        "pending", "parsing", "chunking", "embedding", "indexed", "failed",
        name="document_status_enum", create_constraint=True
    )
    chunking_strategy_enum = sa.Enum(
        "fixed_size", "recursive", "semantic", "markdown", "code", "sentence", "paragraph",
        name="chunking_strategy_enum", create_constraint=True
    )

    # Usage enums
    usage_type_enum = sa.Enum(
        "chat_completion", "completion", "embedding", "image_generation", "image_analysis",
        "audio_transcription", "audio_generation", "video_generation", "moderation",
        "fine_tuning", "rag_query", "rag_indexing", "tool_call", "file_upload",
        "file_processing", "storage", "api_call",
        name="usage_type_enum", create_constraint=True
    )
    usage_aggregation_period_enum = sa.Enum(
        "minute", "hour", "day", "week", "month", "year",
        name="usage_aggregation_period_enum", create_constraint=True
    )

    # Billing enums
    billing_interval_enum = sa.Enum(
        "monthly", "yearly", "one_time",
        name="billing_interval_enum", create_constraint=True
    )
    subscription_status_enum = sa.Enum(
        "trialing", "active", "past_due", "canceled", "incomplete",
        "incomplete_expired", "paused", "unpaid",
        name="subscription_status_enum", create_constraint=True
    )
    billing_event_type_enum = sa.Enum(
        "subscription_created", "subscription_updated", "subscription_canceled",
        "subscription_renewed", "subscription_trial_started", "subscription_trial_ended",
        "payment_succeeded", "payment_failed", "payment_refunded",
        "invoice_created", "invoice_paid", "invoice_payment_failed",
        "credit_added", "credit_used", "usage_overage", "plan_changed", "quantity_changed",
        name="billing_event_type_enum", create_constraint=True
    )
    payment_provider_enum = sa.Enum(
        "stripe", "manual", "invoice",
        name="payment_provider_enum", create_constraint=True
    )

    # Audit enums
    audit_action_enum = sa.Enum(
        "login", "logout", "login_failed", "password_changed", "password_reset_requested",
        "password_reset_completed", "mfa_enabled", "mfa_disabled", "mfa_challenged",
        "user_created", "user_updated", "user_deleted", "user_suspended", "user_reactivated",
        "user_role_changed",
        "workspace_created", "workspace_updated", "workspace_deleted", "workspace_archived",
        "workspace_restored", "workspace_settings_changed", "workspace_plan_changed",
        "member_invited", "member_joined", "member_removed", "member_role_changed",
        "member_suspended", "member_reactivated", "invitation_accepted", "invitation_declined",
        "invitation_revoked",
        "project_created", "project_updated", "project_deleted", "project_archived",
        "project_restored", "project_visibility_changed", "project_settings_changed",
        "conversation_created", "conversation_updated", "conversation_deleted",
        "conversation_archived", "conversation_pinned", "conversation_unpinned",
        "conversation_shared", "conversation_unshared", "conversation_branched",
        "message_created", "message_updated", "message_deleted",
        "message_reaction_added", "message_reaction_removed",
        "ai_provider_created", "ai_provider_updated", "ai_provider_deleted",
        "ai_provider_tested", "ai_provider_set_default",
        "file_uploaded", "file_downloaded", "file_deleted", "file_processed",
        "file_shared", "file_unshared",
        "document_created", "document_updated", "document_deleted",
        "document_indexed", "document_reindexed", "rag_query_executed",
        "api_key_created", "api_key_updated", "api_key_revoked",
        "api_key_used", "api_key_expired",
        "subscription_created", "subscription_updated", "subscription_canceled",
        "subscription_renewed", "payment_succeeded", "payment_failed",
        "invoice_created", "invoice_paid", "plan_changed",
        "settings_changed", "preferences_updated", "integration_connected",
        "integration_disconnected", "webhook_registered", "webhook_unregistered",
        "suspicious_activity", "rate_limit_exceeded", "permission_denied",
        "data_export_requested", "data_export_completed", "data_deletion_requested",
        "data_deletion_completed",
        "system_error", "system_maintenance", "feature_flag_changed",
        name="audit_action_enum", create_constraint=True
    )
    audit_severity_enum = sa.Enum(
        "debug", "info", "warning", "error", "critical",
        name="audit_severity_enum", create_constraint=True
    )

    # Create all enums
    enums = [
        workspace_role_enum, workspace_plan_enum, workspace_status_enum,
        project_status_enum, project_visibility_enum,
        conversation_status_enum, conversation_mode_enum,
        message_role_enum, message_status_enum, message_type_enum,
        ai_provider_type_enum, ai_provider_status_enum, model_capability_enum,
        file_status_enum, file_type_enum,
        document_status_enum, chunking_strategy_enum,
        usage_type_enum, usage_aggregation_period_enum,
        billing_interval_enum, subscription_status_enum, billing_event_type_enum, payment_provider_enum,
        audit_action_enum, audit_severity_enum,
    ]
    for enum in enums:
        enum.create(op.get_bind(), checkfirst=True)

    # ============================================================
    # TABLES
    # ============================================================

    # ----- USERS -----
    op.create_table(
        "users",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True, default=sa.text("uuid_generate_v4()")),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("hashed_password", sa.String(255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, default=True),
        sa.Column("is_superuser", sa.Boolean(), nullable=False, default=False),
        sa.Column("full_name", sa.String(255), nullable=True),
        sa.Column("avatar_url", sa.String(512), nullable=True),
        sa.Column("locale", sa.String(10), nullable=False, default="en"),
        sa.Column("timezone", sa.String(50), nullable=False, default="UTC"),
        sa.Column("email_verified", sa.Boolean(), nullable=False, default=False),
        sa.Column("email_verification_token", sa.String(255), nullable=True),
        sa.Column("email_verification_expires", sa.DateTime(timezone=True), nullable=True),
        sa.Column("password_reset_token", sa.String(255), nullable=True),
        sa.Column("password_reset_expires", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_login_ip", sa.String(45), nullable=True),
        sa.Column("totp_secret", sa.String(255), nullable=True),
        sa.Column("totp_enabled", sa.Boolean(), nullable=False, default=False),
        sa.Column("backup_codes", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
    )
    op.create_index("ix_users_email_active", "users", ["email", "is_active"])
    op.create_index("ix_users_created_at", "users", ["created_at"])

    # ----- WORKSPACES -----
    op.create_table(
        "workspaces",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True, default=sa.text("uuid_generate_v4()")),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("slug", sa.String(50), nullable=False, unique=True),
        sa.Column("description", sa.String(500), nullable=True),
        sa.Column("avatar_url", sa.String(512), nullable=True),
        sa.Column("plan", workspace_plan_enum, nullable=False, default="free"),
        sa.Column("status", workspace_status_enum, nullable=False, default="active"),
        sa.Column("owner_id", PG_UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("settings", sa.JSON(), nullable=False, default="{}"),
        sa.Column("max_members", sa.Integer(), nullable=False, default=5),
        sa.Column("max_projects", sa.Integer(), nullable=False, default=10),
        sa.Column("max_storage_gb", sa.Integer(), nullable=False, default=1),
        sa.Column("max_api_calls_per_month", sa.Integer(), nullable=False, default=10000),
        sa.Column("stripe_customer_id", sa.String(255), nullable=True, unique=True),
        sa.Column("stripe_subscription_id", sa.String(255), nullable=True),
        sa.Column("trial_ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
    )
    op.create_index("ix_workspaces_owner_id", "workspaces", ["owner_id"])
    op.create_index("ix_workspaces_status_plan", "workspaces", ["status", "plan"])
    op.create_index("ix_workspaces_created_at", "workspaces", ["created_at"])

    # ----- WORKSPACE MEMBERS -----
    op.create_table(
        "workspace_members",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True, default=sa.text("uuid_generate_v4()")),
        sa.Column("user_id", PG_UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workspace_id", PG_UUID(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", workspace_role_enum, nullable=False, default="member"),
        sa.Column("is_active", sa.Boolean(), nullable=False, default=True),
        sa.Column("invited_by_id", PG_UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("invited_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
    )
    op.create_index("ix_workspace_members_user_workspace", "workspace_members", ["user_id", "workspace_id"], unique=True)
    op.create_index("ix_workspace_members_workspace_role", "workspace_members", ["workspace_id", "role"])
    op.create_index("ix_workspace_members_active", "workspace_members", ["workspace_id", "is_active"])

    # ----- WORKSPACE INVITATIONS -----
    op.create_table(
        "workspace_invitations",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True, default=sa.text("uuid_generate_v4()")),
        sa.Column("workspace_id", PG_UUID(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("role", workspace_role_enum, nullable=False, default="member"),
        sa.Column("message", sa.String(500), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, default="pending"),
        sa.Column("invited_by_id", PG_UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token", sa.String(255), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_by_id", PG_UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
    )
    op.create_index("ix_workspace_invitations_workspace_email", "workspace_invitations", ["workspace_id", "email"], unique=True)
    op.create_index("ix_workspace_invitations_token", "workspace_invitations", ["token"], unique=True)
    op.create_index("ix_workspace_invitations_status_expires", "workspace_invitations", ["status", "expires_at"])

    # ----- PROJECTS -----
    op.create_table(
        "projects",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True, default=sa.text("uuid_generate_v4()")),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", project_status_enum, nullable=False, default="active"),
        sa.Column("visibility", project_visibility_enum, nullable=False, default="private"),
        sa.Column("icon", sa.String(50), nullable=True),
        sa.Column("color", sa.String(7), nullable=True),
        sa.Column("workspace_id", PG_UUID(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("owner_id", PG_UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("settings", sa.JSON(), nullable=False, default="{}"),
        sa.Column("default_ai_provider_id", PG_UUID(as_uuid=True), sa.ForeignKey("ai_providers.id", ondelete="SET NULL"), nullable=True),
        sa.Column("conversation_count", sa.Integer(), nullable=False, default=0),
        sa.Column("message_count", sa.Integer(), nullable=False, default=0),
        sa.Column("file_count", sa.Integer(), nullable=False, default=0),
        sa.Column("total_tokens_used", sa.Integer(), nullable=False, default=0),
        sa.Column("total_cost_usd", sa.Numeric(12, 4), nullable=False, default=0.0),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
    )
    op.create_index("ix_projects_workspace_status", "projects", ["workspace_id", "status"])
    op.create_index("ix_projects_workspace_visibility", "projects", ["workspace_id", "visibility"])
    op.create_index("ix_projects_owner_id", "projects", ["owner_id"])
    op.create_index("ix_projects_created_at", "projects", ["created_at"])
    op.create_unique_constraint("uq_projects_workspace_name", "projects", ["workspace_id", "name"])

    # ----- CONVERSATIONS -----
    op.create_table(
        "conversations",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True, default=sa.text("uuid_generate_v4()")),
        sa.Column("title", sa.String(200), nullable=True),
        sa.Column("status", conversation_status_enum, nullable=False, default="active"),
        sa.Column("mode", conversation_mode_enum, nullable=False, default="chat"),
        sa.Column("system_prompt", sa.Text(), nullable=True),
        sa.Column("temperature", sa.Float(), nullable=False, default=0.7),
        sa.Column("max_tokens", sa.Integer(), nullable=True),
        sa.Column("top_p", sa.Float(), nullable=False, default=1.0),
        sa.Column("workspace_id", PG_UUID(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", PG_UUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="SET NULL"), nullable=True),
        sa.Column("user_id", PG_UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ai_provider_id", PG_UUID(as_uuid=True), sa.ForeignKey("ai_providers.id", ondelete="SET NULL"), nullable=True),
        sa.Column("parent_conversation_id", PG_UUID(as_uuid=True), sa.ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("branch_from_message_id", PG_UUID(as_uuid=True), sa.ForeignKey("messages.id", ondelete="SET NULL"), nullable=True),
        sa.Column("branch_depth", sa.Integer(), nullable=False, default=0),
        sa.Column("settings", sa.JSON(), nullable=False, default="{}"),
        sa.Column("message_count", sa.Integer(), nullable=False, default=0),
        sa.Column("total_tokens_used", sa.Integer(), nullable=False, default=0),
        sa.Column("total_cost_usd", sa.Numeric(12, 4), nullable=False, default=0.0),
        sa.Column("is_pinned", sa.Boolean(), nullable=False, default=False),
        sa.Column("pinned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_message_preview", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
    )
    op.create_index("ix_conversations_workspace_user", "conversations", ["workspace_id", "user_id"])
    op.create_index("ix_conversations_workspace_status", "conversations", ["workspace_id", "status"])
    op.create_index("ix_conversations_project_id", "conversations", ["project_id"])
    op.create_index("ix_conversations_user_created", "conversations", ["user_id", "created_at"])
    op.create_index("ix_conversations_last_message", "conversations", ["last_message_at"])
    op.create_index("ix_conversations_pinned", "conversations", ["workspace_id", "is_pinned", "pinned_at"])
    op.create_index("ix_conversations_parent_branch", "conversations", ["parent_conversation_id", "branch_depth"])

    # ----- CONVERSATION SHARES -----
    op.create_table(
        "conversation_shares",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True, default=sa.text("uuid_generate_v4()")),
        sa.Column("conversation_id", PG_UUID(as_uuid=True), sa.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("permission", sa.String(10), nullable=False, default="view"),
        sa.Column("token", sa.String(255), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_id", PG_UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("access_count", sa.Integer(), nullable=False, default=0),
        sa.Column("last_accessed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
    )
    op.create_index("ix_conversation_shares_conversation", "conversation_shares", ["conversation_id"])
    op.create_index("ix_conversation_shares_token", "conversation_shares", ["token"], unique=True)

    # ----- MESSAGES -----
    op.create_table(
        "messages",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True, default=sa.text("uuid_generate_v4()")),
        sa.Column("role", message_role_enum, nullable=False),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("status", message_status_enum, nullable=False, default="pending"),
        sa.Column("message_type", message_type_enum, nullable=False, default="text"),
        sa.Column("conversation_id", PG_UUID(as_uuid=True), sa.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", PG_UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("ai_provider_id", PG_UUID(as_uuid=True), sa.ForeignKey("ai_providers.id", ondelete="SET NULL"), nullable=True),
        sa.Column("parent_message_id", PG_UUID(as_uuid=True), sa.ForeignKey("messages.id", ondelete="SET NULL"), nullable=True),
        sa.Column("edit_version", sa.Integer(), nullable=False, default=0),
        sa.Column("is_edited", sa.Boolean(), nullable=False, default=False),
        sa.Column("metadata", sa.JSON(), nullable=False, default="{}"),
        sa.Column("citations", sa.JSON(), nullable=False, default="[]"),
        sa.Column("tool_calls", sa.JSON(), nullable=False, default="[]"),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False, default=0),
        sa.Column("completion_tokens", sa.Integer(), nullable=False, default=0),
        sa.Column("total_tokens", sa.Integer(), nullable=False, default=0),
        sa.Column("cost_usd", sa.Numeric(12, 6), nullable=False, default=0.0),
        sa.Column("model_name", sa.String(100), nullable=True),
        sa.Column("model_provider", sa.String(50), nullable=True),
        sa.Column("finish_reason", sa.String(50), nullable=True),
        sa.Column("generation_time_ms", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
    )
    op.create_index("ix_messages_conversation_created", "messages", ["conversation_id", "created_at"])
    op.create_index("ix_messages_conversation_role", "messages", ["conversation_id", "role"])
    op.create_index("ix_messages_user_created", "messages", ["user_id", "created_at"])
    op.create_index("ix_messages_status", "messages", ["status"])
    op.create_index("ix_messages_parent", "messages", ["parent_message_id"])
    op.create_index("ix_messages_ai_provider", "messages", ["ai_provider_id"])

    # ----- MESSAGE REACTIONS -----
    op.create_table(
        "message_reactions",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True, default=sa.text("uuid_generate_v4()")),
        sa.Column("message_id", PG_UUID(as_uuid=True), sa.ForeignKey("messages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", PG_UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reaction", sa.String(50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
    )
    op.create_index("ix_message_reactions_message_user", "message_reactions", ["message_id", "user_id"], unique=True)
    op.create_index("ix_message_reactions_reaction", "message_reactions", ["reaction"])
    op.create_unique_constraint("uq_message_reactions_message_user_reaction", "message_reactions", ["message_id", "user_id", "reaction"])

    # ----- AI PROVIDERS -----
    op.create_table(
        "ai_providers",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True, default=sa.text("uuid_generate_v4()")),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("provider_type", ai_provider_type_enum, nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_default", sa.Boolean(), nullable=False, default=False),
        sa.Column("workspace_id", PG_UUID(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by_id", PG_UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("api_key_encrypted", sa.Text(), nullable=False),
        sa.Column("base_url", sa.String(500), nullable=True),
        sa.Column("organization_id", sa.String(100), nullable=True),
        sa.Column("default_model", sa.String(100), nullable=True),
        sa.Column("models", sa.JSON(), nullable=False, default="[]"),
        sa.Column("model_capabilities", sa.JSON(), nullable=False, default="{}"),
        sa.Column("settings", sa.JSON(), nullable=False, default="{}"),
        sa.Column("status", ai_provider_status_enum, nullable=False, default="active"),
        sa.Column("last_health_check", sa.DateTime(timezone=True), nullable=True),
        sa.Column("health_check_error", sa.Text(), nullable=True),
        sa.Column("consecutive_failures", sa.Integer(), nullable=False, default=0),
        sa.Column("default_input_cost_per_million", sa.Numeric(10, 4), nullable=False, default=0.0),
        sa.Column("default_output_cost_per_million", sa.Numeric(10, 4), nullable=False, default=0.0),
        sa.Column("model_costs", sa.JSON(), nullable=False, default="{}"),
        sa.Column("requests_per_minute", sa.Integer(), nullable=False, default=60),
        sa.Column("tokens_per_minute", sa.Integer(), nullable=False, default=100000),
        sa.Column("total_requests", sa.Integer(), nullable=False, default=0),
        sa.Column("total_tokens", sa.Integer(), nullable=False, default=0),
        sa.Column("total_cost_usd", sa.Numeric(12, 4), nullable=False, default=0.0),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
    )
    op.create_index("ix_ai_providers_workspace_default", "ai_providers", ["workspace_id", "is_default"])
    op.create_index("ix_ai_providers_workspace_type", "ai_providers", ["workspace_id", "provider_type"])
    op.create_index("ix_ai_providers_status", "ai_providers", ["status"])
    op.create_unique_constraint("uq_ai_providers_workspace_name", "ai_providers", ["workspace_id", "name"])

    # ----- AI MODELS (Global Catalog) -----
    op.create_table(
        "ai_models",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True, default=sa.text("uuid_generate_v4()")),
        sa.Column("model_id", sa.String(100), nullable=False, unique=True),
        sa.Column("display_name", sa.String(100), nullable=False),
        sa.Column("provider_type", ai_provider_type_enum, nullable=False),
        sa.Column("capabilities", sa.JSON(), nullable=False, default="[]"),
        sa.Column("context_window", sa.Integer(), nullable=False, default=4096),
        sa.Column("max_output_tokens", sa.Integer(), nullable=False, default=4096),
        sa.Column("input_cost_per_million", sa.Numeric(10, 4), nullable=False, default=0.0),
        sa.Column("output_cost_per_million", sa.Numeric(10, 4), nullable=False, default=0.0),
        sa.Column("is_deprecated", sa.Boolean(), nullable=False, default=False),
        sa.Column("release_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=False, default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
    )
    op.create_index("ix_ai_models_provider_type", "ai_models", ["provider_type"])
    op.create_index("ix_ai_models_deprecated", "ai_models", ["is_deprecated"])
    op.create_index("ix_ai_models_model_id", "ai_models", ["model_id"], unique=True)

    # ----- FILES -----
    op.create_table(
        "files",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True, default=sa.text("uuid_generate_v4()")),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("file_type", file_type_enum, nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("workspace_id", PG_UUID(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", PG_UUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="SET NULL"), nullable=True),
        sa.Column("conversation_id", PG_UUID(as_uuid=True), sa.ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("message_id", PG_UUID(as_uuid=True), sa.ForeignKey("messages.id", ondelete="SET NULL"), nullable=True),
        sa.Column("user_id", PG_UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("storage_path", sa.String(500), nullable=False),
        sa.Column("storage_provider", sa.String(50), nullable=False, default="local"),
        sa.Column("storage_bucket", sa.String(100), nullable=True),
        sa.Column("storage_region", sa.String(50), nullable=True),
        sa.Column("checksum", sa.String(64), nullable=True),
        sa.Column("checksum_algorithm", sa.String(20), nullable=False, default="sha256"),
        sa.Column("status", file_status_enum, nullable=False, default="uploading"),
        sa.Column("processing_error", sa.Text(), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=False, default="{}"),
        sa.Column("tags", sa.JSON(), nullable=False, default="[]"),
        sa.Column("is_public", sa.Boolean(), nullable=False, default=False),
        sa.Column("download_count", sa.Integer(), nullable=False, default=0),
        sa.Column("last_accessed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
    )
    op.create_index("ix_files_workspace_user", "files", ["workspace_id", "user_id"])
    op.create_index("ix_files_workspace_type", "files", ["workspace_id", "file_type"])
    op.create_index("ix_files_project", "files", ["project_id"])
    op.create_index("ix_files_conversation", "files", ["conversation_id"])
    op.create_index("ix_files_status", "files", ["status"])
    op.create_index("ix_files_checksum", "files", ["checksum"])
    op.create_index("ix_files_created_at", "files", ["created_at"])

    # ----- DOCUMENTS -----
    op.create_table(
        "documents",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True, default=sa.text("uuid_generate_v4()")),
        sa.Column("title", sa.String(500), nullable=True),
        sa.Column("language", sa.String(10), nullable=False, default="en"),
        sa.Column("chunking_strategy", chunking_strategy_enum, nullable=False, default="recursive"),
        sa.Column("chunk_size", sa.Integer(), nullable=False, default=1000),
        sa.Column("chunk_overlap", sa.Integer(), nullable=False, default=200),
        sa.Column("file_id", PG_UUID(as_uuid=True), sa.ForeignKey("files.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("workspace_id", PG_UUID(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", document_status_enum, nullable=False, default="pending"),
        sa.Column("processing_error", sa.Text(), nullable=True),
        sa.Column("processing_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("processing_completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("page_count", sa.Integer(), nullable=False, default=0),
        sa.Column("char_count", sa.Integer(), nullable=False, default=0),
        sa.Column("token_count", sa.Integer(), nullable=False, default=0),
        sa.Column("chunk_count", sa.Integer(), nullable=False, default=0),
        sa.Column("embedded_chunk_count", sa.Integer(), nullable=False, default=0),
        sa.Column("metadata", sa.JSON(), nullable=False, default="{}"),
        sa.Column("embedding_model", sa.String(100), nullable=True),
        sa.Column("embedding_dimension", sa.Integer(), nullable=False, default=1536),
        sa.Column("embedding_provider", sa.String(50), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
    )
    op.create_index("ix_documents_workspace_status", "documents", ["workspace_id", "status"])
    op.create_index("ix_documents_file_id", "documents", ["file_id"], unique=True)
    op.create_index("ix_documents_embedding_model", "documents", ["embedding_model"])

    # ----- DOCUMENT CHUNKS (with pgvector) -----
    op.create_table(
        "document_chunks",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True, default=sa.text("uuid_generate_v4()")),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False, default=0),
        sa.Column("char_start", sa.Integer(), nullable=True),
        sa.Column("char_end", sa.Integer(), nullable=True),
        sa.Column("document_id", PG_UUID(as_uuid=True), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workspace_id", PG_UUID(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("embedding", sa.ARRAY(sa.Float()), nullable=True, comment="Vector embedding for pgvector"),
        sa.Column("metadata", sa.JSON(), nullable=False, default="{}"),
        sa.Column("search_rank", sa.Float(), nullable=False, default=0.0),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
    )
    op.create_index("ix_document_chunks_document_index", "document_chunks", ["document_id", "chunk_index"], unique=True)
    op.create_index("ix_document_chunks_workspace", "document_chunks", ["workspace_id"])

    # Create HNSW index for vector similarity search (requires pgvector extension)
    # This is created after table creation to allow the vector column to exist
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_document_chunks_embedding_hnsw
        ON document_chunks
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
    """)

    # Also create IVFFlat index as alternative for different query patterns
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_document_chunks_embedding_ivfflat
        ON document_chunks
        USING ivfflat (embedding vector_cosine_ops)
        WITH (lists = 100)
    """)

    # ----- USAGE RECORDS -----
    op.create_table(
        "usage_records",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True, default=sa.text("uuid_generate_v4()")),
        sa.Column("usage_type", usage_type_enum, nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, default=1),
        sa.Column("unit", sa.String(50), nullable=False, default="tokens"),
        sa.Column("cost_usd", sa.Numeric(12, 6), nullable=False, default=0.0),
        sa.Column("workspace_id", PG_UUID(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", PG_UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("project_id", PG_UUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="SET NULL"), nullable=True),
        sa.Column("conversation_id", PG_UUID(as_uuid=True), sa.ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("ai_provider_id", PG_UUID(as_uuid=True), sa.ForeignKey("ai_providers.id", ondelete="SET NULL"), nullable=True),
        sa.Column("model_name", sa.String(100), nullable=True),
        sa.Column("model_provider", sa.String(50), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=False, default=0),
        sa.Column("output_tokens", sa.Integer(), nullable=False, default=0),
        sa.Column("total_tokens", sa.Integer(), nullable=False, default=0),
        sa.Column("request_id", sa.String(100), nullable=True),
        sa.Column("response_time_ms", sa.Integer(), nullable=True),
        sa.Column("status_code", sa.Integer(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=False, default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
    )
    op.create_index("ix_usage_records_workspace_created", "usage_records", ["workspace_id", "created_at"])
    op.create_index("ix_usage_records_workspace_type", "usage_records", ["workspace_id", "usage_type"])
    op.create_index("ix_usage_records_user_created", "usage_records", ["user_id", "created_at"])
    op.create_index("ix_usage_records_provider_created", "usage_records", ["ai_provider_id", "created_at"])
    op.create_index("ix_usage_records_request_id", "usage_records", ["request_id"])
    op.create_index("ix_usage_records_model", "usage_records", ["model_name"])
    op.create_index("ix_usage_records_cost", "usage_records", ["cost_usd"])

    # ----- USAGE SUMMARIES -----
    op.create_table(
        "usage_summaries",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True, default=sa.text("uuid_generate_v4()")),
        sa.Column("workspace_id", PG_UUID(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", PG_UUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="SET NULL"), nullable=True),
        sa.Column("user_id", PG_UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("ai_provider_id", PG_UUID(as_uuid=True), sa.ForeignKey("ai_providers.id", ondelete="SET NULL"), nullable=True),
        sa.Column("model_name", sa.String(100), nullable=True),
        sa.Column("period", usage_aggregation_period_enum, nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("usage_type", usage_type_enum, nullable=False),
        sa.Column("total_quantity", sa.Integer(), nullable=False, default=0),
        sa.Column("total_cost_usd", sa.Numeric(12, 6), nullable=False, default=0.0),
        sa.Column("total_tokens", sa.Integer(), nullable=False, default=0),
        sa.Column("request_count", sa.Integer(), nullable=False, default=0),
        sa.Column("unique_users", sa.Integer(), nullable=False, default=0),
        sa.Column("unique_models", sa.Integer(), nullable=False, default=0),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
    )
    op.create_index("ix_usage_summaries_workspace_period", "usage_summaries", ["workspace_id", "period", "period_start"])
    op.create_index("ix_usage_summaries_workspace_type_period", "usage_summaries", ["workspace_id", "usage_type", "period", "period_start"])
    op.create_unique_constraint(
        "uq_usage_summaries_unique",
        "usage_summaries",
        ["workspace_id", "project_id", "user_id", "ai_provider_id", "model_name", "period", "period_start", "usage_type"]
    )

    # ----- API KEYS -----
    op.create_table(
        "api_keys",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True, default=sa.text("uuid_generate_v4()")),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.String(500), nullable=True),
        sa.Column("scopes", sa.JSON(), nullable=False, default="[]"),
        sa.Column("rate_limit", sa.Integer(), nullable=False, default=1000),
        sa.Column("workspace_id", PG_UUID(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", PG_UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("key_hash", sa.String(255), nullable=False),
        sa.Column("key_prefix", sa.String(20), nullable=False),
        sa.Column("key_suffix", sa.String(8), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, default=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_ip", sa.String(45), nullable=True),
        sa.Column("use_count", sa.Integer(), nullable=False, default=0),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_reason", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
    )
    op.create_index("ix_api_keys_workspace_user", "api_keys", ["workspace_id", "user_id"])
    op.create_index("ix_api_keys_key_prefix", "api_keys", ["key_prefix"])
    op.create_index("ix_api_keys_active_expires", "api_keys", ["is_active", "expires_at"])
    op.create_index("ix_api_keys_last_used", "api_keys", ["last_used_at"])

    # ----- API KEY USAGE -----
    op.create_table(
        "api_key_usage",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True, default=sa.text("uuid_generate_v4()")),
        sa.Column("api_key_id", PG_UUID(as_uuid=True), sa.ForeignKey("api_keys.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workspace_id", PG_UUID(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("endpoint", sa.String(200), nullable=False),
        sa.Column("method", sa.String(10), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("response_time_ms", sa.Integer(), nullable=False),
        sa.Column("request_size_bytes", sa.Integer(), nullable=False, default=0),
        sa.Column("response_size_bytes", sa.Integer(), nullable=False, default=0),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("user_agent", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
    )
    op.create_index("ix_api_key_usage_key_created", "api_key_usage", ["api_key_id", "created_at"])
    op.create_index("ix_api_key_usage_workspace_created", "api_key_usage", ["workspace_id", "created_at"])
    op.create_index("ix_api_key_usage_endpoint", "api_key_usage", ["endpoint"])

    # ----- PLANS -----
    op.create_table(
        "plans",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True, default=sa.text("uuid_generate_v4()")),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("slug", sa.String(50), nullable=False, unique=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("interval", billing_interval_enum, nullable=False, default="monthly"),
        sa.Column("price_usd", sa.Numeric(10, 2), nullable=False, default=0.0),
        sa.Column("price_cents", sa.Integer(), nullable=False, default=0),
        sa.Column("currency", sa.String(3), nullable=False, default="USD"),
        sa.Column("trial_days", sa.Integer(), nullable=False, default=0),
        sa.Column("is_active", sa.Boolean(), nullable=False, default=True),
        sa.Column("is_public", sa.Boolean(), nullable=False, default=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, default=0),
        sa.Column("features", sa.JSON(), nullable=False, default="[]"),
        sa.Column("limits", sa.JSON(), nullable=False, default="{}"),
        sa.Column("stripe_product_id", sa.String(100), nullable=True),
        sa.Column("stripe_price_id", sa.String(100), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=False, default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
    )
    op.create_index("ix_plans_active_public", "plans", ["is_active", "is_public"])
    op.create_index("ix_plans_sort_order", "plans", ["sort_order"])
    op.create_index("ix_plans_slug", "plans", ["slug"], unique=True)

    # ----- SUBSCRIPTIONS -----
    op.create_table(
        "subscriptions",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True, default=sa.text("uuid_generate_v4()")),
        sa.Column("status", subscription_status_enum, nullable=False, default="incomplete"),
        sa.Column("quantity", sa.Integer(), nullable=False, default=1),
        sa.Column("cancel_at_period_end", sa.Boolean(), nullable=False, default=False),
        sa.Column("canceled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("trial_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("trial_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("current_period_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("workspace_id", PG_UUID(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_id", PG_UUID(as_uuid=True), sa.ForeignKey("plans.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("user_id", PG_UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("stripe_customer_id", sa.String(100), nullable=True),
        sa.Column("stripe_subscription_id", sa.String(100), nullable=True, unique=True),
        sa.Column("stripe_price_id", sa.String(100), nullable=True),
        sa.Column("stripe_payment_method_id", sa.String(100), nullable=True),
        sa.Column("payment_provider", payment_provider_enum, nullable=False, default="stripe"),
        sa.Column("metadata", sa.JSON(), nullable=False, default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
    )
    op.create_index("ix_subscriptions_workspace_status", "subscriptions", ["workspace_id", "status"])
    op.create_index("ix_subscriptions_plan", "subscriptions", ["plan_id"])
    op.create_index("ix_subscriptions_user", "subscriptions", ["user_id"])
    op.create_index("ix_subscriptions_stripe_sub", "subscriptions", ["stripe_subscription_id"])
    op.create_index("ix_subscriptions_period_end", "subscriptions", ["current_period_end"])

    # ----- BILLING EVENTS -----
    op.create_table(
        "billing_events",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True, default=sa.text("uuid_generate_v4()")),
        sa.Column("event_type", billing_event_type_enum, nullable=False),
        sa.Column("description", sa.String(500), nullable=True),
        sa.Column("amount_usd", sa.Numeric(12, 4), nullable=False, default=0.0),
        sa.Column("currency", sa.String(3), nullable=False, default="USD"),
        sa.Column("workspace_id", PG_UUID(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("subscription_id", PG_UUID(as_uuid=True), sa.ForeignKey("subscriptions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("user_id", PG_UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("provider", payment_provider_enum, nullable=False, default="stripe"),
        sa.Column("provider_event_id", sa.String(100), nullable=True),
        sa.Column("provider_invoice_id", sa.String(100), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=False, default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
    )
    op.create_index("ix_billing_events_workspace_created", "billing_events", ["workspace_id", "created_at"])
    op.create_index("ix_billing_events_subscription_created", "billing_events", ["subscription_id", "created_at"])
    op.create_index("ix_billing_events_type_created", "billing_events", ["event_type", "created_at"])
    op.create_index("ix_billing_events_provider_event", "billing_events", ["provider_event_id"])

    # ----- INVOICES -----
    op.create_table(
        "invoices",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True, default=sa.text("uuid_generate_v4()")),
        sa.Column("invoice_number", sa.String(50), nullable=False, unique=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("amount_due_usd", sa.Numeric(12, 2), nullable=False, default=0.0),
        sa.Column("amount_paid_usd", sa.Numeric(12, 2), nullable=False, default=0.0),
        sa.Column("amount_remaining_usd", sa.Numeric(12, 2), nullable=False, default=0.0),
        sa.Column("currency", sa.String(3), nullable=False, default="USD"),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("due_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("workspace_id", PG_UUID(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("subscription_id", PG_UUID(as_uuid=True), sa.ForeignKey("subscriptions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("provider", payment_provider_enum, nullable=False, default="stripe"),
        sa.Column("provider_invoice_id", sa.String(100), nullable=True, unique=True),
        sa.Column("provider_invoice_url", sa.String(500), nullable=True),
        sa.Column("provider_invoice_pdf_url", sa.String(500), nullable=True),
        sa.Column("line_items", sa.JSON(), nullable=False, default="[]"),
        sa.Column("metadata", sa.JSON(), nullable=False, default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
    )
    op.create_index("ix_invoices_workspace_period", "invoices", ["workspace_id", "period_start"])
    op.create_index("ix_invoices_status", "invoices", ["status"])
    op.create_index("ix_invoices_provider_invoice", "invoices", ["provider_invoice_id"])
    op.create_unique_constraint("uq_invoices_number", "invoices", ["invoice_number"])

    # ----- AUDIT LOGS -----
    op.create_table(
        "audit_logs",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True, default=sa.text("uuid_generate_v4()")),
        sa.Column("action", audit_action_enum, nullable=False),
        sa.Column("severity", audit_severity_enum, nullable=False, default="info"),
        sa.Column("description", sa.String(500), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=False, default="{}"),
        sa.Column("workspace_id", PG_UUID(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True),
        sa.Column("project_id", PG_UUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="SET NULL"), nullable=True),
        sa.Column("conversation_id", PG_UUID(as_uuid=True), sa.ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("user_id", PG_UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("actor_id", PG_UUID(as_uuid=True), nullable=True),
        sa.Column("actor_type", sa.String(50), nullable=False, default="user"),
        sa.Column("actor_ip", sa.String(45), nullable=True),
        sa.Column("actor_user_agent", sa.String(500), nullable=True),
        sa.Column("resource_type", sa.String(100), nullable=True),
        sa.Column("resource_id", sa.String(100), nullable=True),
        sa.Column("old_values", sa.JSON(), nullable=True),
        sa.Column("new_values", sa.JSON(), nullable=True),
        sa.Column("request_id", sa.String(100), nullable=True),
        sa.Column("session_id", sa.String(100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, default=sa.text("now()")),
    )
    op.create_index("ix_audit_logs_workspace_created", "audit_logs", ["workspace_id", "created_at"])
    op.create_index("ix_audit_logs_user_created", "audit_logs", ["user_id", "created_at"])
    op.create_index("ix_audit_logs_action_created", "audit_logs", ["action", "created_at"])
    op.create_index("ix_audit_logs_severity_created", "audit_logs", ["severity", "created_at"])
    op.create_index("ix_audit_logs_resource", "audit_logs", ["resource_type", "resource_id"])
    op.create_index("ix_audit_logs_request_id", "audit_logs", ["request_id"])
    op.create_index("ix_audit_logs_actor", "audit_logs", ["actor_type", "actor_id"])

    # ============================================================
    # ROW-LEVEL SECURITY (RLS) POLICIES
    # ============================================================

    # Enable RLS on all tenant tables
    tenant_tables = [
        "workspace_members", "workspace_invitations",
        "projects", "conversations", "conversation_shares",
        "messages", "message_reactions",
        "ai_providers", "files", "documents", "document_chunks",
        "usage_records", "usage_summaries", "api_keys", "api_key_usage",
        "subscriptions", "billing_events", "invoices", "audit_logs"
    ]

    for table in tenant_tables:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")

    # Create RLS policies using a helper function
    # Policy: Users can access workspace data if they are a member
    op.execute("""
        CREATE OR REPLACE FUNCTION current_user_id() RETURNS uuid AS $$
            SELECT COALESCE(
                current_setting('app.current_user_id', true)::uuid,
                '00000000-0000-0000-0000-000000000000'::uuid
            )
        $$ LANGUAGE sql STABLE;
    """)

    op.execute("""
        CREATE OR REPLACE FUNCTION current_workspace_id() RETURNS uuid AS $$
            SELECT COALESCE(
                current_setting('app.current_workspace_id', true)::uuid,
                '00000000-0000-0000-0000-000000000000'::uuid
            )
        $$ LANGUAGE sql STABLE;
    """)

    op.execute("""
        CREATE OR REPLACE FUNCTION is_workspace_member(workspace_uuid uuid, user_uuid uuid) RETURNS boolean AS $$
            SELECT EXISTS (
                SELECT 1 FROM workspace_members
                WHERE workspace_id = workspace_uuid
                AND user_id = user_uuid
                AND is_active = true
            )
        $$ LANGUAGE sql STABLE;
    """)

    op.execute("""
        CREATE OR REPLACE FUNCTION is_workspace_admin(workspace_uuid uuid, user_uuid uuid) RETURNS boolean AS $$
            SELECT EXISTS (
                SELECT 1 FROM workspace_members
                WHERE workspace_id = workspace_uuid
                AND user_id = user_uuid
                AND is_active = true
                AND role IN ('owner', 'admin')
            )
        $$ LANGUAGE sql STABLE;
    """)

    op.execute("""
        CREATE OR REPLACE FUNCTION is_workspace_owner(workspace_uuid uuid, user_uuid uuid) RETURNS boolean AS $$
            SELECT EXISTS (
                SELECT 1 FROM workspaces
                WHERE id = workspace_uuid
                AND owner_id = user_uuid
            )
        $$ LANGUAGE sql STABLE;
    """)

    # Workspace members: users can see members of workspaces they belong to
    op.execute("""
        CREATE POLICY workspace_members_select ON workspace_members
        FOR SELECT USING (
            is_workspace_member(workspace_id, current_user_id())
        )
    """)

    op.execute("""
        CREATE POLICY workspace_members_insert ON workspace_members
        FOR INSERT WITH CHECK (
            is_workspace_admin(workspace_id, current_user_id())
        )
    """)

    op.execute("""
        CREATE POLICY workspace_members_update ON workspace_members
        FOR UPDATE USING (
            is_workspace_admin(workspace_id, current_user_id())
        )
    """)

    op.execute("""
        CREATE POLICY workspace_members_delete ON workspace_members
        FOR DELETE USING (
            is_workspace_owner(workspace_id, current_user_id())
        )
    """)

    # Workspace invitations
    op.execute("""
        CREATE POLICY workspace_invitations_select ON workspace_invitations
        FOR SELECT USING (
            is_workspace_member(workspace_id, current_user_id())
        )
    """)

    op.execute("""
        CREATE POLICY workspace_invitations_insert ON workspace_invitations
        FOR INSERT WITH CHECK (
            is_workspace_admin(workspace_id, current_user_id())
        )
    """)

    op.execute("""
        CREATE POLICY workspace_invitations_update ON workspace_invitations
        FOR UPDATE USING (
            is_workspace_admin(workspace_id, current_user_id())
        )
    """)

    # Projects
    op.execute("""
        CREATE POLICY projects_select ON projects
        FOR SELECT USING (
            is_workspace_member(workspace_id, current_user_id())
            AND (visibility != 'private' OR EXISTS (
                SELECT 1 FROM workspace_members
                WHERE workspace_id = projects.workspace_id
                AND user_id = current_user_id()
                AND is_active = true
            ))
        )
    """)

    op.execute("""
        CREATE POLICY projects_insert ON projects
        FOR INSERT WITH CHECK (
            is_workspace_member(workspace_id, current_user_id())
        )
    """)

    op.execute("""
        CREATE POLICY projects_update ON projects
        FOR UPDATE USING (
            is_workspace_admin(workspace_id, current_user_id())
        )
    """)

    op.execute("""
        CREATE POLICY projects_delete ON projects
        FOR DELETE USING (
            is_workspace_owner(workspace_id, current_user_id())
        )
    """)

    # Conversations
    op.execute("""
        CREATE POLICY conversations_select ON conversations
        FOR SELECT USING (
            is_workspace_member(workspace_id, current_user_id())
            AND (
                project_id IS NULL OR EXISTS (
                    SELECT 1 FROM projects p
                    WHERE p.id = conversations.project_id
                    AND (p.visibility != 'private' OR EXISTS (
                        SELECT 1 FROM workspace_members
                        WHERE workspace_id = p.workspace_id
                        AND user_id = current_user_id()
                        AND is_active = true
                    ))
                )
            )
        )
    """)

    op.execute("""
        CREATE POLICY conversations_insert ON conversations
        FOR INSERT WITH CHECK (
            is_workspace_member(workspace_id, current_user_id())
            AND (project_id IS NULL OR EXISTS (
                SELECT 1 FROM projects p
                WHERE p.id = conversations.project_id
                AND EXISTS (
                    SELECT 1 FROM workspace_members
                    WHERE workspace_id = p.workspace_id
                    AND user_id = current_user_id()
                    AND is_active = true
                )
            ))
        )
    """)

    op.execute("""
        CREATE POLICY conversations_update ON conversations
        FOR UPDATE USING (
            user_id = current_user_id() OR is_workspace_admin(workspace_id, current_user_id())
        )
    """)

    op.execute("""
        CREATE POLICY conversations_delete ON conversations
        FOR DELETE USING (
            user_id = current_user_id() OR is_workspace_admin(workspace_id, current_user_id())
        )
    """)

    # Conversation shares
    op.execute("""
        CREATE POLICY conversation_shares_select ON conversation_shares
        FOR SELECT USING (
            EXISTS (
                SELECT 1 FROM conversations c
                WHERE c.id = conversation_shares.conversation_id
                AND is_workspace_member(c.workspace_id, current_user_id())
            )
        )
    """)

    op.execute("""
        CREATE POLICY conversation_shares_insert ON conversation_shares
        FOR INSERT WITH CHECK (
            EXISTS (
                SELECT 1 FROM conversations c
                WHERE c.id = conversation_shares.conversation_id
                AND (c.user_id = current_user_id() OR is_workspace_admin(c.workspace_id, current_user_id()))
            )
        )
    """)

    # Messages
    op.execute("""
        CREATE POLICY messages_select ON messages
        FOR SELECT USING (
            EXISTS (
                SELECT 1 FROM conversations c
                WHERE c.id = messages.conversation_id
                AND is_workspace_member(c.workspace_id, current_user_id())
            )
        )
    """)

    op.execute("""
        CREATE POLICY messages_insert ON messages
        FOR INSERT WITH CHECK (
            EXISTS (
                SELECT 1 FROM conversations c
                WHERE c.id = messages.conversation_id
                AND is_workspace_member(c.workspace_id, current_user_id())
            )
        )
    """)

    op.execute("""
        CREATE POLICY messages_update ON messages
        FOR UPDATE USING (
            user_id = current_user_id()
        )
    """)

    op.execute("""
        CREATE POLICY messages_delete ON messages
        FOR DELETE USING (
            user_id = current_user_id() OR EXISTS (
                SELECT 1 FROM conversations c
                WHERE c.id = messages.conversation_id
                AND is_workspace_admin(c.workspace_id, current_user_id())
            )
        )
    """)

    # Message reactions
    op.execute("""
        CREATE POLICY message_reactions_select ON message_reactions
        FOR SELECT USING (
            EXISTS (
                SELECT 1 FROM messages m
                JOIN conversations c ON c.id = m.conversation_id
                WHERE m.id = message_reactions.message_id
                AND is_workspace_member(c.workspace_id, current_user_id())
            )
        )
    """)

    op.execute("""
        CREATE POLICY message_reactions_insert ON message_reactions
        FOR INSERT WITH CHECK (
            user_id = current_user_id()
            AND EXISTS (
                SELECT 1 FROM messages m
                JOIN conversations c ON c.id = m.conversation_id
                WHERE m.id = message_reactions.message_id
                AND is_workspace_member(c.workspace_id, current_user_id())
            )
        )
    """)

    # AI Providers
    op.execute("""
        CREATE POLICY ai_providers_select ON ai_providers
        FOR SELECT USING (
            is_workspace_member(workspace_id, current_user_id())
        )
    """)

    op.execute("""
        CREATE POLICY ai_providers_insert ON ai_providers
        FOR INSERT WITH CHECK (
            is_workspace_admin(workspace_id, current_user_id())
        )
    """)

    op.execute("""
        CREATE POLICY ai_providers_update ON ai_providers
        FOR UPDATE USING (
            is_workspace_admin(workspace_id, current_user_id())
        )
    """)

    op.execute("""
        CREATE POLICY ai_providers_delete ON ai_providers
        FOR DELETE USING (
            is_workspace_owner(workspace_id, current_user_id())
        )
    """)

    # Files
    op.execute("""
        CREATE POLICY files_select ON files
        FOR SELECT USING (
            is_workspace_member(workspace_id, current_user_id())
        )
    """)

    op.execute("""
        CREATE POLICY files_insert ON files
        FOR INSERT WITH CHECK (
            is_workspace_member(workspace_id, current_user_id())
        )
    """)

    op.execute("""
        CREATE POLICY files_update ON files
        FOR UPDATE USING (
            user_id = current_user_id() OR is_workspace_admin(workspace_id, current_user_id())
        )
    """)

    op.execute("""
        CREATE POLICY files_delete ON files
        FOR DELETE USING (
            user_id = current_user_id() OR is_workspace_admin(workspace_id, current_user_id())
        )
    """)

    # Documents
    op.execute("""
        CREATE POLICY documents_select ON documents
        FOR SELECT USING (
            is_workspace_member(workspace_id, current_user_id())
        )
    """)

    op.execute("""
        CREATE POLICY documents_insert ON documents
        FOR INSERT WITH CHECK (
            is_workspace_member(workspace_id, current_user_id())
        )
    """)

    op.execute("""
        CREATE POLICY documents_update ON documents
        FOR UPDATE USING (
            is_workspace_admin(workspace_id, current_user_id())
        )
    """)

    op.execute("""
        CREATE POLICY documents_delete ON documents
        FOR DELETE USING (
            is_workspace_admin(workspace_id, current_user_id())
        )
    """)

    # Document chunks
    op.execute("""
        CREATE POLICY document_chunks_select ON document_chunks
        FOR SELECT USING (
            is_workspace_member(workspace_id, current_user_id())
        )
    """)

    op.execute("""
        CREATE POLICY document_chunks_insert ON document_chunks
        FOR INSERT WITH CHECK (
            is_workspace_member(workspace_id, current_user_id())
        )
    """)

    op.execute("""
        CREATE POLICY document_chunks_update ON document_chunks
        FOR UPDATE USING (
            is_workspace_admin(workspace_id, current_user_id())
        )
    """)

    op.execute("""
        CREATE POLICY document_chunks_delete ON document_chunks
        FOR DELETE USING (
            is_workspace_admin(workspace_id, current_user_id())
        )
    """)

    # Usage records
    op.execute("""
        CREATE POLICY usage_records_select ON usage_records
        FOR SELECT USING (
            is_workspace_member(workspace_id, current_user_id())
        )
    """)

    op.execute("""
        CREATE POLICY usage_records_insert ON usage_records
        FOR INSERT WITH CHECK (
            is_workspace_member(workspace_id, current_user_id())
        )
    """)

    # Usage summaries
    op.execute("""
        CREATE POLICY usage_summaries_select ON usage_summaries
        FOR SELECT USING (
            is_workspace_member(workspace_id, current_user_id())
        )
    """)

    # API Keys
    op.execute("""
        CREATE POLICY api_keys_select ON api_keys
        FOR SELECT USING (
            user_id = current_user_id() OR is_workspace_admin(workspace_id, current_user_id())
        )
    """)

    op.execute("""
        CREATE POLICY api_keys_insert ON api_keys
        FOR INSERT WITH CHECK (
            user_id = current_user_id() AND is_workspace_member(workspace_id, current_user_id())
        )
    """)

    op.execute("""
        CREATE POLICY api_keys_update ON api_keys
        FOR UPDATE USING (
            user_id = current_user_id() OR is_workspace_admin(workspace_id, current_user_id())
        )
    """)

    op.execute("""
        CREATE POLICY api_keys_delete ON api_keys
        FOR DELETE USING (
            user_id = current_user_id() OR is_workspace_admin(workspace_id, current_user_id())
        )
    """)

    # API Key Usage
    op.execute("""
        CREATE POLICY api_key_usage_select ON api_key_usage
        FOR SELECT USING (
            EXISTS (
                SELECT 1 FROM api_keys k
                WHERE k.id = api_key_usage.api_key_id
                AND (k.user_id = current_user_id() OR is_workspace_admin(k.workspace_id, current_user_id()))
            )
        )
    """)

    # Subscriptions
    op.execute("""
        CREATE POLICY subscriptions_select ON subscriptions
        FOR SELECT USING (
            is_workspace_member(workspace_id, current_user_id())
        )
    """)

    op.execute("""
        CREATE POLICY subscriptions_insert ON subscriptions
        FOR INSERT WITH CHECK (
            is_workspace_owner(workspace_id, current_user_id())
        )
    """)

    op.execute("""
        CREATE POLICY subscriptions_update ON subscriptions
        FOR UPDATE USING (
            is_workspace_owner(workspace_id, current_user_id())
        )
    """)

    # Billing Events
    op.execute("""
        CREATE POLICY billing_events_select ON billing_events
        FOR SELECT USING (
            is_workspace_member(workspace_id, current_user_id())
        )
    """)

    # Invoices
    op.execute("""
        CREATE POLICY invoices_select ON invoices
        FOR SELECT USING (
            is_workspace_member(workspace_id, current_user_id())
        )
    """)

    # Audit Logs
    op.execute("""
        CREATE POLICY audit_logs_select ON audit_logs
        FOR SELECT USING (
            workspace_id IS NULL OR is_workspace_admin(workspace_id, current_user_id())
        )
    """)

    # Global tables (no RLS): users, workspaces, ai_models, plans
    # Users: users can see their own record, superusers can see all
    op.execute("ALTER TABLE users ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY users_select ON users
        FOR SELECT USING (
            id = current_user_id() OR
            EXISTS (SELECT 1 FROM users u WHERE u.id = current_user_id() AND u.is_superuser = true)
        )
    """)
    op.execute("""
        CREATE POLICY users_update ON users
        FOR UPDATE USING (
            id = current_user_id()
        )
    """)

    # Workspaces: users can see workspaces they are members of
    op.execute("ALTER TABLE workspaces ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY workspaces_select ON workspaces
        FOR SELECT USING (
            is_workspace_member(id, current_user_id()) OR
            EXISTS (SELECT 1 FROM users u WHERE u.id = current_user_id() AND u.is_superuser = true)
        )
    """)
    op.execute("""
        CREATE POLICY workspaces_insert ON workspaces
        FOR INSERT WITH CHECK (
            owner_id = current_user_id()
        )
    """)
    op.execute("""
        CREATE POLICY workspaces_update ON workspaces
        FOR UPDATE USING (
            is_workspace_owner(id, current_user_id()) OR
            EXISTS (SELECT 1 FROM users u WHERE u.id = current_user_id() AND u.is_superuser = true)
        )
    """)

    # ============================================================
    # TRIGGERS FOR UPDATED_AT
    # ============================================================

    # Create updated_at trigger function
    op.execute("""
        CREATE OR REPLACE FUNCTION update_updated_at_column()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.updated_at = now();
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)

    # Apply trigger to all tables with updated_at
    tables_with_updated_at = [
        "users", "workspaces", "workspace_members", "workspace_invitations",
        "projects", "conversations", "conversation_shares",
        "messages", "message_reactions",
        "ai_providers", "ai_models",
        "files", "documents", "document_chunks",
        "api_keys", "plans", "subscriptions", "invoices"
    ]

    for table in tables_with_updated_at:
        op.execute(f"""
            CREATE TRIGGER update_{table}_updated_at
            BEFORE UPDATE ON {table}
            FOR EACH ROW
            EXECUTE FUNCTION update_updated_at_column()
        """)


def downgrade() -> None:
    # Drop triggers
    tables_with_updated_at = [
        "users", "workspaces", "workspace_members", "workspace_invitations",
        "projects", "conversations", "conversation_shares",
        "messages", "message_reactions",
        "ai_providers", "ai_models",
        "files", "documents", "document_chunks",
        "api_keys", "plans", "subscriptions", "invoices"
    ]

    for table in tables_with_updated_at:
        op.execute(f"DROP TRIGGER IF EXISTS update_{table}_updated_at ON {table}")

    op.execute("DROP FUNCTION IF EXISTS update_updated_at_column()")

    # Drop RLS policies (they are dropped automatically with tables, but clean up functions)
    op.execute("DROP FUNCTION IF EXISTS current_user_id()")
    op.execute("DROP FUNCTION IF EXISTS current_workspace_id()")
    op.execute("DROP FUNCTION IF EXISTS is_workspace_member(uuid, uuid)")
    op.execute("DROP FUNCTION IF EXISTS is_workspace_admin(uuid, uuid)")
    op.execute("DROP FUNCTION IF EXISTS is_workspace_owner(uuid, uuid)")

    # Drop tables in reverse dependency order
    op.drop_table("audit_logs")
    op.drop_table("invoices")
    op.drop_table("billing_events")
    op.drop_table("subscriptions")
    op.drop_table("plans")
    op.drop_table("api_key_usage")
    op.drop_table("api_keys")
    op.drop_table("usage_summaries")
    op.drop_table("usage_records")
    op.drop_table("document_chunks")
    op.drop_table("documents")
    op.drop_table("files")
    op.drop_table("ai_models")
    op.drop_table("ai_providers")
    op.drop_table("message_reactions")
    op.drop_table("messages")
    op.drop_table("conversation_shares")
    op.drop_table("conversations")
    op.drop_table("projects")
    op.drop_table("workspace_invitations")
    op.drop_table("workspace_members")
    op.drop_table("workspaces")
    op.drop_table("users")

    # Drop enums
    enums_to_drop = [
        "audit_severity_enum", "audit_action_enum",
        "payment_provider_enum", "billing_event_type_enum",
        "subscription_status_enum", "billing_interval_enum",
        "usage_aggregation_period_enum", "usage_type_enum",
        "chunking_strategy_enum", "document_status_enum",
        "file_type_enum", "file_status_enum",
        "model_capability_enum", "ai_provider_status_enum", "ai_provider_type_enum",
        "message_type_enum", "message_status_enum", "message_role_enum",
        "conversation_mode_enum", "conversation_status_enum",
        "project_visibility_enum", "project_status_enum",
        "workspace_status_enum", "workspace_plan_enum", "workspace_role_enum",
    ]
    for enum_name in enums_to_drop:
        op.execute(f"DROP TYPE IF EXISTS {enum_name}")

    # Drop extensions (optional - typically left for other migrations)
    # op.execute('DROP EXTENSION IF EXISTS "vector"')
    # op.execute('DROP EXTENSION IF EXISTS "pgcrypto"')
    # op.execute('DROP EXTENSION IF EXISTS "uuid-ossp"')