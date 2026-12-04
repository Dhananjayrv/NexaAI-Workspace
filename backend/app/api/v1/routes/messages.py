"""
Message routes for NexaAI Workspace.

Handles message reactions, citations, editing, and history.
"""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    AsyncSessionDep,
    CurrentUser,
    CurrentWorkspace,
    PaginationDep,
)
from app.core.exceptions import NotFoundError, ForbiddenError, ErrorCode
from app.models import (
    Message,
    MessagePublic,
    MessageUpdate,
    MessageReaction,
    MessageReactionCreate,
    MessageReactionPublic,
)
from app.services.message_service import MessageService

router = APIRouter(prefix="/messages", tags=["messages"])


# ============================================================
# MESSAGE REACTIONS
# ============================================================

@router.post(
    "/{message_id}/reactions",
    response_model=MessageReactionPublic,
    status_code=status.HTTP_201_CREATED,
    summary="Add reaction to message",
    description="Add a reaction (like, dislike, helpful, etc.) to a message.",
)
async def add_reaction(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    message_id: UUID,
    reaction: str,
) -> MessageReactionPublic:
    """Add reaction to message."""
    message_service = MessageService(session, workspace.id)
    reaction_obj = await message_service.add_reaction(message_id, current_user.id, reaction)
    return reaction_obj


@router.delete(
    "/{message_id}/reactions/{reaction}",
    summary="Remove reaction from message",
    description="Remove a reaction from a message.",
)
async def remove_reaction(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    message_id: UUID,
    reaction: str,
) -> dict:
    """Remove reaction from message."""
    message_service = MessageService(session, workspace.id)
    await message_service.remove_reaction(message_id, current_user.id, reaction)
    return {"message": "Reaction removed"}


@router.get(
    "/{message_id}/reactions",
    response_model=list[MessageReactionPublic],
    summary="List message reactions",
    description="List all reactions on a message.",
)
async def list_reactions(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    message_id: UUID,
) -> list[MessageReactionPublic]:
    """List message reactions."""
    message_service = MessageService(session, workspace.id)
    reactions = await message_service.list_reactions(message_id)
    return reactions


# ============================================================
# MESSAGE CITATIONS
# ============================================================

@router.get(
    "/{message_id}/citations",
    summary="Get message citations",
    description="Get RAG citations for a message.",
)
async def get_citations(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    message_id: UUID,
) -> list[dict]:
    """Get message citations."""
    message_service = MessageService(session, workspace.id)
    citations = await message_service.get_citations(message_id)
    return citations


# ============================================================
# MESSAGE EDITING
# ============================================================

@router.patch(
    "/{message_id}",
    response_model=MessagePublic,
    summary="Edit message",
    description="Edit a user message (creates new version).",
)
async def edit_message(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    message_id: UUID,
    message_in: MessageUpdate,
) -> MessagePublic:
    """Edit message."""
    message_service = MessageService(session, workspace.id)
    message = await message_service.edit_message(message_id, current_user.id, message_in)
    if not message:
        raise NotFoundError("Message", message_id)
    return message


@router.get(
    "/{message_id}/versions",
    response_model=list[MessagePublic],
    summary="Get message versions",
    description="Get all edit versions of a message.",
)
async def get_message_versions(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    message_id: UUID,
) -> list[MessagePublic]:
    """Get message edit history."""
    message_service = MessageService(session, workspace.id)
    versions = await message_service.get_versions(message_id)
    return versions


# ============================================================
# MESSAGE SEARCH
# ============================================================

@router.get(
    "/search",
    response_model=list[MessagePublic],
    summary="Search messages",
    description="Search messages across conversations in workspace.",
)
async def search_messages(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    q: str = Query(..., min_length=1, description="Search query"),
    conversation_id: UUID | None = Query(None, description="Filter by conversation"),
    role: str | None = Query(None, description="Filter by role"),
    pagination: PaginationDep = Depends(),
) -> list[MessagePublic]:
    """Search messages."""
    message_service = MessageService(session, workspace.id)
    messages = await message_service.search_messages(
        current_user.id, q, conversation_id, role, pagination
    )
    return messages