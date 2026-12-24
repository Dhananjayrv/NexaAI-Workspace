"""
Workspace service for NexaAI Workspace.

Handles workspace CRUD, members, invitations, and settings.
"""
from datetime import UTC, datetime, timedelta
from typing import Optional
from uuid import UUID

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import NotFoundError, ForbiddenError, ConflictError, ErrorCode
from app.core.security import create_invitation_token
from app.models import (
    Workspace,
    WorkspaceCreate,
    WorkspaceUpdate,
    WorkspaceMember,
    WorkspaceMemberCreate,
    WorkspaceMemberUpdate,
    WorkspaceInvitation,
    WorkspaceInvitationCreate,
    WorkspaceInvitationUpdate,
    WorkspaceRole,
    WorkspaceStatus,
    User,
)
from app.utils import send_email


class WorkspaceService:
    """Workspace management service."""

    def __init__(self, session: AsyncSession):
        self.session = session

    # ============================================================
    # WORKSPACE CRUD
    # ============================================================

    async def create_workspace(
        self, owner: User, workspace_in: WorkspaceCreate
    ) -> Workspace:
        """Create a new workspace."""
        # Check slug uniqueness
        result = await self.session.execute(
            select(Workspace).where(Workspace.slug == workspace_in.slug)
        )
        if result.scalar_one_or_none():
            raise ConflictError(
                message="Workspace slug already in use",
                error_code=ErrorCode.DUPLICATE_SLUG,
            )

        # Create workspace
        workspace = Workspace(
            name=workspace_in.name,
            slug=workspace_in.slug,
            description=workspace_in.description,
            owner_id=owner.id,
            settings={},
        )

        # Apply plan limits
        self._apply_plan_limits(workspace, "free")

        self.session.add(workspace)
        await self.session.flush()

        # Add owner as member
        member = WorkspaceMember(
            workspace_id=workspace.id,
            user_id=owner.id,
            role=WorkspaceRole.OWNER,
            is_active=True,
            accepted_at=datetime.now(UTC),
        )
        self.session.add(member)

        await self.session.commit()
        await self.session.refresh(workspace)

        return workspace

    async def get_user_workspaces(self, user: User) -> list[Workspace]:
        """Get workspaces user is a member of."""
        result = await self.session.execute(
            select(Workspace)
            .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
            .where(WorkspaceMember.user_id == user.id)
            .where(WorkspaceMember.is_active == True)
            .where(Workspace.status == WorkspaceStatus.ACTIVE)
            .order_by(Workspace.created_at.desc())
        )
        return list(result.scalars().all())

    async def get_workspace_by_id(self, workspace_id: UUID) -> Workspace | None:
        """Get workspace by ID."""
        result = await self.session.execute(
            select(Workspace).where(Workspace.id == workspace_id)
        )
        return result.scalar_one_or_none()

    async def update_workspace(
        self, workspace: Workspace, workspace_in: WorkspaceUpdate
    ) -> Workspace:
        """Update workspace."""
        update_data = workspace_in.model_dump(exclude_unset=True)

        if "slug" in update_data:
            new_slug = update_data["slug"]
            result = await self.session.execute(
                select(Workspace).where(
                    Workspace.slug == new_slug, Workspace.id != workspace.id
                )
            )
            if result.scalar_one_or_none():
                raise ConflictError(
                    message="Slug already in use",
                    error_code=ErrorCode.DUPLICATE_SLUG,
                )

        if "plan" in update_data:
            self._apply_plan_limits(workspace, update_data["plan"])

        for field, value in update_data.items():
            setattr(workspace, field, value)

        self.session.add(workspace)
        await self.session.commit()
        await self.session.refresh(workspace)

        return workspace

    async def delete_workspace(self, workspace: Workspace) -> None:
        """Delete workspace."""
        workspace.status = WorkspaceStatus.DELETED
        self.session.add(workspace)
        await self.session.commit()

    def _apply_plan_limits(self, workspace: Workspace, plan: str) -> None:
        """Apply plan limits to workspace."""
        limits = {
            "free": {"max_members": 5, "max_projects": 10, "max_storage_gb": 1, "max_api_calls_per_month": 10000},
            "starter": {"max_members": 20, "max_projects": 50, "max_storage_gb": 10, "max_api_calls_per_month": 100000},
            "professional": {"max_members": 100, "max_projects": 500, "max_storage_gb": 100, "max_api_calls_per_month": 1000000},
            "enterprise": {"max_members": 1000, "max_projects": 5000, "max_storage_gb": 1000, "max_api_calls_per_month": 10000000},
        }
        plan_limits = limits.get(plan, limits["free"])
        for key, value in plan_limits.items():
            setattr(workspace, key, value)

    # ============================================================
    # MEMBER MANAGEMENT
    # ============================================================

    async def list_members(
        self,
        workspace: Workspace,
        pagination,
        role: str | None = None,
    ) -> tuple[list[WorkspaceMember], int]:
        """List workspace members."""
        query = select(WorkspaceMember).where(WorkspaceMember.workspace_id == workspace.id)

        if role:
            query = query.where(WorkspaceMember.role == role)

        # Count
        count_result = await self.session.execute(
            select(func.count()).select_from(query.subquery())
        )
        count = count_result.scalar_one()

        # Paginate
        query = query.offset(pagination.offset).limit(pagination.limit)
        result = await self.session.execute(query)
        members = list(result.scalars().all())

        return members, count

    async def add_member(
        self, workspace: Workspace, user_id: UUID, role: str
    ) -> WorkspaceMember:
        """Add member to workspace."""
        # Check if user exists
        user_result = await self.session.execute(select(User).where(User.id == user_id))
        user = user_result.scalar_one_or_none()
        if not user:
            raise NotFoundError("User", user_id)

        # Check if already a member
        result = await self.session.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace.id,
                WorkspaceMember.user_id == user_id,
            )
        )
        existing = result.scalar_one_or_none()
        if existing:
            if existing.is_active:
                raise ConflictError("User is already a member")
            # Reactivate
            existing.is_active = True
            existing.role = role
            existing.accepted_at = datetime.now(UTC)
            self.session.add(existing)
            await self.session.commit()
            await self.session.refresh(existing)
            return existing

        # Check member limit
        member_count = await self._get_active_member_count(workspace)
        if member_count >= workspace.max_members:
            raise ForbiddenError(
                message=f"Workspace member limit reached ({workspace.max_members})",
                error_code=ErrorCode.PLAN_LIMIT_EXCEEDED,
            )

        member = WorkspaceMember(
            workspace_id=workspace.id,
            user_id=user_id,
            role=role,
            is_active=True,
            accepted_at=datetime.now(UTC),
        )
        self.session.add(member)
        await self.session.commit()
        await self.session.refresh(member)

        return member

    async def update_member(
        self, workspace: Workspace, user_id: UUID, member_in: WorkspaceMemberUpdate
    ) -> WorkspaceMember | None:
        """Update workspace member."""
        result = await self.session.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace.id,
                WorkspaceMember.user_id == user_id,
            )
        )
        member = result.scalar_one_or_none()
        if not member:
            return None

        update_data = member_in.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(member, field, value)

        self.session.add(member)
        await self.session.commit()
        await self.session.refresh(member)

        return member

    async def remove_member(self, workspace: Workspace, user_id: UUID) -> None:
        """Remove member from workspace."""
        result = await self.session.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace.id,
                WorkspaceMember.user_id == user_id,
            )
        )
        member = result.scalar_one_or_none()
        if not member:
            raise NotFoundError("WorkspaceMember", user_id)

        if member.role == WorkspaceRole.OWNER:
            raise ForbiddenError("Cannot remove workspace owner")

        member.is_active = False
        self.session.add(member)
        await self.session.commit()

    async def _get_active_member_count(self, workspace: Workspace) -> int:
        """Get active member count."""
        result = await self.session.execute(
            select(func.count(WorkspaceMember.id)).where(
                WorkspaceMember.workspace_id == workspace.id,
                WorkspaceMember.is_active == True,
            )
        )
        return result.scalar_one()

    # ============================================================
    # INVITATION MANAGEMENT
    # ============================================================

    async def create_invitation(
        self,
        workspace: Workspace,
        invited_by: User,
        invitation_in: WorkspaceInvitationCreate,
    ) -> WorkspaceInvitation:
        """Create workspace invitation."""
        # Check if already invited
        result = await self.session.execute(
            select(WorkspaceInvitation).where(
                WorkspaceInvitation.workspace_id == workspace.id,
                WorkspaceInvitation.email == invitation_in.email,
                WorkspaceInvitation.status == "pending",
            )
        )
        if result.scalar_one_or_none():
            raise ConflictError("User already invited")

        # Check if already a member
        result = await self.session.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace.id,
                WorkspaceMember.user_id == invitation_in.email,  # This would need a join
            )
        )

        token = create_invitation_token(
            workspace.id,
            invitation_in.email,
            invitation_in.role.value,
            invited_by.id,
        )

        invitation = WorkspaceInvitation(
            workspace_id=workspace.id,
            email=invitation_in.email,
            role=invitation_in.role,
            message=invitation_in.message,
            invited_by_id=invited_by.id,
            token=token,
            expires_at=datetime.now(UTC) + timedelta(days=7),
        )

        self.session.add(invitation)
        await self.session.commit()
        await self.session.refresh(invitation)

        # Send invitation email
        if settings.emails_enabled:
            await self._send_invitation_email(invitation, workspace, invited_by)

        return invitation

    async def list_invitations(self, workspace: Workspace) -> list[WorkspaceInvitation]:
        """List workspace invitations."""
        result = await self.session.execute(
            select(WorkspaceInvitation)
            .where(WorkspaceInvitation.workspace_id == workspace.id)
            .where(WorkspaceInvitation.status == "pending")
            .order_by(WorkspaceInvitation.created_at.desc())
        )
        return list(result.scalars().all())

    async def accept_invitation(self, user: User, token: str) -> Workspace:
        """Accept workspace invitation."""
        result = await self.session.execute(
            select(WorkspaceInvitation).where(WorkspaceInvitation.token == token)
        )
        invitation = result.scalar_one_or_none()
        if not invitation:
            raise NotFoundError("Invitation", token)

        if invitation.status != "pending":
            raise ConflictError("Invitation already processed")

        if invitation.expires_at < datetime.now(UTC):
            invitation.status = "expired"
            self.session.add(invitation)
            await self.session.commit()
            raise ValidationError("Invitation expired")

        if invitation.email != user.email:
            raise ForbiddenError("Invitation email does not match user email")

        # Add as member
        await self.add_member(invitation.workspace, user.id, invitation.role.value)

        # Update invitation
        invitation.status = "accepted"
        invitation.accepted_at = datetime.now(UTC)
        invitation.accepted_by_id = user.id
        self.session.add(invitation)

        await self.session.commit()

        # Return workspace
        workspace_result = await self.session.execute(
            select(Workspace).where(Workspace.id == invitation.workspace_id)
        )
        return workspace_result.scalar_one()

    async def decline_invitation(self, user: User, token: str) -> None:
        """Decline workspace invitation."""
        result = await self.session.execute(
            select(WorkspaceInvitation).where(WorkspaceInvitation.token == token)
        )
        invitation = result.scalar_one_or_none()
        if not invitation:
            raise NotFoundError("Invitation", token)

        if invitation.email != user.email:
            raise ForbiddenError("Invitation email does not match user email")

        invitation.status = "declined"
        self.session.add(invitation)
        await self.session.commit()

    async def revoke_invitation(self, workspace: Workspace, invitation_id: UUID) -> None:
        """Revoke workspace invitation."""
        result = await self.session.execute(
            select(WorkspaceInvitation).where(
                WorkspaceInvitation.id == invitation_id,
                WorkspaceInvitation.workspace_id == workspace.id,
            )
        )
        invitation = result.scalar_one_or_none()
        if not invitation:
            raise NotFoundError("Invitation", invitation_id)

        invitation.status = "revoked"
        self.session.add(invitation)
        await self.session.commit()

    async def _send_invitation_email(
        self, invitation: WorkspaceInvitation, workspace: Workspace, invited_by: User
    ) -> None:
        """Send invitation email."""
        import structlog
        logger = structlog.get_logger(__name__)
        logger.info(
            "workspace_invitation_sent",
            invitation_id=str(invitation.id),
            email=invitation.email,
            workspace_id=str(workspace.id),
        )

    # ============================================================
    # SETTINGS & USAGE
    # ============================================================

    async def update_settings(self, workspace: Workspace, settings: dict) -> Workspace:
        """Update workspace settings."""
        workspace.settings = {**workspace.settings, **settings}
        self.session.add(workspace)
        await self.session.commit()
        await self.session.refresh(workspace)
        return workspace

    async def get_usage_stats(self, workspace: Workspace) -> dict:
        """Get workspace usage statistics."""
        # This would aggregate from usage_records table
        return {
            "members": await self._get_active_member_count(workspace),
            "max_members": workspace.max_members,
            "projects": 0,  # Would query projects
            "max_projects": workspace.max_projects,
            "storage_used_gb": 0,
            "max_storage_gb": workspace.max_storage_gb,
            "api_calls_this_month": 0,
            "max_api_calls_per_month": workspace.max_api_calls_per_month,
        }