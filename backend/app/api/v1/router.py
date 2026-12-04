"""
Main API v1 Router for NexaAI Workspace.

Aggregates all feature route modules into a single router with proper
tags and prefixes for OpenAPI documentation.
"""
from fastapi import APIRouter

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
from app.core.config import settings

api_router = APIRouter()

# Health & System (no auth required)
api_router.include_router(health.router, tags=["health"])

# Authentication (no auth required for login/register)
api_router.include_router(auth.router, prefix="/auth", tags=["authentication"])

# User management (requires auth)
api_router.include_router(users.router, prefix="/users", tags=["users"])

# Workspace management
api_router.include_router(workspaces.router, prefix="/workspaces", tags=["workspaces"])

# Project management
api_router.include_router(projects.router, prefix="/projects", tags=["projects"])

# Conversations
api_router.include_router(conversations.router, prefix="/conversations", tags=["conversations"])

# Chat & Streaming (core AI feature)
api_router.include_router(chat.router, prefix="/chat", tags=["chat"])

# Messages
api_router.include_router(messages.router, prefix="/messages", tags=["messages"])

# Files & Documents
api_router.include_router(files.router, prefix="/files", tags=["files"])

# AI Providers & Models
api_router.include_router(ai.router, prefix="/ai", tags=["ai"])

# Usage & Analytics
api_router.include_router(usage.router, prefix="/usage", tags=["usage"])

# Billing & Subscriptions
api_router.include_router(billing.router, prefix="/billing", tags=["billing"])

# Admin endpoints
if settings.FASTAPI_ENV != "production":
    api_router.include_router(admin.router, prefix="/admin", tags=["admin"])