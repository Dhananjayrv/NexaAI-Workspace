"""
Project repository for NexaAI Workspace.
"""
from typing: Optional, Sequence
from uuid: UUID

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio: AsyncSession

from app.models import Project, ProjectCreate, ProjectUpdate
from app.repositories.base import BaseRepository


class ProjectRepository(BaseRepository[Project, ProjectCreate, ProjectUpdate]):
    """Project repository with project-specific queries."""

    def __init__(self, session: AsyncSession):
        super().__init__(session, Project)

    async def get_by_workspace_and_name(self, workspace_id: UUID, name: str) -> Optional[Project]:
        """Get project by workspace and name."""
        result = await self.session.execute(
            select(Project).where(
                Project.workspace_id == workspace_id,
                Project.name == name,
            )
        )
        return result.scalar_one_or_none()

    async def list_workspace_projects(
        self,
        workspace_id: UUID,
        skip: int = 0,
        limit: int = 100,
        status: str | None = None,
        visibility: str | None = None,
    ) -> Sequence[Project]:
        """List projects in a workspace."""
        filters = {"workspace_id": workspace_id}
        if status:
            filters["status"] = status
        if visibility:
            filters["visibility"] = visibility

        return await self.list(skip, limit, filters=filters)