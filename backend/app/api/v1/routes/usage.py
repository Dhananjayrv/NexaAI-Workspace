"""
Usage tracking and analytics routes for NexaAI Workspace.

Handles usage metrics, limits, and API key management.
"""
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    AdminWorkspace,
    AsyncSessionDep,
    CurrentUser,
    CurrentWorkspace,
    PaginationDep,
)
from app.core.exceptions import NotFoundError, ForbiddenError, ErrorCode
from app.models import (
    UsageRecord,
    UsageRecordPublic,
    UsageRecordsPublic,
    UsageSummary,
    UsageSummaryPublic,
    APIKey,
    APIKeyCreate,
    APIKeyUpdate,
    APIKeyPublic,
    APIKeysPublic,
)
from app.services.usage_service import UsageService

router = APIRouter(prefix="/usage", tags=["usage"])


# ============================================================
# USAGE RECORDS
# ============================================================

@router.get(
    "/records",
    response_model=UsageRecordsPublic,
    summary="List usage records",
    description="List detailed usage records with pagination and filters. Requires admin/owner role.",
)
async def list_usage_records(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    pagination: PaginationDep,
    user_id: UUID | None = Query(None),
    project_id: UUID | None = Query(None),
    conversation_id: UUID | None = Query(None),
    ai_provider_id: UUID | None = Query(None),
    usage_type: str | None = Query(None),
    model_name: str | None = Query(None),
    start_date: datetime | None = Query(None),
    end_date: datetime | None = Query(None),
) -> UsageRecordsPublic:
    """List usage records."""
    usage_service = UsageService(session, workspace.id)
    records, count = await usage_service.list_records(
        pagination,
        user_id=user_id,
        project_id=project_id,
        conversation_id=conversation_id,
        ai_provider_id=ai_provider_id,
        usage_type=usage_type,
        model_name=model_name,
        start_date=start_date,
        end_date=end_date,
    )
    return UsageRecordsPublic(data=records, count=count)


@router.get(
    "/records/me",
    response_model=UsageRecordsPublic,
    summary="List my usage records",
    description="List usage records for the current user.",
)
async def list_my_usage_records(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    pagination: PaginationDep,
    project_id: UUID | None = Query(None),
    conversation_id: UUID | None = Query(None),
    start_date: datetime | None = Query(None),
    end_date: datetime | None = Query(None),
) -> UsageRecordsPublic:
    """List current user's usage records."""
    usage_service = UsageService(session, workspace.id)
    records, count = await usage_service.list_user_records(
        current_user.id, pagination, project_id, conversation_id, start_date, end_date
    )
    return UsageRecordsPublic(data=records, count=count)


# ============================================================
# USAGE SUMMARIES (AGGREGATED)
# ============================================================

@router.get(
    "/summary",
    response_model=list[UsageSummaryPublic],
    summary="Get usage summary",
    description="Get aggregated usage statistics. Requires admin/owner role.",
)
async def get_usage_summary(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    period: str = Query("day", pattern="^(minute|hour|day|week|month|year)$"),
    start_date: datetime | None = Query(None),
    end_date: datetime | None = Query(None),
    group_by: str | None = Query(None, description="Group by: user, project, provider, model"),
) -> list[UsageSummaryPublic]:
    """Get aggregated usage summary."""
    usage_service = UsageService(session, workspace.id)
    summaries = await usage_service.get_summary(
        period=period,
        start_date=start_date,
        end_date=end_date,
        group_by=group_by,
    )
    return summaries


@router.get(
    "/summary/me",
    response_model=list[UsageSummaryPublic],
    summary="Get my usage summary",
    description="Get aggregated usage statistics for current user.",
)
async def get_my_usage_summary(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    period: str = Query("day", pattern="^(minute|hour|day|week|month|year)$"),
    start_date: datetime | None = Query(None),
    end_date: datetime | None = Query(None),
) -> list[UsageSummaryPublic]:
    """Get current user's usage summary."""
    usage_service = UsageService(session, workspace.id)
    summaries = await usage_service.get_user_summary(
        current_user.id, period, start_date, end_date
    )
    return summaries


# ============================================================
# USAGE LIMITS
# ============================================================

