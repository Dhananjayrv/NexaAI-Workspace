"""
Chat routes for NexaAI Workspace.

Core AI chat functionality with SSE streaming, integrating Repo A's ChatService.
Supports RAG, tool calling, and multi-provider AI.
"""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    AsyncSessionDep,
    CurrentUser,
    CurrentWorkspace,
    PaginationDep,
    get_current_project,
)
from app.core.exceptions import (
    NotFoundError,
    ForbiddenError,
    AIProviderError,
    AIProviderRateLimitedError,
    AIContentFilteredError,
    ErrorCode,
)
from app.models import (
    Conversation,
    ConversationPublic,
    Message,
    MessagePublic,
    MessageRole,
    MessageStatus,
)
from app.services.chat_service import ChatService
from app.services.provider_service import ProviderService

router = APIRouter(prefix="/chat", tags=["chat"])


# ============================================================
# REQUEST/RESPONSE MODELS
# ============================================================

class ChatRequest(BaseModel):
    """Chat completion request."""

    conversation_id: UUID | None = None
    project_id: UUID | None = None
    message: str = Field(..., min_length=1, max_length=100000, description="User message")
    model: str | None = Field(None, description="Model override")
    temperature: float | None = Field(None, ge=0.0, le=2.0)
    max_tokens: int | None = Field(None, ge=1, le=100000)
    top_p: float | None = Field(None, ge=0.0, le=1.0)
    stream: bool = Field(True, description="Stream response via SSE")
    use_rag: bool = Field(False, description="Enable RAG retrieval")
    rag_top_k: int | None = Field(None, ge=1, le=20)
    system_prompt: str | None = Field(None, max_length=10000)
    metadata: dict | None = None


class ChatResponse(BaseModel):
    """Chat completion response (non-streaming)."""

    conversation_id: UUID
    message_id: UUID
    content: str
    model: str
    provider: str
    tokens_used: int
    cost_usd: float
    citations: list[dict] | None = None
    tool_calls: list[dict] | None = None


class StreamChunk(BaseModel):
    """SSE stream chunk."""

    type: str  # content, citations, tool_call, tool_result, done, error
    content: str | None = None
    message_id: UUID | None = None
    citations: list[dict] | None = None
    tool_calls: list[dict] | None = None
    tool_results: list[dict] | None = None
    metadata: dict | None = None
    error: str | None = None


# ============================================================
# CHAT ENDPOINTS
# ============================================================

@router.post(
    "/completions",
    response_model=ChatResponse,
    summary="Chat completion (non-streaming)",
    description="Get a complete chat response without streaming.",
)
async def chat_completion(
    request: Request,
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    chat_request: ChatRequest,
) -> ChatResponse:
    """Non-streaming chat completion."""
    chat_service = ChatService(session, workspace.id, current_user.id)
    provider_service = ProviderService(session, workspace.id)

    # Get or create conversation
    conversation = await _get_or_create_conversation(
        session, chat_service, current_user, workspace, chat_request
    )

    # Get AI provider
    provider = await _get_provider(
        session, provider_service, conversation, chat_request.model
    )

    # Generate response
    try:
        result = await chat_service.generate_completion(
            conversation=conversation,
            provider=provider,
            user_message=chat_request.message,
            model=chat_request.model or conversation.ai_provider.default_model,
            temperature=chat_request.temperature,
            max_tokens=chat_request.max_tokens,
            top_p=chat_request.top_p,
            use_rag=chat_request.use_rag,
            rag_top_k=chat_request.rag_top_k,
            system_prompt=chat_request.system_prompt,
            stream=False,
            metadata=chat_request.metadata,
        )
    except AIProviderRateLimitedError as e:
        raise e
    except AIContentFilteredError as e:
        raise e
    except AIProviderError as e:
        raise e

    return ChatResponse(
        conversation_id=conversation.id,
        message_id=result["message_id"],
        content=result["content"],
        model=result["model"],
        provider=result["provider"],
        tokens_used=result["tokens_used"],
        cost_usd=result["cost_usd"],
        citations=result.get("citations"),
        tool_calls=result.get("tool_calls"),
    )


