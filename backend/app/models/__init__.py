"""
Database models package for NexaAI Workspace.

This package contains all SQLAlchemy 2.0 async models organized by domain:
- user: User authentication and profile
- workspace: Workspace and membership management
- project: Project management within workspaces
- conversation: AI conversations (extends Session concept)
- message: Messages with citations and metadata
- ai_provider: AI provider configurations and models
- file: File storage, documents, and RAG chunks with pgvector
- usage: Usage tracking and API keys
- billing: Subscriptions, plans, and billing events
- audit: Audit logging for compliance
"""

from app.models.user import User, UserCreate, UserUpdate, UserPublic, UsersPublic
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceCreate, WorkspaceUpdate, WorkspacePublic
from app.models.project import Project, ProjectCreate, ProjectUpdate, ProjectPublic
from app.models.conversation import Conversation, ConversationCreate, ConversationUpdate, ConversationPublic
from app.models.message import Message, MessageCreate, MessageUpdate, MessagePublic
from app.models.ai_provider import AIProvider, AIProviderCreate, AIProviderUpdate, AIProviderPublic
from app.models.file import File, Document, DocumentChunk, FileCreate, DocumentCreate, DocumentChunkCreate
from app.models.usage import UsageRecord, APIKey, UsageRecordCreate, APIKeyCreate
from app.models.billing import Plan, Subscription, BillingEvent, PlanCreate, SubscriptionCreate
from app.models.audit import AuditLog, AuditLogCreate

__all__ = [
    # User
    "User",
    "UserCreate",
    "UserUpdate",
    "UserPublic",
    "UsersPublic",
    # Workspace
    "Workspace",
    "WorkspaceMember",
    "WorkspaceCreate",
    "WorkspaceUpdate",
    "WorkspacePublic",
    # Project
    "Project",
    "ProjectCreate",
    "ProjectUpdate",
    "ProjectPublic",
    # Conversation
    "Conversation",
    "ConversationCreate",
    "ConversationUpdate",
    "ConversationPublic",
    # Message
    "Message",
    "MessageCreate",
    "MessageUpdate",
    "MessagePublic",
    # AI Provider
    "AIProvider",
    "AIProviderCreate",
    "AIProviderUpdate",
    "AIProviderPublic",
    # File
    "File",
    "Document",
    "DocumentChunk",
    "FileCreate",
    "DocumentCreate",
    "DocumentChunkCreate",
    # Usage
    "UsageRecord",
    "APIKey",
    "UsageRecordCreate",
    "APIKeyCreate",
    # Billing
    "Plan",
    "Subscription",
    "BillingEvent",
    "PlanCreate",
    "SubscriptionCreate",
    # Audit
    "AuditLog",
    "AuditLogCreate",
]