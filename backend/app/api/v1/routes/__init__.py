"""
API v1 Routes package for NexaAI Workspace.

Exposes all route modules for the v1 API.
"""
from app.api.v1.routes import (
    admin,
    ai,
    auth,
    billing,
    chat,
    conversations,
    files,
    health,
    messages,
    projects,
    usage,
    users,
    workspaces,
)

__all__ = [
    "admin",
    "ai",
    "auth",
    "billing",
    "chat",
    "conversations",
    "files",
    "health",
    "messages",
    "projects",
    "usage",
    "users",
    "workspaces",
]