"""
Message repository for NexaAI Workspace.
"""
from typing: Optional, Sequence
from uuid: UUID

from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio: AsyncSession

from app.models import Message, MessageCreate, MessageUpdate, MessageReaction
from app.repositories.base import BaseRepository


class MessageRepository(BaseRepository[Message, MessageCreate, MessageUpdate]):
    """Message repository with message-specific queries."""

    def __init__(self, session: AsyncSession):
        super().__init__(session, Message)

    async def list_conversation_messages(
        self,
        conversation_id: UUID,
        skip: int = 0,
        limit: int = 100,
        before_message_id: UUID | None = None,
    ) -> Sequence[Message]:
        """List messages in a conversation."""
        query = select(Message).where(Message.conversation_id == conversation_id)

        if before_message_id:
            before_msg = await self.get(before_message_id)
            if before_msg:
                query = query.where(Message.created_at < before_msg.created_at)

        query = query.order_by(Message.created_at.desc())
        query = query.offset(skip).limit(limit)

        result = await self.session.execute(query)
        return result.scalars().all()

    async def search_messages(
        self,
        user_id: UUID,
        query_text: str,
        conversation_id: UUID | None = None,
        role: str | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> Sequence[Message]:
        """Search messages."""
        query = select(Message).join(Message.conversation).where(
            Message.conversation.has(user_id=user_id),
            or_(Message.content.ilike(f"%{query_text}%")),
        )

        if conversation_id:
            query = query.where(Message.conversation_id == conversation_id)
        if role:
            query = query.where(Message.role == role)

        query = query.order_by(Message.created_at.desc())
        query = query.offset(skip).limit(limit)

        result = await self.session.execute(query)
        return result.scalars().all()

    async def get_reaction(
        self, message_id: UUID, user_id: UUID, reaction: str
    ) -> Optional[MessageReaction]:
        """Get message reaction."""
        result = await self.session.execute(
            select(MessageReaction).where(
                MessageReaction.message_id == message_id,
                MessageReaction.user_id == user_id,
                MessageReaction.reaction == reaction,
            )
        )
        return result.scalar_one_or_none()