@router.post(
    "/completions/stream",
    summary="Chat completion (streaming SSE)",
    description="Stream chat response via Server-Sent Events.",
)
async def chat_completion_stream(
    request: Request,
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    chat_request: ChatRequest,
):
    """Streaming chat completion via SSE."""
    chat_service = ChatService(session, workspace.id, current_user.id)
    provider_service = ProviderService(session, workspace.id)

    # Get or create conversation
    conversation = await _get_or_create_conversation(
        session, chat_service, current_user, workspace, chat_request
    )

    # Get AI provider
    provider = await _get_provider(
        session, provider_service, conversation, chat_request.model
    )

    async def event_generator():
        """Generate SSE events."""
        try:
            async for chunk in chat_service.stream_completion(
                conversation=conversation,
                provider=provider,
                user_message=chat_request.message,
                model=chat_request.model or conversation.ai_provider.default_model,
                temperature=chat_request.temperature,
                max_tokens=chat_request.max_tokens,
                top_p=chat_request.top_p,
                use_rag=chat_request.use_rag,
                rag_top_k=chat_request.rag_top_k,
                system_prompt=chat_request.system_prompt,
                metadata=chat_request.metadata,
            ):
                # Check if client disconnected
                if await request.is_disconnected():
                    break

                # Format as SSE
                yield f"data: {chunk.model_dump_json()}\n\n"

        except AIProviderRateLimitedError as e:
            yield f"data: {StreamChunk(type='error', error=str(e)).model_dump_json()}\n\n"
        except AIContentFilteredError as e:
            yield f"data: {StreamChunk(type='error', error=str(e)).model_dump_json()}\n\n"
        except AIProviderError as e:
            yield f"data: {StreamChunk(type='error', error=str(e)).model_dump_json()}\n\n"
        except Exception as e:
            yield f"data: {StreamChunk(type='error', error=f'Internal error: {str(e)}').model_dump_json()}\n\n"

        # Send done event
        yield f"data: {StreamChunk(type='done').model_dump_json()}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=MessagePublic,
    status_code=status.HTTP_201_CREATED,
    summary="Send message to conversation",
    description="Send a message to an existing conversation (non-streaming).",
)
async def send_message(
    request: Request,
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    conversation_id: UUID,
    chat_request: ChatRequest,
) -> MessagePublic:
    """Send message to existing conversation."""
    chat_request.conversation_id = conversation_id
    return await chat_completion(request, session, current_user, workspace, chat_request)


@router.post(
    "/conversations/{conversation_id}/messages/stream",
    summary="Send message to conversation (streaming)",
    description="Stream a message response in an existing conversation.",
)
async def send_message_stream(
    request: Request,
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    conversation_id: UUID,
    chat_request: ChatRequest,
):
    """Stream message in existing conversation."""
    chat_request.conversation_id = conversation_id
    return await chat_completion_stream(request, session, current_user, workspace, chat_request)


# ============================================================
# MESSAGE HISTORY
# ============================================================

@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=list[MessagePublic],
    summary="Get conversation messages",
    description="Get paginated message history for a conversation.",
)
async def get_conversation_messages(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    conversation_id: UUID,
    pagination: PaginationDep,
    before_message_id: UUID | None = Query(None, description="Get messages before this ID"),
) -> list[MessagePublic]:
    """Get conversation message history."""
    chat_service = ChatService(session, workspace.id, current_user.id)
    messages = await chat_service.get_message_history(
        conversation_id, pagination, before_message_id
    )
    return messages


@router.get(
    "/conversations/{conversation_id}/messages/{message_id}",
    response_model=MessagePublic,
    summary="Get specific message",
    description="Get a specific message by ID.",
)
async def get_message(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    conversation_id: UUID,
    message_id: UUID,
) -> MessagePublic:
    """Get specific message."""
    chat_service = ChatService(session, workspace.id, current_user.id)
    message = await chat_service.get_message(message_id)
    if not message:
        raise NotFoundError("Message", message_id)
    return message


