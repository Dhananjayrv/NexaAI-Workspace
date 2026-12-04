"""
NexaAI Workspace - Main Application Package.

Unified FastAPI application merging Repo B and Repo A patterns.

Contact:
- Email: kdhananjay444@gmail.com
- LinkedIn: https://www.linkedin.com/in/dhananjay-kumar-singh-1b2688236/
- GitHub: https://github.com/Dhananjayrv
"""

from app.models import (
    # User
    User,
    UserCreate,
    UserUpdate,
    UserPublic,
    UsersPublic,
    UserRegister,
    UserUpdateMe,
    UpdatePassword,
    # Workspace
    Workspace,
    WorkspaceMember,
    WorkspaceCreate,
    WorkspaceUpdate,
    WorkspacePublic,
    WorkspaceInvitation,
    # Project
    Project,
    ProjectCreate,
    ProjectUpdate,
    ProjectPublic,
    # Conversation
    Conversation,
    ConversationCreate,
    ConversationUpdate,
    ConversationPublic,
    ConversationShare,
    # Message
    Message,
    MessageCreate,
    MessageUpdate,
    MessagePublic,
    MessageReaction,
    # AI Provider
    AIProvider,
    AIProviderCreate,
    AIProviderUpdate,
    AIProviderPublic,
    AIModel,
    # File
    File,
    Document,
    DocumentChunk,
    FileCreate,
    DocumentCreate,
    DocumentChunkCreate,
    # Usage
    UsageRecord,
    UsageRecordCreate,
    APIKey,
    APIKeyCreate,
    # Billing
    Plan,
    Subscription,
    BillingEvent,
    PlanCreate,
    SubscriptionCreate,
    # Audit
    AuditLog,
    AuditLogCreate,
    # Base
    Token,
    TokenPayload,
    NewPassword,
    Message as BaseMessage,
)

__all__ = [
    # User
    "User",
    "UserCreate",
    "UserUpdate",
    "UserPublic",
    "UsersPublic",
    "UserRegister",
    "UserUpdateMe",
    "UpdatePassword",
    # Workspace
    "Workspace",
    "WorkspaceMember",
    "WorkspaceCreate",
    "WorkspaceUpdate",
    "WorkspacePublic",
    "WorkspaceInvitation",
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
    "ConversationShare",
    # Message
    "Message",
    "MessageCreate",
    "MessageUpdate",
    "MessagePublic",
    "MessageReaction",
    # AI Provider
    "AIProvider",
    "AIProviderCreate",
    "AIProviderUpdate",
    "AIProviderPublic",
    "AIModel",
    # File
    "File",
    "Document",
    "DocumentChunk",
    "FileCreate",
    "DocumentCreate",
    "DocumentChunkCreate",
    # Usage
    "UsageRecord",
    "UsageRecordCreate",
    "APIKey",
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
    # Base
    "Token",
    "TokenPayload",
    "NewPassword",
    "BaseMessage",
]

# Contact information
__author__ = "Dhananjay Kumar Singh"
__email__ = "kdhananjay444@gmail.com"
__github__ = "https://github.com/Dhananjayrv"
__linkedin__ = "https://www.linkedin.com/in/dhananjay-kumar-singh-1b2688236/"