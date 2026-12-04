"""
Workspace management routes for NexaAI Workspace.

Handles workspace CRUD, members, invitations, and settings.
"""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from pydantic import EmailStr
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    AdminWorkspace,
    AsyncSessionDep,
    CurrentUser,
    CurrentWorkspace,
    PaginationDep,
    SortDep,
)
from app.core.exceptions import NotFoundError, ForbiddenError, ConflictError, ErrorCode
from app.models import (
    Workspace,
    WorkspaceCreate,
    WorkspaceUpdate,
    WorkspacePublic,
    WorkspaceMember,
    WorkspaceMemberPublic,
    WorkspaceMembersPublic,
    WorkspaceMemberUpdate,
    WorkspaceInvitation,
    WorkspaceInvitationCreate,
    WorkspaceInvitationPublic,
    WorkspaceInvitationUpdate,
    WorkspaceInvitationCreate as InviteCreate,
)
from app.services.workspace_service import WorkspaceService

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


# ============================================================
# WORKSPACE CRUD
# ============================================================

@router.post(
    "/",
    response_model=WorkspacePublic,
    status_code=status.HTTP_201_CREATED,
    summary="Create workspace",
    description="Create a new workspace. The creator becomes the owner.",
)
async def create_workspace(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace_in: WorkspaceCreate,
) -> WorkspacePublic:
    """Create a new workspace."""
    workspace_service = WorkspaceService(session)
    workspace = await workspace_service.create_workspace(current_user, workspace_in)
    return workspace


@router.get(
    "/",
    response_model=list[WorkspacePublic],
    summary="List user workspaces",
    description="List all workspaces the current user is a member of.",
)
async def list_workspaces(
    session: AsyncSessionDep,
    current_user: CurrentUser,
) -> list[WorkspacePublic]:
    """List user's workspaces."""
    workspace_service = WorkspaceService(session)
    workspaces = await workspace_service.get_user_workspaces(current_user)
    return workspaces


@router.get(
    "/{workspace_id}",
    response_model=WorkspacePublic,
    summary="Get workspace",
    description="Get workspace details. Requires membership.",
)
async def get_workspace(
    workspace: CurrentWorkspace,
) -> WorkspacePublic:
    """Get workspace details."""
    return workspace


@router.patch(
    "/{workspace_id}",
    response_model=WorkspacePublic,
    summary="Update workspace",
    description="Update workspace settings. Requires admin/owner role.",
)
async def update_workspace(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    workspace_in: WorkspaceUpdate,
) -> WorkspacePublic:
    """Update workspace."""
    workspace_service = WorkspaceService(session)
    workspace = await workspace_service.update_workspace(workspace, workspace_in)
    return workspace


@router.delete(
    "/{workspace_id}",
    summary="Delete workspace",
    description="Delete workspace. Requires owner role.",
)
async def delete_workspace(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    current_user: CurrentUser,
) -> dict:
    """Delete workspace (owner only)."""
    if workspace.owner_id != current_user.id:
        raise ForbiddenError("Only workspace owner can delete workspace")
    workspace_service = WorkspaceService(session)
    await workspace_service.delete_workspace(workspace)
    return {"message": "Workspace deleted successfully"}


# ============================================================
# WORKSPACE MEMBERS
# ============================================================

@router.get(
    "/{workspace_id}/members",
    response_model=WorkspaceMembersPublic,
    summary="List workspace members",
    description="List all members of a workspace. Requires membership.",
)
async def list_workspace_members(
    session: AsyncSessionDep,
    workspace: CurrentWorkspace,
    pagination: PaginationDep,
    role: str | None = Query(None, description="Filter by role"),
) -> WorkspaceMembersPublic:
    """List workspace members."""
    workspace_service = WorkspaceService(session)
    members, count = await workspace_service.list_members(
        workspace, pagination, role=role
    )
    return WorkspaceMembersPublic(data=members, count=count)


@router.post(
    "/{workspace_id}/members",
    response_model=WorkspaceMemberPublic,
    status_code=status.HTTP_201_CREATED,
    summary="Add member to workspace",
    description="Add a member to workspace by user ID. Requires admin/owner role.",
)
async def add_workspace_member(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    user_id: UUID,
    role: str = "member",
) -> WorkspaceMemberPublic:
    """Add member to workspace."""
    workspace_service = WorkspaceService(session)
    member = await workspace_service.add_member(workspace, user_id, role)
    return member


