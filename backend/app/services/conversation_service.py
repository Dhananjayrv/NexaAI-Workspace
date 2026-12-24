"""
Conversation service for NexaAI Workspace.

Handles conversation sharing, branching, and related operations.
"""
from datetime import UTC, datetime
from typing: Optional
from uuid import UUID

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio: AsyncSession

from app.core.exceptions import NotFoundError, ForbiddenError, ErrorCode
from app.models import (
    Conversation,
    ConversationShare,
    ConversationShareCreate,
    ConversationStatus,
    Workspace,
    User,
)
from app.core.security import create_invitation_token


class ConversationService:
    """Conversation sharing and branching service."""

    def __init__(self, session: AsyncSession):
        self.session = session

    # ============================================================
    # SHARE LINKS
    # ============================================================

    async def create_share(
        self,
        workspace: Workspace,
        conversation_id: UUID,
        user: User,
        permission: str,
        expires_in_days: int | None = None,
    ) -> ConversationShare | None:
        """Create conversation share link."""
        # Verify conversation exists and user has access
        conversation = await self.session.get(Conversation, conversation_id)
        if not conversation or conversation.workspace_id != workspace.id:
            return None

        import secrets
        token = secrets.token_urlsafe(32)

        expires_at = None
        if expires_in_days:
            expires_at = datetime.now(UTC) + timedelta(days=expires_in_days)

        share = ConversationShare(
            conversation_id=conversation_id,
            permission=permission,
            token=token,
            expires_at=expires_at,
            created_by_id=user.id,
        )

        self.session.add(share)
        await self.session.commit()
        await self.session.refresh(share)

        return share

    async def list_shares(
        self, workspace: Workspace, conversation_id: UUID, user: User
    ) -> list[ConversationShare]:
        """List conversation shares."""
        result = await self.session.execute(
            select(ConversationShare)
            .where(ConversationShare.conversation_id == conversation_id)
            .order_by(ConversationShare.created_at.desc())
        )
        return list(result.scalars().all())

    async def revoke_share(
        self, workspace: Workspace, conversation_id: UUID, share_id: UUID, user: User
    ) -> None:
        """Revoke conversation share link."""
        result = await self.session.execute(
            select(ConversationShare).where(
                ConversationShare.id == share_id,
                ConversationShare.conversation_id == conversation_id,
            )
        )
        share = result.scalar_one_or_none()
        if not share:
            raise NotFoundError("ConversationShare", share_id)

        await self.session.delete(share)
        await self.session.commit()

    async def access_shared(self, token: str) -> Conversation | None:
        """Access shared conversation via token."""
        result = await self.session.execute(
            select(ConversationShare).where(ConversationShare.token == token)
        )
        share = result.scalar_one_or_none()
        if not share:
            return None

        if share.expires_at and share.expires_at < datetime.now(UTC):
            return None

        # Update access count
        share.access_count += 1
        share.last_accessed_at = datetime.now(UTC)
        self.session.add(share)

        conversation = await self.session.get(Conversation, share.conversation_id)
        if not conversation:
            return None

        await self.session.commit()
        return conversation


# Import at bottom
from datetime import timedelta