# ============================================================
# MESSAGE ACTIONS
# ============================================================

@router.post(
    "/messages/{message_id}/regenerate",
    response_model=MessagePublic,
    summary="Regenerate message",
    description="Regenerate an assistant message.",
)
async def regenerate_message(
    request: Request,
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    message_id: UUID,
    model: str | None = None,
    temperature: float | None = None,
) -> MessagePublic:
    """Regenerate assistant message."""
    chat_service = ChatService(session, workspace.id, current_user.id)
    message = await chat_service.regenerate_message(
        message_id, model=model, temperature=temperature
    )
    if not message:
        raise NotFoundError("Message", message_id)
    return message


@router.post(
    "/messages/{message_id}/regenerate/stream",
    summary="Regenerate message (streaming)",
    description="Stream regenerated assistant message.",
)
async def regenerate_message_stream(
    request: Request,
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    message_id: UUID,
    model: str | None = None,
    temperature: float | None = None,
):
    """Stream regenerated message."""
    chat_service = ChatService(session, workspace.id, current_user.id)

    async def event_generator():
        try:
            async for chunk in chat_service.stream_regenerate_message(
                message_id, model=model, temperature=temperature
            ):
                if await request.is_disconnected():
                    break
                yield f"data: {chunk.model_dump_json()}\n\n"
        except Exception as e:
            yield f"data: {StreamChunk(type='error', error=str(e)).model_dump_json()}\n\n"
        yield f"data: {StreamChunk(type='done').model_dump_json()}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )


@router.delete(
    "/messages/{message_id}",
    summary="Delete message",
    description="Delete a message from conversation.",
)
async def delete_message(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    message_id: UUID,
) -> dict:
    """Delete message."""
    chat_service = ChatService(session, workspace.id, current_user.id)
    await chat_service.delete_message(message_id)
    return {"message": "Message deleted"}


# ============================================================
# HELPER FUNCTIONS
# ============================================================

async def _get_or_create_conversation(
    session: AsyncSessionDep,
    chat_service: ChatService,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    chat_request: ChatRequest,
) -> Conversation:
    """Get existing conversation or create new one."""
    if chat_request.conversation_id:
        conversation = await chat_service.get_conversation(chat_request.conversation_id)
        if not conversation:
            raise NotFoundError("Conversation", chat_request.conversation_id)
        # Verify access
        if conversation.workspace_id != workspace.id:
            raise ForbiddenError("Conversation not in this workspace")
        return conversation

    # Create new conversation
    project = None
    if chat_request.project_id:
        project = await get_current_project(
            session, current_user, workspace, chat_request.project_id
        )

    conversation_in = ConversationCreate(
        workspace_id=workspace.id,
        project_id=chat_request.project_id,
        title=chat_request.message[:100] if chat_request.message else "New Conversation",
        mode="rag" if chat_request.use_rag else "chat",
        system_prompt=chat_request.system_prompt,
        temperature=chat_request.temperature or 0.7,
        max_tokens=chat_request.max_tokens,
        top_p=chat_request.top_p or 1.0,
    )

    conversation = await chat_service.create_conversation(current_user, conversation_in)
    return conversation


async def _get_provider(
    session: AsyncSessionDep,
    provider_service: ProviderService,
    conversation: Conversation,
    model: str | None = None,
):
    """Get AI provider for conversation."""
    if conversation.ai_provider_id:
        provider = await provider_service.get_provider(conversation.ai_provider_id)
        if provider:
            return provider

    # Get default provider for workspace
    provider = await provider_service.get_default_provider()
    if not provider:
        raise AIProviderError(
            message="No AI provider configured for workspace",
            error_code=ErrorCode.AI_PROVIDER_UNAVAILABLE,
        )
    return provider