@router.patch(
    "/{workspace_id}/members/{user_id}",
    response_model=WorkspaceMemberPublic,
    summary="Update workspace member",
    description="Update member role or status. Requires admin/owner role.",
)
async def update_workspace_member(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    user_id: UUID,
    member_in: WorkspaceMemberUpdate,
) -> WorkspaceMemberPublic:
    """Update workspace member."""
    workspace_service = WorkspaceService(session)
    member = await workspace_service.update_member(workspace, user_id, member_in)
    if not member:
        raise NotFoundError("WorkspaceMember", user_id)
    return member


@router.delete(
    "/{workspace_id}/members/{user_id}",
    summary="Remove workspace member",
    description="Remove a member from workspace. Requires admin/owner role.",
)
async def remove_workspace_member(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    user_id: UUID,
    current_user: CurrentUser,
) -> dict:
    """Remove workspace member."""
    if user_id == current_user.id:
        raise ForbiddenError("Cannot remove yourself")
    workspace_service = WorkspaceService(session)
    await workspace_service.remove_member(workspace, user_id)
    return {"message": "Member removed successfully"}


# ============================================================
# WORKSPACE INVITATIONS
# ============================================================

@router.post(
    "/{workspace_id}/invitations",
    response_model=WorkspaceInvitationPublic,
    status_code=status.HTTP_201_CREATED,
    summary="Invite user to workspace",
    description="Send invitation email to join workspace. Requires admin/owner role.",
)
async def invite_to_workspace(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    current_user: CurrentUser,
    invitation_in: InviteCreate,
) -> WorkspaceInvitationPublic:
    """Invite user to workspace."""
    workspace_service = WorkspaceService(session)
    invitation = await workspace_service.create_invitation(
        workspace, current_user, invitation_in
    )
    return invitation


@router.get(
    "/{workspace_id}/invitations",
    response_model=list[WorkspaceInvitationPublic],
    summary="List workspace invitations",
    description="List all pending invitations for a workspace. Requires admin/owner role.",
)
async def list_workspace_invitations(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
) -> list[WorkspaceInvitationPublic]:
    """List workspace invitations."""
    workspace_service = WorkspaceService(session)
    invitations = await workspace_service.list_invitations(workspace)
    return invitations


@router.post(
    "/invitations/accept",
    response_model=WorkspacePublic,
    summary="Accept workspace invitation",
    description="Accept a workspace invitation using token.",
)
async def accept_invitation(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    token: str,
) -> WorkspacePublic:
    """Accept workspace invitation."""
    workspace_service = WorkspaceService(session)
    workspace = await workspace_service.accept_invitation(current_user, token)
    return workspace


@router.post(
    "/invitations/decline",
    response_model=dict,
    summary="Decline workspace invitation",
    description="Decline a workspace invitation using token.",
)
async def decline_invitation(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    token: str,
) -> dict:
    """Decline workspace invitation."""
    workspace_service = WorkspaceService(session)
    await workspace_service.decline_invitation(current_user, token)
    return {"message": "Invitation declined"}


@router.delete(
    "/{workspace_id}/invitations/{invitation_id}",
    summary="Revoke workspace invitation",
    description="Revoke a pending invitation. Requires admin/owner role.",
)
async def revoke_invitation(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    invitation_id: UUID,
) -> dict:
    """Revoke workspace invitation."""
    workspace_service = WorkspaceService(session)
    await workspace_service.revoke_invitation(workspace, invitation_id)
    return {"message": "Invitation revoked"}


# ============================================================
# WORKSPACE SETTINGS
# ============================================================

@router.get(
    "/{workspace_id}/settings",
    summary="Get workspace settings",
    description="Get workspace settings. Requires admin/owner role.",
)
async def get_workspace_settings(
    workspace: AdminWorkspace,
) -> dict:
    """Get workspace settings."""
    return workspace.settings


@router.patch(
    "/{workspace_id}/settings",
    summary="Update workspace settings",
    description="Update workspace settings. Requires admin/owner role.",
)
async def update_workspace_settings(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    settings: dict,
) -> dict:
    """Update workspace settings."""
    workspace_service = WorkspaceService(session)
    workspace = await workspace_service.update_settings(workspace, settings)
    return workspace.settings


@router.get(
    "/{workspace_id}/usage",
    summary="Get workspace usage",
    description="Get workspace usage statistics. Requires admin/owner role.",
)
async def get_workspace_usage(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
) -> dict:
    """Get workspace usage statistics."""
    workspace_service = WorkspaceService(session)
    usage = await workspace_service.get_usage_stats(workspace)
    return usage