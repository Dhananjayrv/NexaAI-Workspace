"""
API Dependencies for NexaAI Workspace.

Provides database session dependencies (async), authentication,
authorization, workspace context, and pagination dependencies.
"""
from collections.abc import Generator
from typing import Annotated, AsyncGenerator, Optional
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer, APIKeyHeader
from jwt.exceptions import InvalidTokenError
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import Session

from app.core import security
from app.core.config import settings
from app.core.db import sync_engine
from app.core.db_async import async_session_factory, get_async_session_context
from app.core.exceptions import (
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    ErrorCode,
)
from app.models import TokenPayload, User, Workspace, WorkspaceMember, Project

# ============================================================
# OAUTH2 SCHEMES
# ============================================================

reusable_oauth2 = OAuth2PasswordBearer(
    tokenUrl=f"{settings.API_V1_STR}/login/access-token",
    auto_error=False,  # We handle errors manually for better messages
)

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


# ============================================================
# DATABASE DEPENDENCIES
# ============================================================

def get_db() -> Generator[Session]:
    """Get synchronous database session (legacy/compat)."""
    with Session(sync_engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_db)]


async def get_async_db() -> AsyncGenerator[AsyncSession]:
    """Get asynchronous database session."""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


AsyncSessionDep = Annotated[AsyncSession, Depends(get_async_db)]


# ============================================================
# AUTHENTICATION DEPENDENCIES
# ============================================================

TokenDep = Annotated[Optional[str], Depends(reusable_oauth2)]
APIKeyDep = Annotated[Optional[str], Depends(api_key_header)]


async def get_current_user_async(
    session: AsyncSessionDep,
    token: TokenDep,
) -> User:
    """Get current user from JWT token (async version)."""
    if not token:
        raise UnauthorizedError(
            message="Authentication required",
            error_code=ErrorCode.UNAUTHORIZED,
        )

    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[security.ALGORITHM]
        )
        token_data = TokenPayload(payload)
    except (InvalidTokenError, ValidationError):
        raise UnauthorizedError(
            message="Could not validate credentials",
            error_code=ErrorCode.TOKEN_INVALID,
        )

    # Handle both string and UUID sub
    user_id = token_data.user_id
    if not user_id:
        raise UnauthorizedError(
            message="Invalid token: missing subject",
            error_code=ErrorCode.TOKEN_INVALID,
        )

    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user:
        raise NotFoundError("User", user_id)
    if not user.is_active:
        raise ForbiddenError(
            message="Inactive user account",
            error_code=ErrorCode.ACCOUNT_INACTIVE,
        )

    # Attach token payload to request state for rate limiting
    # This would be set by middleware in practice
    return user


def get_current_user_sync(
    session: SessionDep,
    token: TokenDep,
) -> User:
    """Get current user from JWT token (sync version - legacy)."""
    if not token:
        raise UnauthorizedError(
            message="Authentication required",
            error_code=ErrorCode.UNAUTHORIZED,
        )

    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[security.ALGORITHM]
        )
        token_data = TokenPayload(payload)
    except (InvalidTokenError, ValidationError):
        raise UnauthorizedError(
            message="Could not validate credentials",
            error_code=ErrorCode.TOKEN_INVALID,
        )

    user_id = token_data.user_id
    if not user_id:
        raise UnauthorizedError(
            message="Invalid token: missing subject",
            error_code=ErrorCode.TOKEN_INVALID,
        )

    user = session.get(User, user_id)
    if not user:
        raise NotFoundError("User", user_id)
    if not user.is_active:
        raise ForbiddenError(
            message="Inactive user account",
            error_code=ErrorCode.ACCOUNT_INACTIVE,
        )

    return user


# Use async version as default
get_current_user = get_current_user_async
CurrentUser = Annotated[User, Depends(get_current_user)]