@router.get(
    "/limits",
    summary="Get usage limits",
    description="Get current usage vs limits for workspace.",
)
async def get_usage_limits(
    session: AsyncSessionDep,
    workspace: CurrentWorkspace,
) -> dict:
    """Get workspace usage limits."""
    usage_service = UsageService(session, workspace.id)
    limits = await usage_service.get_limits(workspace)
    return limits


@router.get(
    "/limits/me",
    summary="Get my usage limits",
    description="Get current usage vs limits for current user.",
)
async def get_my_usage_limits(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
) -> dict:
    """Get current user's usage limits."""
    usage_service = UsageService(session, workspace.id)
    limits = await usage_service.get_user_limits(current_user.id)
    return limits


# ============================================================
# API KEY MANAGEMENT
# ============================================================

@router.post(
    "/api-keys",
    response_model=APIKeyPublic,
    status_code=status.HTTP_201_CREATED,
    summary="Create API key",
    description="Create a new API key for programmatic access.",
)
async def create_api_key(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    api_key_in: APIKeyCreate,
) -> APIKeyPublic:
    """Create API key."""
    usage_service = UsageService(session, workspace.id)
    api_key = await usage_service.create_api_key(current_user, api_key_in)
    return api_key


@router.get(
    "/api-keys",
    response_model=APIKeysPublic,
    summary="List API keys",
    description="List all API keys for the workspace. Requires admin/owner role.",
)
async def list_api_keys(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    pagination: PaginationDep,
    user_id: UUID | None = Query(None),
    is_active: bool | None = Query(None),
) -> APIKeysPublic:
    """List API keys."""
    usage_service = UsageService(session, workspace.id)
    keys, count = await usage_service.list_api_keys(pagination, user_id, is_active)
    return APIKeysPublic(data=keys, count=count)


@router.get(
    "/api-keys/me",
    response_model=APIKeysPublic,
    summary="List my API keys",
    description="List API keys owned by current user.",
)
async def list_my_api_keys(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    pagination: PaginationDep,
) -> APIKeysPublic:
    """List current user's API keys."""
    usage_service = UsageService(session, workspace.id)
    keys, count = await usage_service.list_user_api_keys(current_user.id, pagination)
    return APIKeysPublic(data=keys, count=count)


@router.get(
    "/api-keys/{key_id}",
    response_model=APIKeyPublic,
    summary="Get API key",
    description="Get API key details (without the actual key).",
)
async def get_api_key(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    key_id: UUID,
) -> APIKeyPublic:
    """Get API key details."""
    usage_service = UsageService(session, workspace.id)
    api_key = await usage_service.get_api_key(key_id)
    if not api_key:
        raise NotFoundError("APIKey", key_id)

    # Check ownership or admin
    if api_key.user_id != current_user.id:
        # Check if admin
        from app.api.deps import get_current_workspace_admin
        # This would need proper admin check - simplified for now
        pass

    return api_key


@router.patch(
    "/api-keys/{key_id}",
    response_model=APIKeyPublic,
    summary="Update API key",
    description="Update API key settings (name, scopes, rate limit, expiration).",
)
async def update_api_key(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    key_id: UUID,
    api_key_in: APIKeyUpdate,
) -> APIKeyPublic:
    """Update API key."""
    usage_service = UsageService(session, workspace.id)
    api_key = await usage_service.update_api_key(key_id, current_user.id, api_key_in)
    if not api_key:
        raise NotFoundError("APIKey", key_id)
    return api_key


@router.delete(
    "/api-keys/{key_id}",
    summary="Revoke API key",
    description="Revoke an API key.",
)
async def revoke_api_key(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    key_id: UUID,
    reason: str | None = None,
) -> dict:
    """Revoke API key."""
    usage_service = UsageService(session, workspace.id)
    await usage_service.revoke_api_key(key_id, current_user.id, reason)
    return {"message": "API key revoked"}


@router.post(
    "/api-keys/{key_id}/rotate",
    response_model=APIKeyPublic,
    summary="Rotate API key",
    description="Generate a new key value for an existing API key.",
)
async def rotate_api_key(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    key_id: UUID,
) -> APIKeyPublic:
    """Rotate API key."""
    usage_service = UsageService(session, workspace.id)
    api_key = await usage_service.rotate_api_key(key_id, current_user.id)
    if not api_key:
        raise NotFoundError("APIKey", key_id)
    return api_key