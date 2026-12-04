"""
Conversation repository for NexaAI Workspace.
"""
from typing: Optional, Sequence
from uuid: UUID

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio: AsyncSession

from app.models import Conversation, ConversationCreate, ConversationUpdate, ConversationShare
from app.repositories.base import BaseRepository


class ConversationRepository(BaseRepository[Conversation, ConversationCreate, ConversationUpdate]):
    """Conversation repository with conversation-specific queries."""

    def __init__(self, session: AsyncSession):
        super().__init__(session, Conversation)

    async def list_workspace_conversations(
        self,
        workspace_id: UUID,
        skip: int = 0,
        limit: int = 100,
        project_id: UUID | None = None,
        status: str | None = None,
        mode: str | None = None,
        is_pinned: bool | None = None,
    ) -> Sequence[Conversation]:
        """List conversations in a workspace."""
        filters = {"workspace_id": workspace_id}
        if project_id:
            filters["project_id"] = project_id
        if status:
            filters["status"] = status
        if mode:
            filters["mode"] = mode
        if is_pinned is not None:
            filters["is_pinned"] = is_pinned

        return await self.list(skip, limit, filters=filters, order_by="last_message_at")

    async def get_share(self, conversation_id: UUID, token: str) -> Optional[ConversationShare]:
        """Get conversation share by token."""
        from app.models import ConversationShare
        result = await self.session.execute(
            select(ConversationShare).where(
                ConversationShare.conversation_id == conversation_id,
                ConversationShare.token == token,
            )
        )
        return result.scalar_one_or_none()

    async def get_share_by_token(self, token: str) -> Optional[ConversationShare]:
        """Get share by token."""
        from app.models import ConversationShare
        return await self.get_by_field("token", token)