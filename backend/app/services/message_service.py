"""
Message service for NexaAI Workspace.

Handles message reactions, citations, editing, and search.
"""
from typing: Optional
from uuid import UUID

from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio: AsyncSession

from app.core.exceptions import NotFoundError, ForbiddenError, ErrorCode
from app.models import (
    Message,
    MessageUpdate,
    MessageReaction,
    MessageReactionCreate,
    MessageRole,
    MessageStatus,
    User,
    Workspace,
)


class MessageService:
    """Message management service."""

    def __init__(self, session: AsyncSession, workspace_id: UUID):
        self.session = session
        self.workspace_id = workspace_id

    # ============================================================
    # REACTIONS
    # ============================================================

    async def add_reaction(
        self, message_id: UUID, user_id: UUID, reaction: str
    ) -> MessageReaction:
        """Add reaction to message."""
        # Check if message exists and is in workspace
        result = await self.session.execute(
            select(Message).where(
                Message.id == message_id,
                Message.conversation.has(workspace_id=self.workspace_id),
            )
        )
        message = result.scalar_one_or_none()
        if not message:
            raise NotFoundError("Message", message_id)

        # Check if reaction already exists
        result = await self.session.execute(
            select(MessageReaction).where(
                MessageReaction.message_id == message_id,
                MessageReaction.user_id == user_id,
                MessageReaction.reaction == reaction,
            )
        )
        existing = result.scalar_one_or_none()
        if existing:
            return existing

        reaction_obj = MessageReaction(
            message_id=message_id,
            user_id=user_id,
            reaction=reaction,
        )

        self.session.add(reaction_obj)
        await self.session.commit()
        await self.session.refresh(reaction_obj)

        return reaction_obj

    async def remove_reaction(
        self, message_id: UUID, user_id: UUID, reaction: str
    ) -> None:
        """Remove reaction from message."""
        result = await self.session.execute(
            select(MessageReaction).where(
                MessageReaction.message_id == message_id,
                MessageReaction.user_id == user_id,
                MessageReaction.reaction == reaction,
            )
        )
        reaction_obj = result.scalar_one_or_none()
        if reaction_obj:
            await self.session.delete(reaction_obj)
            await self.session.commit()

    async def list_reactions(self, message_id: UUID) -> list[MessageReaction]:
        """List all reactions on a message."""
        result = await self.session.execute(
            select(MessageReaction).where(MessageReaction.message_id == message_id)
        )
        return list(result.scalars().all())

    # ============================================================
    # CITATIONS
    # ============================================================

    async def get_citations(self, message_id: UUID) -> list[dict]:
        """Get citations for a message."""
        result = await self.session.execute(
            select(Message).where(Message.id == message_id)
        )
        message = result.scalar_one_or_none()
        if not message:
            raise NotFoundError("Message", message_id)

        return message.citations

    # ============================================================
    # MESSAGE EDITING
    # ============================================================

    async def edit_message(
        self, message_id: UUID, user_id: UUID, message_in: MessageUpdate
    ) -> Message | None:
        """Edit a user message (creates new version)."""
        result = await self.session.execute(
            select(Message).where(Message.id == message_id)
        )
        message = result.scalar_one_or_none()
        if not message:
            return None

        # Only allow editing user's own messages
        if message.user_id != user_id:
            raise ForbiddenError("Cannot edit another user's message")

        # Only allow editing user messages
        if message.role != MessageRole.USER:
            raise ForbiddenError("Can only edit user messages")

        update_data = message_in.model_dump(exclude_unset=True)

        # Create new version
        message.content = update_data.get("content", message.content)
        message.metadata = update_data.get("metadata", message.metadata)
        message.is_edited = True
        message.edit_version += 1
        message.status = MessageStatus.EDITED

        self.session.add(message)
        await self.session.commit()
        await self.session.refresh(message)

        return message

    async def get_versions(self, message_id: UUID) -> list[Message]:
        """Get message edit history."""
        # In a full implementation, this would query a message_versions table
        # For now, return the current message
        result = await self.session.execute(
            select(Message).where(Message.id == message_id)
        )
        message = result.scalar_one_or_none()
        if not message:
            return []
        return [message]

    # ============================================================
    # SEARCH
    # ============================================================

    async def search_messages(
        self,
        user_id: UUID,
        query: str,
        conversation_id: UUID | None = None,
        role: str | None = None,
        pagination=None,
    ) -> list[Message]:
        """Search messages across conversations."""
        from sqlalchemy import or_

        q = select(Message).join(Message.conversation).where(
            Message.conversation.has(workspace_id=self.workspace_id),
            Message.conversation.has(user_id=user_id),  # User's own conversations
            or_(
                Message.content.ilike(f"%{query}%"),
            ),
        )

        if conversation_id:
            q = q.where(Message.conversation_id == conversation_id)

        if role:
            q = q.where(Message.role == role)

        q = q.order_by(Message.created_at.desc())

        if pagination:
            q = q.offset(pagination.offset).limit(pagination.limit)

        result = await self.session.execute(q)
        return list(result.scalars().all())