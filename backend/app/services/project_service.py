"""
Project service for NexaAI Workspace.

Handles project CRUD within workspaces.
"""
from typing import Optional
from uuid import UUID

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, ForbiddenError, ErrorCode
from app.models import Project, ProjectCreate, ProjectUpdate, ProjectStatus, ProjectVisibility
from app.models.workspace import Workspace


class ProjectService:
    """Project management service."""

    def __init__(self, session: AsyncSession):
        self.session = session

    # ============================================================
    # PROJECT CRUD
    # ============================================================

    async def create_project(
        self, owner: User, workspace: Workspace, project_in: ProjectCreate
    ) -> Project:
        """Create a new project."""
        # Check name uniqueness within workspace
        result = await self.session.execute(
            select(Project).where(
                Project.workspace_id == workspace.id,
                Project.name == project_in.name,
            )
        )
        if result.scalar_one_or_none():
            from app.core.exceptions import ConflictError
            raise ConflictError(
                message="Project with this name already exists in workspace",
                error_code=ErrorCode.DUPLICATE_NAME,
            )

        project = Project(
            name=project_in.name,
            description=project_in.description,
            workspace_id=workspace.id,
            owner_id=owner.id,
            settings={},
            status=ProjectStatus.ACTIVE,
            visibility=ProjectVisibility.PRIVATE,
        )

        self.session.add(project)
        await self.session.commit()
        await self.session.refresh(project)

        return project

    async def list_projects(
        self,
        workspace: Workspace,
        pagination,
        sort,
        status: str | None = None,
        visibility: str | None = None,
    ) -> list[Project]:
        """List workspace projects."""
        query = select(Project).where(Project.workspace_id == workspace.id)

        if status:
            query = query.where(Project.status == status)
        if visibility:
            query = query.where(Project.visibility == visibility)

        # Apply sorting
        order_by = sort.get_order_by(Project)
        query = query.order_by(order_by)

        # Paginate
        query = query.offset(pagination.offset).limit(pagination.limit)
        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def get_project_by_id(self, project_id: UUID) -> Project | None:
        """Get project by ID."""
        result = await self.session.execute(
            select(Project).where(Project.id == project_id)
        )
        return result.scalar_one_or_none()

    async def update_project(
        self, project: Project, project_in: ProjectUpdate
    ) -> Project:
        """Update project."""
        update_data = project_in.model_dump(exclude_unset=True)

        if "name" in update_data:
            # Check uniqueness
            result = await self.session.execute(
                select(Project).where(
                    Project.workspace_id == project.workspace_id,
                    Project.name == update_data["name"],
                    Project.id != project.id,
                )
            )
            if result.scalar_one_or_none():
                from app.core.exceptions import ConflictError
                raise ConflictError(
                    message="Project with this name already exists",
                    error_code=ErrorCode.DUPLICATE_NAME,
                )

        for field, value in update_data.items():
            setattr(project, field, value)

        self.session.add(project)
        await self.session.commit()
        await self.session.refresh(project)

        return project

    async def delete_project(self, project: Project) -> None:
        """Delete project."""
        await self.session.delete(project)
        await self.session.commit()

    async def archive_project(self, project: Project) -> Project:
        """Archive project."""
        project.status = ProjectStatus.ARCHIVED
        self.session.add(project)
        await self.session.commit()
        await self.session.refresh(project)
        return project

    async def restore_project(self, project: Project) -> Project:
        """Restore archived project."""
        project.status = ProjectStatus.ACTIVE
        self.session.add(project)
        await self.session.commit()
        await self.session.refresh(project)
        return project

    async def update_settings(self, project: Project, settings: dict) -> Project:
        """Update project settings."""
        project.settings = {**project.settings, **settings}
        self.session.add(project)
        await self.session.commit()
        await self.session.refresh(project)
        return project

    async def get_stats(self, project: Project) -> dict:
        """Get project statistics."""
        # These would be denormalized or computed
        return {
            "conversation_count": project.conversation_count,
            "message_count": project.message_count,
            "file_count": project.file_count,
            "total_tokens_used": project.total_tokens_used,
            "total_cost_usd": project.total_cost_usd,
        }


# Import at bottom
from app.models import User