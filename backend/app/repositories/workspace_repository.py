"""
Workspace repository for NexaAI Workspace.
"""
from typing import Optional, Sequence
from uuid import UUID

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Workspace, WorkspaceCreate, WorkspaceUpdate, WorkspaceMember, WorkspaceInvitation
from app.repositories.base import BaseRepository


class WorkspaceRepository(BaseRepository[Workspace, WorkspaceCreate, WorkspaceUpdate]):
    """Workspace repository with workspace-specific queries."""

    def __init__(self, session: AsyncSession):
        super().__init__(session, Workspace)

    async def get_by_slug(self, slug: str) -> Optional[Workspace]:
        """Get workspace by slug."""
        return await self.get_by_field("slug", slug)

    async def get_user_workspaces(self, user_id: UUID) -> Sequence[Workspace]:
        """Get workspaces user is a member of."""
        from sqlalchemy import select
        from app.models import WorkspaceMember

        result = await self.session.execute(
            select(Workspace)
            .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
            .where(WorkspaceMember.user_id == user_id)
            .where(WorkspaceMember.is_active == True)
            .where(Workspace.status == "active")
        )
        return result.scalars().all()

    async def get_member(self, workspace_id: UUID, user_id: UUID) -> Optional[WorkspaceMember]:
        """Get workspace member."""
        from app.models import WorkspaceMember
        result = await self.session.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace_id,
                WorkspaceMember.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_invitation(self, workspace_id: UUID, email: str) -> Optional[WorkspaceInvitation]:
        """Get workspace invitation."""
        from app.models import WorkspaceInvitation
        result = await self.session.execute(
            select(WorkspaceInvitation).where(
                WorkspaceInvitation.workspace_id == workspace_id,
                WorkspaceInvitation.email == email,
            )
        )
        return result.scalar_one_or_none()

    async def get_invitation_by_token(self, token: str) -> Optional[WorkspaceInvitation]:
        """Get invitation by token."""
        from app.models import WorkspaceInvitation
        return await self.get_by_field("token", token)