async def get_current_user_from_api_key(
    session: AsyncSessionDep,
    api_key: APIKeyDep,
) -> User:
    """Get current user from API key."""
    if not api_key:
        raise UnauthorizedError(
            message="API key required",
            error_code=ErrorCode.INVALID_API_KEY,
        )

    from app.models import APIKey
    from sqlalchemy import select

    # Extract prefix to find candidate keys
    prefix = api_key[:12] if len(api_key) >= 12 else api_key

    result = await session.execute(
        select(APIKey).where(
            APIKey.key_prefix == prefix,
            APIKey.is_active == True,
        )
    )
    api_keys = result.scalars().all()

    # Verify against each candidate (constant time for each)
    for key_record in api_keys:
        if key_record.verify_key(api_key):
            # Check expiration
            if key_record.expires_at and key_record.expires_at < datetime.now(UTC):
                raise UnauthorizedError(
                    message="API key expired",
                    error_code=ErrorCode.EXPIRED_API_KEY,
                )

            # Get user
            result = await session.execute(
                select(User).where(User.id == key_record.user_id)
            )
            user = result.scalar_one_or_none()
            if not user or not user.is_active:
                raise ForbiddenError(
                    message="User account inactive",
                    error_code=ErrorCode.ACCOUNT_INACTIVE,
                )

            # Update usage stats
            key_record.last_used_at = datetime.now(UTC)
            key_record.use_count += 1
            session.add(key_record)

            return user

    raise UnauthorizedError(
        message="Invalid API key",
        error_code=ErrorCode.INVALID_API_KEY,
    )


# ============================================================
# AUTHORIZATION DEPENDENCIES
# ============================================================

def get_current_active_superuser(current_user: CurrentUser) -> User:
    """Ensure current user is a superuser."""
    if not current_user.is_superuser:
        raise ForbiddenError(
            message="Superuser privileges required",
            error_code=ErrorCode.INSUFFICIENT_PERMISSIONS,
        )
    return current_user


# ============================================================
# WORKSPACE CONTEXT DEPENDENCIES
# ============================================================

async def get_current_workspace(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace_id: UUID | None = None,
) -> Workspace:
    """Get current workspace from context or header."""
    # If workspace_id provided, use it
    if workspace_id:
        result = await session.execute(
            select(Workspace).where(Workspace.id == workspace_id)
        )
        workspace = result.scalar_one_or_none()
        if not workspace:
            raise NotFoundError("Workspace", workspace_id)
    else:
        # Get user's first workspace membership
        result = await session.execute(
            select(Workspace)
            .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
            .where(WorkspaceMember.user_id == current_user.id)
            .where(WorkspaceMember.is_active == True)
            .where(Workspace.status == "active")
            .limit(1)
        )
        workspace = result.scalar_one_or_none()
        if not workspace:
            raise NotFoundError(
                "Workspace",
                details={"message": "No active workspace found for user"},
            )

    # Verify membership
    result = await session.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace.id,
            WorkspaceMember.user_id == current_user.id,
            WorkspaceMember.is_active == True,
        )
    )
    membership = result.scalar_one_or_none()
    if not membership:
        raise ForbiddenError(
            message="Not a member of this workspace",
            error_code=ErrorCode.WORKSPACE_ACCESS_DENIED,
        )

    return workspace


async def get_current_workspace_admin(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace_id: UUID | None = None,
) -> Workspace:
    """Get current workspace and verify admin/owner access."""
    workspace = await get_current_workspace(session, current_user, workspace_id)

    result = await session.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace.id,
            WorkspaceMember.user_id == current_user.id,
            WorkspaceMember.is_active == True,
            WorkspaceMember.role.in_(["owner", "admin"]),
        )
    )
    membership = result.scalar_one_or_none()
    if not membership:
        raise ForbiddenError(
            message="Admin access required",
            error_code=ErrorCode.INSUFFICIENT_PERMISSIONS,
        )

    return workspace


CurrentWorkspace = Annotated[Workspace, Depends(get_current_workspace)]
AdminWorkspace = Annotated[Workspace, Depends(get_current_workspace_admin)]


async def get_current_workspace_owner(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace_id: UUID | None = None,
) -> Workspace:
    """Get current workspace and verify owner access."""
    workspace = await get_current_workspace(session, current_user, workspace_id)

    if workspace.owner_id != current_user.id:
        raise ForbiddenError(
            message="Workspace owner access required",
            error_code=ErrorCode.INSUFFICIENT_PERMISSIONS,
        )

    return workspace


