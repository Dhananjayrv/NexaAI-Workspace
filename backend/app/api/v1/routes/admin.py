"""
Admin dashboard routes for NexaAI Workspace.

Provides system-wide administration endpoints for superusers.
"""
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    AsyncSessionDep,
    get_current_active_superuser,
)
from app.core.config import settings
from app.models import (
    User,
    Workspace,
    Project,
    Conversation,
    Message,
    File,
    AIProvider,
    UsageRecord,
    Subscription,
    AuditLog,
)
from app.services.admin_service import AdminService

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(get_current_active_superuser)])


# ============================================================
# SYSTEM OVERVIEW
# ============================================================

@router.get(
    "/stats",
    summary="System statistics",
    description="Get overall system statistics.",
)
async def get_system_stats(
    session: AsyncSessionDep,
) -> dict:
    """Get system-wide statistics."""
    admin_service = AdminService(session)
    stats = await admin_service.get_system_stats()
    return stats


@router.get(
    "/health",
    summary="System health",
    description="Get detailed system health status.",
)
async def get_system_health(
    session: AsyncSessionDep,
) -> dict:
    """Get system health."""
    admin_service = AdminService(session)
    health = await admin_service.get_system_health()
    return health


# ============================================================
# USER MANAGEMENT
# ============================================================

@router.get(
    "/users",
    summary="List all users",
    description="List all users with pagination and filters.",
)
async def admin_list_users(
    session: AsyncSessionDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    search: str | None = Query(None),
    is_active: bool | None = Query(None),
    is_superuser: bool | None = Query(None),
    start_date: datetime | None = Query(None),
    end_date: datetime | None = Query(None),
) -> dict:
    """List all users (admin)."""
    admin_service = AdminService(session)
    users, count = await admin_service.list_users(
        page, page_size, search, is_active, is_superuser, start_date, end_date
    )
    return {"data": users, "count": count, "page": page, "page_size": page_size}


@router.post(
    "/users/{user_id}/impersonate",
    summary="Impersonate user",
    description="Generate impersonation token for user (for debugging).",
)
async def impersonate_user(
    session: AsyncSessionDep,
    user_id: str,
) -> dict:
    """Impersonate user."""
    admin_service = AdminService(session)
    token = await admin_service.impersonate_user(user_id)
    return {"impersonation_token": token}


# ============================================================
# WORKSPACE MANAGEMENT
# ============================================================

@router.get(
    "/workspaces",
    summary="List all workspaces",
    description="List all workspaces with pagination and filters.",
)
async def admin_list_workspaces(
    session: AsyncSessionDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    search: str | None = Query(None),
    status: str | None = Query(None),
    plan: str | None = Query(None),
) -> dict:
    """List all workspaces (admin)."""
    admin_service = AdminService(session)
    workspaces, count = await admin_service.list_workspaces(page, page_size, search, status, plan)
    return {"data": workspaces, "count": count, "page": page, "page_size": page_size}


@router.post(
    "/workspaces/{workspace_id}/suspend",
    summary="Suspend workspace",
    description="Suspend a workspace.",
)
async def admin_suspend_workspace(
    session: AsyncSessionDep,
    workspace_id: str,
    reason: str | None = None,
) -> dict:
    """Suspend workspace."""
    admin_service = AdminService(session)
    await admin_service.suspend_workspace(workspace_id, reason)
    return {"message": "Workspace suspended"}


@router.post(
    "/workspaces/{workspace_id}/unsuspend",
    summary="Unsuspend workspace",
    description="Unsuspend a workspace.",
)
async def admin_unsuspend_workspace(
    session: AsyncSessionDep,
    workspace_id: str,
) -> dict:
    """Unsuspend workspace."""
    admin_service = AdminService(session)
    await admin_service.unsuspend_workspace(workspace_id)
    return {"message": "Workspace unsuspended"}


# ============================================================
# AI PROVIDER MANAGEMENT
# ============================================================

@router.get(
    "/ai-providers",
    summary="List all AI providers",
    description="List all AI provider configurations across workspaces.",
)
async def admin_list_ai_providers(
    session: AsyncSessionDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    provider_type: str | None = Query(None),
    status: str | None = Query(None),
) -> dict:
    """List all AI providers (admin)."""
    admin_service = AdminService(session)
    providers, count = await admin_service.list_ai_providers(page, page_size, provider_type, status)
    return {"data": providers, "count": count, "page": page, "page_size": page_size}


@router.post(
    "/ai-providers/{provider_id}/disable",
    summary="Disable AI provider",
    description="Disable an AI provider globally.",
)
async def admin_disable_ai_provider(
    session: AsyncSessionDep,
    provider_id: str,
) -> dict:
    """Disable AI provider."""
    admin_service = AdminService(session)
    await admin_service.disable_ai_provider(provider_id)
    return {"message": "AI Provider disabled"}


# ============================================================
# USAGE & BILLING OVERVIEW
# ============================================================

@router.get(
    "/usage",
    summary="Global usage statistics",
    description="Get global usage statistics across all workspaces.",
)
async def admin_get_usage(
    session: AsyncSessionDep,
    days: int = Query(30, ge=1, le=365),
    group_by: str = Query("day", pattern="^(day|week|month)$"),
) -> dict:
    """Get global usage statistics."""
    admin_service = AdminService(session)
    usage = await admin_service.get_global_usage(days, group_by)
    return usage


