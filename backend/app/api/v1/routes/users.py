"""
User management routes for NexaAI Workspace.

Handles user profile, preferences, and admin user management.
"""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    AsyncSessionDep,
    CurrentUser,
    PaginationDep,
    SortDep,
    get_current_active_superuser,
)
from app.core.exceptions import NotFoundError, ForbiddenError, ErrorCode
from app.models import User, UserPublic, UsersPublic, UserUpdate
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["users"])


# ============================================================
# CURRENT USER ENDPOINTS
# ============================================================

@router.get(
    "/me",
    response_model=UserPublic,
    summary="Get current user profile",
    description="Get detailed profile of currently authenticated user.",
)
async def read_user_me(current_user: CurrentUser) -> UserPublic:
    """Get current user profile."""
    return current_user


@router.patch(
    "/me",
    response_model=UserPublic,
    summary="Update current user profile",
    description="Update profile of currently authenticated user.",
)
async def update_user_me(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    user_in: UserUpdate,
) -> UserPublic:
    """Update current user profile."""
    user_service = UserService(session)
    user = await user_service.update_user(current_user, user_in)
    return user


@router.delete(
    "/me",
    summary="Delete own account",
    description="Delete currently authenticated user's account.",
)
async def delete_user_me(
    session: AsyncSessionDep,
    current_user: CurrentUser,
) -> dict:
    """Delete own account."""
    user_service = UserService(session)
    await user_service.delete_user(current_user)
    return {"message": "Account deleted successfully"}


@router.get(
    "/me/preferences",
    summary="Get user preferences",
    description="Get user preferences and settings.",
)
async def get_user_preferences(current_user: CurrentUser) -> dict:
    """Get user preferences."""
    return {
        "locale": current_user.locale,
        "timezone": current_user.timezone,
        "avatar_url": current_user.avatar_url,
        "email_verified": current_user.email_verified,
        "totp_enabled": current_user.totp_enabled,
    }


@router.patch(
    "/me/preferences",
    summary="Update user preferences",
    description="Update user preferences and settings.",
)
async def update_user_preferences(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    locale: str | None = None,
    timezone: str | None = None,
    avatar_url: str | None = None,
) -> dict:
    """Update user preferences."""
    user_service = UserService(session)
    user = await user_service.update_preferences(
        current_user, locale=locale, timezone=timezone, avatar_url=avatar_url
    )
    return {
        "locale": user.locale,
        "timezone": user.timezone,
        "avatar_url": user.avatar_url,
    }


# ============================================================
# ADMIN USER MANAGEMENT
# ============================================================

@router.get(
    "/",
    response_model=UsersPublic,
    dependencies=[Depends(get_current_active_superuser)],
    summary="List all users (admin)",
    description="Retrieve paginated list of all users. Superuser only.",
)
async def read_users(
    session: AsyncSessionDep,
    pagination: PaginationDep,
    sort: SortDep,
    email: str | None = Query(None, description="Filter by email"),
    is_active: bool | None = Query(None, description="Filter by active status"),
    is_superuser: bool | None = Query(None, description="Filter by superuser status"),
) -> UsersPublic:
    """List all users with pagination and filtering."""
    user_service = UserService(session)
    users, count = await user_service.list_users(
        pagination=pagination,
        sort=sort,
        email=email,
        is_active=is_active,
        is_superuser=is_superuser,
    )
    return UsersPublic(data=users, count=count)


@router.post(
    "/",
    response_model=UserPublic,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(get_current_active_superuser)],
    summary="Create user (admin)",
    description="Create a new user. Superuser only.",
)
async def create_user_admin(
    session: AsyncSessionDep,
    user_in: UserCreate,
) -> UserPublic:
    """Create new user (admin)."""
    user_service = UserService(session)
    user = await user_service.create_user(user_in)
    return user


@router.get(
    "/{user_id}",
    response_model=UserPublic,
    dependencies=[Depends(get_current_active_superuser)],
    summary="Get user by ID (admin)",
    description="Get specific user by ID. Superuser only.",
)
async def read_user_by_id(
    session: AsyncSessionDep,
    user_id: UUID,
) -> UserPublic:
    """Get user by ID."""
    user_service = UserService(session)
    user = await user_service.get_user_by_id(user_id)
    if not user:
        raise NotFoundError("User", user_id)
    return user


@router.patch(
    "/{user_id}",
    response_model=UserPublic,
    dependencies=[Depends(get_current_active_superuser)],
    summary="Update user (admin)",
    description="Update a user. Superuser only.",
)
async def update_user_admin(
    session: AsyncSessionDep,
    user_id: UUID,
    user_in: UserUpdate,
) -> UserPublic:
    """Update user (admin)."""
    user_service = UserService(session)
    user = await user_service.get_user_by_id(user_id)
    if not user:
        raise NotFoundError("User", user_id)
    user = await user_service.update_user(user, user_in)
    return user


@router.delete(
    "/{user_id}",
    dependencies=[Depends(get_current_active_superuser)],
    summary="Delete user (admin)",
    description="Delete a user. Superuser only.",
)
async def delete_user_admin(
    session: AsyncSessionDep,
    user_id: UUID,
    current_user: CurrentUser,
) -> dict:
    """Delete user (admin)."""
    if user_id == current_user.id:
        raise ForbiddenError("Cannot delete yourself")
    user_service = UserService(session)
    await user_service.delete_user_by_id(user_id)
    return {"message": "User deleted successfully"}


@router.post(
    "/{user_id}/activate",
    response_model=UserPublic,
    dependencies=[Depends(get_current_active_superuser)],
    summary="Activate user (admin)",
    description="Activate a deactivated user. Superuser only.",
)
async def activate_user(
    session: AsyncSessionDep,
    user_id: UUID,
) -> UserPublic:
    """Activate user."""
    user_service = UserService(session)
    user = await user_service.set_user_active(user_id, True)
    if not user:
        raise NotFoundError("User", user_id)
    return user


@router.post(
    "/{user_id}/deactivate",
    response_model=UserPublic,
    dependencies=[Depends(get_current_active_superuser)],
    summary="Deactivate user (admin)",
    description="Deactivate a user. Superuser only.",
)
async def deactivate_user(
    session: AsyncSessionDep,
    user_id: UUID,
) -> UserPublic:
    """Deactivate user."""
    user_service = UserService(session)
    user = await user_service.set_user_active(user_id, False)
    if not user:
        raise NotFoundError("User", user_id)
    return user