OwnerWorkspace = Annotated[Workspace, Depends(get_current_workspace_owner)]


# ============================================================
# PROJECT CONTEXT DEPENDENCIES
# ============================================================

async def get_current_project(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    project_id: UUID,
) -> Project:
    """Get project by ID within workspace context."""
    from app.models import Project
    from sqlalchemy import select

    result = await session.execute(
        select(Project).where(
            Project.id == project_id,
            Project.workspace_id == workspace.id,
        )
    )
    project = result.scalar_one_or_none()
    if not project:
        raise NotFoundError("Project", project_id)

    # Check visibility permissions
    if project.visibility == "private":
        # Only owner and explicit members can access
        if project.owner_id != current_user.id:
            # Check workspace membership with sufficient role
            result = await session.execute(
                select(WorkspaceMember).where(
                    WorkspaceMember.workspace_id == workspace.id,
                    WorkspaceMember.user_id == current_user.id,
                    WorkspaceMember.is_active == True,
                    WorkspaceMember.role.in_(["owner", "admin"]),
                )
            )
            membership = result.scalar_one_or_none()
            if not membership:
                raise ForbiddenError(
                    message="Access denied to private project",
                    error_code=ErrorCode.PROJECT_ACCESS_DENIED,
                )

    return project


async def get_current_project_admin(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: AdminWorkspace,
    project_id: UUID,
) -> Project:
    """Get project and verify admin access."""
    project = await get_current_project(session, current_user, workspace, project_id)

    # For project admin, need workspace admin or project owner
    if project.owner_id != current_user.id:
        # Already verified workspace admin via AdminWorkspace
        pass

    return project


# ============================================================
# PAGINATION DEPENDENCIES
# ============================================================

from pydantic import BaseModel, Field


class PaginationParams(BaseModel):
    """Pagination parameters."""

    page: int = Field(default=1, ge=1, description="Page number (1-indexed)")
    page_size: int = Field(default=20, ge=1, le=100, description="Items per page")

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size

    @property
    def limit(self) -> int:
        return self.page_size


PaginationDep = Annotated[PaginationParams, Depends()]


# ============================================================
# SORTING DEPENDENCIES
# ============================================================

class SortParams(BaseModel):
    """Sorting parameters."""

    sort_by: str | None = Field(default=None, description="Field to sort by")
    sort_order: str = Field(default="desc", pattern="^(asc|desc)$", description="Sort order")

    def get_order_by(self, model, default_field: str = "created_at"):
        """Get SQLAlchemy order_by clause."""
        from sqlalchemy import asc, desc

        field = self.sort_by or default_field
        if hasattr(model, field):
            column = getattr(model, field)
            return desc(column) if self.sort_order == "desc" else asc(column)
        return desc(getattr(model, default_field))


SortDep = Annotated[SortParams, Depends()]


# ============================================================
# OPTIONAL DEPENDENCIES
# ============================================================

async def get_optional_current_user(
    session: AsyncSessionDep,
    token: TokenDep,
) -> User | None:
    """Get current user if token provided, otherwise None."""
    if not token:
        return None
    try:
        return await get_current_user_async(session, token)
    except (UnauthorizedError, ForbiddenError, NotFoundError):
        return None


OptionalCurrentUser = Annotated[User | None, Depends(get_optional_current_user)]


# ============================================================
# REQUEST CONTEXT
# ============================================================

from datetime import UTC, datetime


async def get_request_context(request: Request) -> dict:
    """Extract request context for logging/auditing."""
    return {
        "request_id": getattr(request.state, "request_id", None),
        "method": request.method,
        "path": request.url.path,
        "query_params": dict(request.query_params),
        "client_ip": request.client.host if request.client else None,
        "user_agent": request.headers.get("user-agent"),
        "timestamp": datetime.now(UTC).isoformat(),
    }


RequestContextDep = Annotated[dict, Depends(get_request_context)]


# Import at bottom to avoid circular imports
from datetime import UTC, datetime