@router.get(
    "/billing",
    summary="Global billing overview",
    description="Get global billing statistics.",
)
async def admin_get_billing(
    session: AsyncSessionDep,
) -> dict:
    """Get global billing overview."""
    admin_service = AdminService(session)
    billing = await admin_service.get_global_billing()
    return billing


@router.get(
    "/revenue",
    summary="Revenue analytics",
    description="Get revenue analytics.",
)
async def admin_get_revenue(
    session: AsyncSessionDep,
    days: int = Query(30, ge=1, le=365),
) -> dict:
    """Get revenue analytics."""
    admin_service = AdminService(session)
    revenue = await admin_service.get_revenue_analytics(days)
    return revenue


# ============================================================
# AUDIT LOGS
# ============================================================

@router.get(
    "/audit-logs",
    summary="List audit logs",
    description="List system audit logs with filters.",
)
async def admin_list_audit_logs(
    session: AsyncSessionDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=500),
    action: str | None = Query(None),
    severity: str | None = Query(None),
    workspace_id: str | None = Query(None),
    user_id: str | None = Query(None),
    start_date: datetime | None = Query(None),
    end_date: datetime | None = Query(None),
) -> dict:
    """List audit logs (admin)."""
    admin_service = AdminService(session)
    logs, count = await admin_service.list_audit_logs(
        page, page_size, action, severity, workspace_id, user_id, start_date, end_date
    )
    return {"data": logs, "count": count, "page": page, "page_size": page_size}


# ============================================================
# SYSTEM MAINTENANCE
# ============================================================

@router.post(
    "/maintenance/cleanup-expired-tokens",
    summary="Cleanup expired tokens",
    description="Clean up expired password reset, verification, and invitation tokens.",
)
async def cleanup_expired_tokens(
    session: AsyncSessionDep,
) -> dict:
    """Cleanup expired tokens."""
    admin_service = AdminService(session)
    count = await admin_service.cleanup_expired_tokens()
    return {"message": f"Cleaned up {count} expired tokens"}


@router.post(
    "/maintenance/cleanup-old-audit-logs",
    summary="Cleanup old audit logs",
    description="Archive or delete audit logs older than retention period.",
)
async def cleanup_old_audit_logs(
    session: AsyncSessionDep,
    days: int = Query(365, ge=30),
) -> dict:
    """Cleanup old audit logs."""
    admin_service = AdminService(session)
    count = await admin_service.cleanup_old_audit_logs(days)
    return {"message": f"Cleaned up {count} old audit logs"}


@router.post(
    "/maintenance/recalculate-usage",
    summary="Recalculate usage summaries",
    description="Recalculate aggregated usage summaries.",
)
async def recalculate_usage_summaries(
    session: AsyncSessionDep,
    days: int = Query(7, ge=1, le=30),
) -> dict:
    """Recalculate usage summaries."""
    admin_service = AdminService(session)
    count = await admin_service.recalculate_usage_summaries(days)
    return {"message": f"Recalculated {count} usage summaries"}


# ============================================================
# FEATURE FLAGS
# ============================================================

@router.get(
    "/feature-flags",
    summary="Get feature flags",
    description="Get current feature flag configuration.",
)
async def get_feature_flags() -> dict:
    """Get feature flags."""
    return {
        "rag": settings.FEATURE_RAG,
        "file_upload": settings.FEATURE_FILE_UPLOAD,
        "billing": settings.FEATURE_BILLING,
        "api_keys": settings.FEATURE_API_KEYS,
        "workspaces": settings.FEATURE_WORKSPACES,
        "teams": settings.FEATURE_TEAMS,
        "analytics": settings.FEATURE_ANALYTICS,
        "webhooks": settings.FEATURE_WEBHOOKS,
    }


@router.post(
    "/feature-flags/{flag}",
    summary="Toggle feature flag",
    description="Toggle a feature flag (runtime only, not persisted).",
)
async def toggle_feature_flag(
    flag: str,
    enabled: bool,
) -> dict:
    """Toggle feature flag (runtime only)."""
    # This would typically update a config store like Redis
    # For now, just return the requested state
    return {"flag": flag, "enabled": enabled, "note": "Runtime only, not persisted"}


# ============================================================
# SYSTEM CONFIGURATION
# ============================================================

@router.get(
    "/config",
    summary="Get system configuration",
    description="Get non-sensitive system configuration.",
)
async def get_system_config() -> dict:
    """Get system configuration."""
    return {
        "project_name": settings.PROJECT_NAME,
        "api_version": "v1",
        "environment": settings.FASTAPI_ENV,
        "debug": settings.DEBUG,
        "rate_limiting_enabled": settings.RATE_LIMIT_ENABLED,
        "default_rate_limit": settings.RATE_LIMIT_DEFAULT,
        "max_file_size_mb": settings.STORAGE_MAX_FILE_SIZE / 1024 / 1024,
        "allowed_file_types": settings.STORAGE_ALLOWED_TYPES,
        "rag_chunk_size": settings.RAG_CHUNK_SIZE,
        "rag_chunk_overlap": settings.RAG_CHUNK_OVERLAP,
        "rag_top_k": settings.RAG_TOP_K,
        "rag_rerank_enabled": settings.RAG_RERANK_ENABLED,
    }