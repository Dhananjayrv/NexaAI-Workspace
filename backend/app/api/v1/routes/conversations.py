"""
Conversation management routes for NexaAI Workspace.

Handles conversation CRUD, sharing, branching, and pinning.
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
)
from app.core.exceptions import NotFoundError, ForbiddenError, ErrorCode
from app.models import (
    Conversation,
    ConversationCreate,
    ConversationUpdate,
    ConversationPublic,
    ConversationsPublic,
    ConversationShare,
    ConversationShareCreate,
    ConversationSharePublic,
)
from app.services.conversation_service import ConversationService

router = APIRouter(prefix="/conversations", tags=["conversations"])


# ============================================================
# CONVERSATION CRUD
# ============================================================

@router.post(
    "/",
    response_model=ConversationPublic,
    status_code=status.HTTP_201_CREATED,
    summary="Create conversation",
    description="Create a new conversation in workspace/project.",
)
async def create_conversation(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    conversation_in: ConversationCreate,
    project_id: UUID | None = None,
) -> ConversationPublic:
    """Create a new conversation."""
    conversation_service = ConversationService(session)
    conversation = await conversation_service.create_conversation(
        current_user, workspace, conversation_in, project_id
    )
    return conversation


@router.get(
    "/",
    response_model=ConversationsPublic,
    summary="List conversations",
    description="List conversations in workspace with pagination and filters.",
)
async def list_conversations(
    session: AsyncSessionDep,
    workspace: CurrentWorkspace,
    pagination: PaginationDep,
    sort: SortDep,
    project_id: UUID | None = Query(None, description="Filter by project"),
    status: str | None = Query(None, description="Filter by status"),
    mode: str | None = Query(None, description="Filter by mode"),
    is_pinned: bool | None = Query(None, description="Filter by pinned status"),
) -> ConversationsPublic:
    """List conversations."""
    conversation_service = ConversationService(session)
    conversations, count = await conversation_service.list_conversations(
        workspace, pagination, sort,
        project_id=project_id, status=status, mode=mode, is_pinned=is_pinned
    )
    return ConversationsPublic(data=conversations, count=count)


@router.get(
    "/{conversation_id}",
    response_model=ConversationPublic,
    summary="Get conversation",
    description="Get conversation details with message count and stats.",
)
async def get_conversation(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    conversation_id: UUID,
) -> ConversationPublic:
    """Get conversation details."""
    conversation_service = ConversationService(session)
    conversation = await conversation_service.get_conversation(
        workspace, conversation_id, current_user
    )
    if not conversation:
        raise NotFoundError("Conversation", conversation_id)
    return conversation


@router.patch(
    "/{conversation_id}",
    response_model=ConversationPublic,
    summary="Update conversation",
    description="Update conversation settings (title, system prompt, temperature, etc.).",
)
async def update_conversation(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    conversation_id: UUID,
    conversation_in: ConversationUpdate,
) -> ConversationPublic:
    """Update conversation."""
    conversation_service = ConversationService(session)
    conversation = await conversation_service.update_conversation(
        workspace, conversation_id, current_user, conversation_in
    )
    if not conversation:
        raise NotFoundError("Conversation", conversation_id)
    return conversation


@router.delete(
    "/{conversation_id}",
    summary="Delete conversation",
    description="Delete a conversation.",
)
async def delete_conversation(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    conversation_id: UUID,
) -> dict:
    """Delete conversation."""
    conversation_service = ConversationService(session)
    await conversation_service.delete_conversation(workspace, conversation_id, current_user)
    return {"message": "Conversation deleted successfully"}


@router.post(
    "/{conversation_id}/archive",
    response_model=ConversationPublic,
    summary="Archive conversation",
    description="Archive a conversation.",
)
async def archive_conversation(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    conversation_id: UUID,
) -> ConversationPublic:
    """Archive conversation."""
    conversation_service = ConversationService(session)
    conversation = await conversation_service.archive_conversation(
        workspace, conversation_id, current_user
    )
    if not conversation:
        raise NotFoundError("Conversation", conversation_id)
    return conversation


@router.post(
    "/{conversation_id}/restore",
    response_model=ConversationPublic,
    summary="Restore conversation",
    description="Restore an archived conversation.",
)
async def restore_conversation(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    conversation_id: UUID,
) -> ConversationPublic:
    """Restore conversation."""
    conversation_service = ConversationService(session)
    conversation = await conversation_service.restore_conversation(
        workspace, conversation_id, current_user
    )
    if not conversation:
        raise NotFoundError("Conversation", conversation_id)
    return conversation


@router.post(
    "/{conversation_id}/pin",
    response_model=ConversationPublic,
    summary="Pin conversation",
    description="Pin a conversation to the top.",
)
async def pin_conversation(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    conversation_id: UUID,
) -> ConversationPublic:
    """Pin conversation."""
    conversation_service = ConversationService(session)
    conversation = await conversation_service.pin_conversation(
        workspace, conversation_id, current_user
    )
    if not conversation:
        raise NotFoundError("Conversation", conversation_id)
    return conversation


@router.post(
    "/{conversation_id}/unpin",
    response_model=ConversationPublic,
    summary="Unpin conversation",
    description="Unpin a conversation.",
)
async def unpin_conversation(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    conversation_id: UUID,
) -> ConversationPublic:
    """Unpin conversation."""
    conversation_service = ConversationService(session)
    conversation = await conversation_service.unpin_conversation(
        workspace, conversation_id, current_user
    )
    if not conversation:
        raise NotFoundError("Conversation", conversation_id)
    return conversation


# ============================================================
# CONVERSATION BRANCHING
# ============================================================

@router.post(
    "/{conversation_id}/branch",
    response_model=ConversationPublic,
    status_code=status.HTTP_201_CREATED,
    summary="Branch conversation",
    description="Create a new conversation branched from a specific message.",
)
async def branch_conversation(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    conversation_id: UUID,
    branch_from_message_id: UUID,
    title: str | None = None,
) -> ConversationPublic:
    """Branch conversation from a message."""
    conversation_service = ConversationService(session)
    conversation = await conversation_service.branch_conversation(
        workspace, conversation_id, current_user, branch_from_message_id, title
    )
    if not conversation:
        raise NotFoundError("Conversation", conversation_id)
    return conversation


# ============================================================
# CONVERSATION SHARING
# ============================================================

@router.post(
    "/{conversation_id}/share",
    response_model=ConversationSharePublic,
    status_code=status.HTTP_201_CREATED,
    summary="Create share link",
    description="Create a shareable link for the conversation.",
)
async def create_conversation_share(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    conversation_id: UUID,
    permission: str = "view",
    expires_in_days: int | None = None,
) -> ConversationSharePublic:
    """Create conversation share link."""
    conversation_service = ConversationService(session)
    share = await conversation_service.create_share(
        workspace, conversation_id, current_user, permission, expires_in_days
    )
    if not share:
        raise NotFoundError("Conversation", conversation_id)
    return share


@router.get(
    "/{conversation_id}/shares",
    response_model=list[ConversationSharePublic],
    summary="List conversation shares",
    description="List all share links for a conversation.",
)
async def list_conversation_shares(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    conversation_id: UUID,
) -> list[ConversationSharePublic]:
    """List conversation shares."""
    conversation_service = ConversationService(session)
    shares = await conversation_service.list_shares(
        workspace, conversation_id, current_user
    )
    return shares


@router.delete(
    "/{conversation_id}/shares/{share_id}",
    summary="Revoke share link",
    description="Revoke a conversation share link.",
)
async def revoke_conversation_share(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    conversation_id: UUID,
    share_id: UUID,
) -> dict:
    """Revoke conversation share link."""
    conversation_service = ConversationService(session)
    await conversation_service.revoke_share(
        workspace, conversation_id, share_id, current_user
    )
    return {"message": "Share link revoked"}


@router.get(
    "/shared/{token}",
    response_model=ConversationPublic,
    summary="Access shared conversation",
    description="Access a conversation via share token (no auth required for view permission).",
)
async def access_shared_conversation(
    session: AsyncSessionDep,
    token: str,
) -> ConversationPublic:
    """Access shared conversation via token."""
    conversation_service = ConversationService(session)
    conversation = await conversation_service.access_shared(token)
    if not conversation:
        raise NotFoundError("ConversationShare", token)
    return conversation