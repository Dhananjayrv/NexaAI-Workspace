"""
Project management routes for NexaAI Workspace.

Handles project CRUD within workspaces.
"""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    AdminWorkspace,
    AsyncSessionDep,
    CurrentUser,
    CurrentWorkspace,
    PaginationDep,
    SortDep,
    get_current_project,
    get_current_project_admin,
)
from app.core.exceptions import NotFoundError, ForbiddenError, ErrorCode
from app.models import (
    Project,
    ProjectCreate,
    ProjectUpdate,
    ProjectPublic,
)
from app.services.project_service import ProjectService

router = APIRouter(prefix="/projects", tags=["projects"])


# ============================================================
# PROJECT CRUD
# ============================================================

@router.post(
    "/",
    response_model=ProjectPublic,
    status_code=status.HTTP_201_CREATED,
    summary="Create project",
    description="Create a new project in the current workspace.",
)
async def create_project(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    project_in: ProjectCreate,
) -> ProjectPublic:
    """Create a new project."""
    project_service = ProjectService(session)
    project = await project_service.create_project(current_user, workspace, project_in)
    return project


@router.get(
    "/",
    response_model=list[ProjectPublic],
    summary="List workspace projects",
    description="List all projects in the current workspace.",
)
async def list_projects(
    session: AsyncSessionDep,
    workspace: CurrentWorkspace,
    pagination: PaginationDep,
    sort: SortDep,
    status: str | None = Query(None, description="Filter by status"),
    visibility: str | None = Query(None, description="Filter by visibility"),
) -> list[ProjectPublic]:
    """List workspace projects."""
    project_service = ProjectService(session)
    projects = await project_service.list_projects(
        workspace, pagination, sort, status=status, visibility=visibility
    )
    return projects


@router.get(
    "/{project_id}",
    response_model=ProjectPublic,
    summary="Get project",
    description="Get project details. Requires appropriate visibility permissions.",
)
async def get_project(
    project: Annotated[Project, Depends(get_current_project)],
) -> ProjectPublic:
    """Get project details."""
    return project


@router.patch(
    "/{project_id}",
    response_model=ProjectPublic,
    summary="Update project",
    description="Update project. Requires admin/owner role in workspace or project owner.",
)
async def update_project(
    session: AsyncSessionDep,
    project: Annotated[Project, Depends(get_current_project_admin)],
    project_in: ProjectUpdate,
) -> ProjectPublic:
    """Update project."""
    project_service = ProjectService(session)
    project = await project_service.update_project(project, project_in)
    return project


@router.delete(
    "/{project_id}",
    summary="Delete project",
    description="Delete project. Requires admin/owner role in workspace or project owner.",
)
async def delete_project(
    session: AsyncSessionDep,
    project: Annotated[Project, Depends(get_current_project_admin)],
    current_user: CurrentUser,
) -> dict:
    """Delete project."""
    project_service = ProjectService(session)
    await project_service.delete_project(project)
    return {"message": "Project deleted successfully"}


@router.post(
    "/{project_id}/archive",
    response_model=ProjectPublic,
    summary="Archive project",
    description="Archive a project. Requires admin/owner role.",
)
async def archive_project(
    session: AsyncSessionDep,
    project: Annotated[Project, Depends(get_current_project_admin)],
) -> ProjectPublic:
    """Archive project."""
    project_service = ProjectService(session)
    project = await project_service.archive_project(project)
    return project


@router.post(
    "/{project_id}/restore",
    response_model=ProjectPublic,
    summary="Restore project",
    description="Restore an archived project. Requires admin/owner role.",
)
async def restore_project(
    session: AsyncSessionDep,
    project: Annotated[Project, Depends(get_current_project_admin)],
) -> ProjectPublic:
    """Restore project."""
    project_service = ProjectService(session)
    project = await project_service.restore_project(project)
    return project


# ============================================================
# PROJECT SETTINGS
# ============================================================

@router.get(
    "/{project_id}/settings",
    summary="Get project settings",
    description="Get project settings.",
)
async def get_project_settings(
    project: Annotated[Project, Depends(get_current_project)],
) -> dict:
    """Get project settings."""
    return project.settings


@router.patch(
    "/{project_id}/settings",
    summary="Update project settings",
    description="Update project settings. Requires admin/owner role.",
)
async def update_project_settings(
    session: AsyncSessionDep,
    project: Annotated[Project, Depends(get_current_project_admin)],
    settings: dict,
) -> dict:
    """Update project settings."""
    project_service = ProjectService(session)
    project = await project_service.update_settings(project, settings)
    return project.settings


@router.get(
    "/{project_id}/stats",
    summary="Get project statistics",
    description="Get project statistics including conversation/message counts.",
)
async def get_project_stats(
    session: AsyncSessionDep,
    project: Annotated[Project, Depends(get_current_project)],
) -> dict:
    """Get project statistics."""
    project_service = ProjectService(session)
    stats = await project_service.get_stats(project)
    return stats