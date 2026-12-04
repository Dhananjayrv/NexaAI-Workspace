"""
Integration tests for chat flows.

Tests cover:
- Chat completion (non-streaming)
- Streaming chat completion
- Conversation management
- Model switching
- Message history
- Token usage tracking
"""
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import uuid4
from unittest.mock import AsyncMock, patch, MagicMock

from app.core.security import get_password_hash
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember
from app.models.project import Project
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.ai_provider import AIProvider


class TestChatFlowIntegration:
    """Integration tests for chat flows with real database and mocked AI providers."""

    @pytest.fixture
    async def test_setup(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str]
    ):
        """Set up test workspace, project, and conversation."""
        # Create workspace
        ws_response = await client.post(
            "/api/v1/workspaces",
            json={"name": "Chat Test Workspace"},
            headers=normal_user_token_headers
        )
        workspace_id = ws_response.json()["id"]
        
        # Create project
        proj_response = await client.post(
            f"/api/v1/workspaces/{workspace_id}/projects",
            json={"name": "Chat Test Project", "description": "For chat testing"},
            headers=normal_user_token_headers
        )
        project_id = proj_response.json()["id"]
        
        # Create AI provider
        provider = AIProvider(
            name="Test OpenAI",
            provider_type="openai",
            api_key_encrypted="encrypted_test",
            base_url="https://api.openai.com/v1",
            is_active=True,
            is_default=True,
            config={"models": ["gpt-4", "gpt-3.5-turbo"]},
        )
        db_session.add(provider)
        await db_session.commit()
        
        return {
            "workspace_id": workspace_id,
            "project_id": project_id,
            "provider_id": provider.id,
        }

    @pytest.mark.asyncio
    async def test_chat_completion_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str], test_setup: dict
    ):
        """Test non-streaming chat completion flow."""
        project_id = test_setup["project_id"]
        
        with patch("app.services.provider_service.ProviderService.chat_completion") as mock_chat:
            mock_chat.return_value = {
                "id": "chatcmpl-test123",
                "object": "chat.completion",
                "created": 1699999999,
                "model": "gpt-4",
                "choices": [{
                    "index": 0,
                    "message": {"role": "assistant", "content": "Hello! How can I help you today?"},
                    "finish_reason": "stop",
                }],
                "usage": {"prompt_tokens": 20, "completion_tokens": 15, "total_tokens": 35},
            }
            
            chat_request = {
                "project_id": project_id,
                "messages": [
                    {"role": "user", "content": "Hello, how are you?"}
                ],
                "model": "gpt-4",
                "temperature": 0.7,
                "stream": False,
            }
            
            response = await client.post(
                "/api/v1/chat/completions",
                json=chat_request,
                headers=normal_user_token_headers
            )
        
        assert response.status_code == 200
        data = response.json()
        assert "choices" in data
        assert data["choices"][0]["message"]["content"] == "Hello! How can I help you today?"
        assert data["usage"]["total_tokens"] == 35
        assert "conversation_id" in data

    @pytest.mark.asyncio
    async def test_streaming_chat_completion_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str], test_setup: dict
    ):
        """Test streaming chat completion flow."""
        project_id = test_setup["project_id"]
        
        async def mock_stream():
            chunks = [
                {"choices": [{"delta": {"content": "Hello"}, "finish_reason": None}]},
                {"choices": [{"delta": {"content": " there"}, "finish_reason": None}]},
                {"choices": [{"delta": {}, "finish_reason": "stop"}]},
            ]
            for chunk in chunks:
                yield chunk
        
        with patch("app.services.provider_service.ProviderService.stream_chat_completion") as mock_stream_chat:
            mock_stream_chat.return_value = mock_stream()
            
            chat_request = {
                "project_id": project_id,
                "messages": [
                    {"role": "user", "content": "Hi"}
                ],
                "model": "gpt-4",
                "stream": True,
            }
            
            response = await client.post(
                "/api/v1/chat/completions",
                json=chat_request,
                headers=normal_user_token_headers
            )
        
        assert response.status_code == 200
        # For streaming, we get SSE response
        content = response.text
        assert "Hello" in content
        assert "there" in content

    @pytest.mark.asyncio
    async def test_chat_with_existing_conversation(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str], test_setup: dict
    ):
        """Test chat continuation in existing conversation."""
        project_id = test_setup["project_id"]
        
        # First message to create conversation
        with patch("app.services.provider_service.ProviderService.chat_completion") as mock_chat:
            mock_chat.return_value = {
                "id": "chatcmpl-1", "object": "chat.completion", "created": 1699999999,
                "model": "gpt-4",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "First response"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            }
            
            response1 = await client.post(
                "/api/v1/chat/completions",
                json={
                    "project_id": project_id,
                    "messages": [{"role": "user", "content": "First message"}],
                    "model": "gpt-4",
                },
                headers=normal_user_token_headers
            )
        
        conversation_id = response1.json()["conversation_id"]
        
        # Second message in same conversation
        with patch("app.services.provider_service.ProviderService.chat_completion") as mock_chat:
            mock_chat.return_value = {
                "id": "chatcmpl-2", "object": "chat.completion", "created": 1699999999,
                "model": "gpt-4",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "Second response"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 20, "completion_tokens": 10, "total_tokens": 30},
            }
            
            response2 = await client.post(
                "/api/v1/chat/completions",
                json={
                    "conversation_id": conversation_id,
                    "messages": [
                        {"role": "user", "content": "First message"},
                        {"role": "assistant", "content": "First response"},
                        {"role": "user", "content": "Second message"},
                    ],
                    "model": "gpt-4",
                },
                headers=normal_user_token_headers
            )
        
        assert response2.status_code == 200
        data = response2.json()
        assert data["conversation_id"] == conversation_id
        assert data["choices"][0]["message"]["content"] == "Second response"

    @pytest.mark.asyncio
    async def test_model_switching_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str], test_setup: dict
    ):
        """Test switching models in chat."""
        project_id = test_setup["project_id"]
        
        # Test with gpt-4
        with patch("app.services.provider_service.ProviderService.chat_completion") as mock_chat:
            mock_chat.return_value = {
                "id": "chatcmpl-gpt4", "object": "chat.completion", "created": 1699999999,
                "model": "gpt-4",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "GPT-4 response"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            }
            
            response = await client.post(
                "/api/v1/chat/completions",
                json={
                    "project_id": project_id,
                    "messages": [{"role": "user", "content": "Test"}],
                    "model": "gpt-4",
                },
                headers=normal_user_token_headers
            )
        
        assert response.status_code == 200
        assert response.json()["model"] == "gpt-4"
        
        # Test with gpt-3.5-turbo
        with patch("app.services.provider_service.ProviderService.chat_completion") as mock_chat:
            mock_chat.return_value = {
                "id": "chatcmpl-gpt35", "object": "chat.completion", "created": 1699999999,
                "model": "gpt-3.5-turbo",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "GPT-3.5 response"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            }
            
            response = await client.post(
                "/api/v1/chat/completions",
                json={
                    "project_id": project_id,
                    "messages": [{"role": "user", "content": "Test"}],
                    "model": "gpt-3.5-turbo",
                },
                headers=normal_user_token_headers
            )
        
        assert response.status_code == 200
        assert response.json()["model"] == "gpt-3.5-turbo"

    @pytest.mark.asyncio
    async def test_chat_unsupported_model(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str], test_setup: dict
    ):
        """Test chat fails with unsupported model."""
        project_id = test_setup["project_id"]
        
        chat_request = {
            "project_id": project_id,
            "messages": [{"role": "user", "content": "Test"}],
            "model": "unsupported-model-xyz",
        }
        
        response = await client.post(
            "/api/v1/chat/completions",
            json=chat_request,
            headers=normal_user_token_headers
        )
        
        assert response.status_code == 400
        assert "not supported" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_conversation_crud_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str], test_setup: dict
    ):
        """Test conversation CRUD operations."""
        project_id = test_setup["project_id"]
        
        # Create conversation
        create_response = await client.post(
            f"/api/v1/projects/{project_id}/conversations",
            json={"title": "Test Conversation", "model": "gpt-4"},
            headers=normal_user_token_headers
        )
        assert create_response.status_code == 201
        conversation_id = create_response.json()["id"]
        
        # Get conversation
        get_response = await client.get(
            f"/api/v1/conversations/{conversation_id}",
            headers=normal_user_token_headers
        )
        assert get_response.status_code == 200
        assert get_response.json()["title"] == "Test Conversation"
        
        # List conversations
        list_response = await client.get(
            f"/api/v1/projects/{project_id}/conversations",
            headers=normal_user_token_headers
        )
        assert list_response.status_code == 200
        conversations = list_response.json()
        assert len(conversations) >= 1
        
        # Update conversation
        update_response = await client.patch(
            f"/api/v1/conversations/{conversation_id}",
            json={"title": "Updated Title", "model": "gpt-3.5-turbo"},
            headers=normal_user_token_headers
        )
        assert update_response.status_code == 200
        assert update_response.json()["title"] == "Updated Title"
        
        # Delete conversation
        delete_response = await client.delete(
            f"/api/v1/conversations/{conversation_id}",
            headers=normal_user_token_headers
        )
        assert delete_response.status_code == 200
        
        # Verify deleted
        get_deleted = await client.get(
            f"/api/v1/conversations/{conversation_id}",
            headers=normal_user_token_headers
        )
        assert get_deleted.status_code == 404

    @pytest.mark.asyncio
    async def test_message_history_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str], test_setup: dict
    ):
        """Test message history retrieval."""
        project_id = test_setup["project_id"]
        
        # Create conversation with some messages
        with patch("app.services.provider_service.ProviderService.chat_completion") as mock_chat:
            mock_chat.return_value = {
                "id": "chatcmpl-hist", "object": "chat.completion", "created": 1699999999,
                "model": "gpt-4",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "Response"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            }
            
            # Send a few messages
            for i in range(3):
                await client.post(
                    "/api/v1/chat/completions",
                    json={
                        "project_id": project_id,
                        "messages": [{"role": "user", "content": f"Message {i}"}],
                        "model": "gpt-4",
                    },
                    headers=normal_user_token_headers
                )
        
        # Get the last conversation
        list_response = await client.get(
            f"/api/v1/projects/{project_id}/conversations",
            headers=normal_user_token_headers
        )
        conversations = list_response.json()
        conversation_id = conversations[0]["id"]
        
        # Get message history
        history_response = await client.get(
            f"/api/v1/conversations/{conversation_id}/messages",
            headers=normal_user_token_headers
        )
        
        assert history_response.status_code == 200
        messages = history_response.json()
        assert len(messages) == 6  # 3 user + 3 assistant
        roles = [m["role"] for m in messages]
        assert roles == ["user", "assistant"] * 3

    @pytest.mark.asyncio
    async def test_token_usage_tracking(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str], test_setup: dict
    ):
        """Test token usage is tracked correctly."""
        project_id = test_setup["project_id"]
        
        with patch("app.services.provider_service.ProviderService.chat_completion") as mock_chat:
            mock_chat.return_value = {
                "id": "chatcmpl-usage", "object": "chat.completion", "created": 1699999999,
                "model": "gpt-4",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "Tracked response"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
            }
            
            await client.post(
                "/api/v1/chat/completions",
                json={
                    "project_id": project_id,
                    "messages": [{"role": "user", "content": "Track usage"}],
                    "model": "gpt-4",
                },
                headers=normal_user_token_headers
            )
        
        # Get usage stats
        workspace_id = test_setup["workspace_id"]
        usage_response = await client.get(
            f"/api/v1/workspaces/{workspace_id}/usage",
            headers=normal_user_token_headers
        )
        
        assert usage_response.status_code == 200
        usage = usage_response.json()
        assert usage["total_tokens"] >= 150
        assert usage["total_requests"] >= 1

    @pytest.mark.asyncio
    async def test_chat_with_system_prompt(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str], test_setup: dict
    ):
        """Test chat with custom system prompt."""
        project_id = test_setup["project_id"]
        
        with patch("app.services.provider_service.ProviderService.chat_completion") as mock_chat:
            mock_chat.return_value = {
                "id": "chatcmpl-sys", "object": "chat.completion", "created": 1699999999,
                "model": "gpt-4",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "Pirate response arr!"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 20, "completion_tokens": 10, "total_tokens": 30},
            }
            
            response = await client.post(
                "/api/v1/chat/completions",
                json={
                    "project_id": project_id,
                    "messages": [
                        {"role": "system", "content": "You are a pirate. Speak like a pirate."},
                        {"role": "user", "content": "Hello"},
                    ],
                    "model": "gpt-4",
                },
                headers=normal_user_token_headers
            )
        
        assert response.status_code == 200
        # Verify system prompt was passed to provider
        mock_chat.assert_called_once()
        call_args = mock_chat.call_args[0][0]  # First positional arg (request)
        messages = call_args.messages
        assert any(m.role == "system" and "pirate" in m.content.lower() for m in messages)

    @pytest.mark.asyncio
    async def test_chat_temperature_parameter(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str], test_setup: dict
    ):
        """Test chat respects temperature parameter."""
        project_id = test_setup["project_id"]
        
        with patch("app.services.provider_service.ProviderService.chat_completion") as mock_chat:
            mock_chat.return_value = {
                "id": "chatcmpl-temp", "object": "chat.completion", "created": 1699999999,
                "model": "gpt-4",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "Response"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            }
            
            # Test low temperature (deterministic)
            await client.post(
                "/api/v1/chat/completions",
                json={
                    "project_id": project_id,
                    "messages": [{"role": "user", "content": "Test"}],
                    "model": "gpt-4",
                    "temperature": 0.0,
                },
                headers=normal_user_token_headers
            )
            
            call_args = mock_chat.call_args[0][0]
            assert call_args.temperature == 0.0
            
            # Test high temperature (creative)
            await client.post(
                "/api/v1/chat/completions",
                json={
                    "project_id": project_id,
                    "messages": [{"role": "user", "content": "Test"}],
                    "model": "gpt-4",
                    "temperature": 1.5,
                },
                headers=normal_user_token_headers
            )
            
            call_args = mock_chat.call_args[0][0]
            assert call_args.temperature == 1.5


class TestChatPropertyBased:
    """Property-based tests for chat flows."""

    from hypothesis import given, strategies as st, assume
    
    @given(
        message=st.text(min_size=1, max_size=1000),
        temperature=st.floats(min_value=0.0, max_value=2.0),
        max_tokens=st.integers(min_value=1, max_value=4000),
    )
    @pytest.mark.asyncio
    async def test_chat_valid_parameters(
        self, message: str, temperature: float, max_tokens: int,
        client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str], test_setup: dict
    ):
        """Test chat with various valid parameters."""
        assume(len(message.strip()) > 0)
        
        with patch("app.services.provider_service.ProviderService.chat_completion") as mock_chat:
            mock_chat.return_value = {
                "id": "test", "object": "chat.completion", "created": 1699999999,
                "model": "gpt-4",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "OK"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            }
            
            response = await client.post(
                "/api/v1/chat/completions",
                json={
                    "project_id": test_setup["project_id"],
                    "messages": [{"role": "user", "content": message}],
                    "model": "gpt-4",
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                },
                headers=normal_user_token_headers
            )
        
        assert response.status_code == 200