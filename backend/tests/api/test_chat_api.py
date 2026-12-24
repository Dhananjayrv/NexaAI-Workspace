"""
API contract tests for chat endpoints.

Tests cover:
- Chat completion request/response schema
- Streaming response format
- Conversation management endpoints
- Message history endpoints
- Model listing
"""
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import uuid4
from unittest.mock import patch, MagicMock

from app.core.security import get_password_hash
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember
from app.models.project import Project
from app.models.ai_provider import AIProvider


class TestChatAPIContract:
    """API contract tests for chat endpoints."""

    @pytest.fixture
    async def chat_setup(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Set up test user, workspace, project, and provider."""
        user = User(
            email="chatuser@api.test",
            hashed_password=get_password_hash("password123"),
            full_name="Chat API User",
            is_active=True,
        )
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)
        
        workspace = Workspace(name="Chat API Workspace", owner_id=user.id)
        db_session.add(workspace)
        await db_session.commit()
        await db_session.refresh(workspace)
        
        member = WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner")
        db_session.add(member)
        
        project = Project(name="Chat API Project", workspace_id=workspace.id, created_by_id=user.id)
        db_session.add(project)
        await db_session.commit()
        await db_session.refresh(project)
        
        provider = AIProvider(
            name="Test OpenAI",
            provider_type="openai",
            api_key_encrypted="encrypted",
            base_url="https://api.openai.com/v1",
            is_active=True,
            is_default=True,
            config={"models": ["gpt-4", "gpt-3.5-turbo"]},
        )
        db_session.add(provider)
        await db_session.commit()
        
        login_response = await client.post(
            "/api/v1/auth/login",
            data={"username": user.email, "password": "password123"}
        )
        headers = {"Authorization": f"Bearer {login_response.json()['access_token']}"}
        
        return {
            "user_id": user.id,
            "workspace_id": workspace.id,
            "project_id": project.id,
            "headers": headers,
        }

    @pytest.mark.asyncio
    async def test_chat_completion_request_schema(
        self, client: AsyncClient, chat_setup: dict
    ):
        """Test POST /api/v1/chat/completions request schema validation."""
        # Valid request
        valid_request = {
            "project_id": chat_setup["project_id"],
            "messages": [
                {"role": "system", "content": "You are helpful"},
                {"role": "user", "content": "Hello"},
            ],
            "model": "gpt-4",
            "temperature": 0.7,
            "max_tokens": 1000,
            "stream": False,
        }
        
        with patch("app.services.provider_service.ProviderService.chat_completion") as mock:
            mock.return_value = {
                "id": "test", "object": "chat.completion", "created": 1699999999,
                "model": "gpt-4",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "Hi"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            }
            
            response = await client.post(
                "/api/v1/chat/completions",
                json=valid_request,
                headers=chat_setup["headers"]
            )
        
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_chat_completion_validation_errors(
        self, client: AsyncClient, chat_setup: dict
    ):
        """Test chat completion validation errors."""
        # Missing project_id and conversation_id
        response = await client.post(
            "/api/v1/chat/completions",
            json={"messages": [{"role": "user", "content": "Test"}], "model": "gpt-4"},
            headers=chat_setup["headers"]
        )
        assert response.status_code == 422
        
        # Empty messages
        response = await client.post(
            "/api/v1/chat/completions",
            json={"project_id": chat_setup["project_id"], "messages": [], "model": "gpt-4"},
            headers=chat_setup["headers"]
        )
        assert response.status_code == 422
        
        # Invalid role
        response = await client.post(
            "/api/v1/chat/completions",
            json={
                "project_id": chat_setup["project_id"],
                "messages": [{"role": "invalid", "content": "Test"}],
                "model": "gpt-4",
            },
            headers=chat_setup["headers"]
        )
        assert response.status_code == 422
        
        # Invalid temperature
        response = await client.post(
            "/api/v1/chat/completions",
            json={
                "project_id": chat_setup["project_id"],
                "messages": [{"role": "user", "content": "Test"}],
                "model": "gpt-4",
                "temperature": 3.0,  # Max is 2.0
            },
            headers=chat_setup["headers"]
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_chat_completion_response_schema(
        self, client: AsyncClient, chat_setup: dict
    ):
        """Test chat completion response schema."""
        with patch("app.services.provider_service.ProviderService.chat_completion") as mock:
            mock.return_value = {
                "id": "chatcmpl-test123",
                "object": "chat.completion",
                "created": 1699999999,
                "model": "gpt-4",
                "choices": [{
                    "index": 0,
                    "message": {"role": "assistant", "content": "Hello there!"},
                    "finish_reason": "stop",
                }],
                "usage": {"prompt_tokens": 15, "completion_tokens": 10, "total_tokens": 25},
            }
            
            response = await client.post(
                "/api/v1/chat/completions",
                json={
                    "project_id": chat_setup["project_id"],
                    "messages": [{"role": "user", "content": "Hello"}],
                    "model": "gpt-4",
                },
                headers=chat_setup["headers"]
            )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify response structure
        assert "id" in data
        assert "object" in data
        assert "created" in data
        assert "model" in data
        assert "choices" in data
        assert "usage" in data
        assert "conversation_id" in data
        
        # Verify choice structure
        choice = data["choices"][0]
        assert "index" in choice
        assert "message" in choice
        assert "finish_reason" in choice
        assert choice["message"]["role"] == "assistant"
        
        # Verify usage structure
        usage = data["usage"]
        assert "prompt_tokens" in usage
        assert "completion_tokens" in usage
        assert "total_tokens" in usage

    @pytest.mark.asyncio
    async def test_streaming_chat_response_format(
        self, client: AsyncClient, chat_setup: dict
    ):
        """Test streaming chat response format (SSE)."""
        async def mock_stream():
            chunks = [
                {"choices": [{"delta": {"content": "Hello"}, "finish_reason": None}]},
                {"choices": [{"delta": {"content": " world"}, "finish_reason": None}]},
                {"choices": [{"delta": {}, "finish_reason": "stop"}]},
            ]
            for chunk in chunks:
                yield chunk
        
        with patch("app.services.provider_service.ProviderService.stream_chat_completion") as mock:
            mock.return_value = mock_stream()
            
            response = await client.post(
                "/api/v1/chat/completions",
                json={
                    "project_id": chat_setup["project_id"],
                    "messages": [{"role": "user", "content": "Hi"}],
                    "model": "gpt-4",
                    "stream": True,
                },
                headers=chat_setup["headers"]
            )
        
        assert response.status_code == 200
        assert response.headers["content-type"] == "text/event-stream; charset=utf-8"
        
        # Parse SSE chunks
        content = response.text
        assert "data: " in content
        assert "Hello" in content
        assert "world" in content

    @pytest.mark.asyncio
    async def test_conversation_endpoints_schema(
        self, client: AsyncClient, chat_setup: dict
    ):
        """Test conversation CRUD endpoint schemas."""
        # Create conversation
        response = await client.post(
            f"/api/v1/projects/{chat_setup['project_id']}/conversations",
            json={"title": "API Test Conversation", "model": "gpt-4"},
            headers=chat_setup["headers"]
        )
        assert response.status_code == 201
        conv_data = response.json()
        conversation_id = conv_data["id"]
        
        # Verify create response
        assert conv_data["title"] == "API Test Conversation"
        assert conv_data["model"] == "gpt-4"
        assert conv_data["project_id"] == chat_setup["project_id"]
        
        # Get conversation
        response = await client.get(
            f"/api/v1/conversations/{conversation_id}",
            headers=chat_setup["headers"]
        )
        assert response.status_code == 200
        
        # List conversations
        response = await client.get(
            f"/api/v1/projects/{chat_setup['project_id']}/conversations",
            headers=chat_setup["headers"]
        )
        assert response.status_code == 200
        conversations = response.json()
        assert isinstance(conversations, list)
        assert len(conversations) >= 1
        
        # Update conversation
        response = await client.patch(
            f"/api/v1/conversations/{conversation_id}",
            json={"title": "Updated Title"},
            headers=chat_setup["headers"]
        )
        assert response.status_code == 200
        assert response.json()["title"] == "Updated Title"
        
        # Delete conversation
        response = await client.delete(
            f"/api/v1/conversations/{conversation_id}",
            headers=chat_setup["headers"]
        )
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_message_history_schema(
        self, client: AsyncClient, chat_setup: dict
    ):
        """Test message history endpoint schema."""
        with patch("app.services.provider_service.ProviderService.chat_completion") as mock:
            mock.return_value = {
                "id": "test", "object": "chat.completion", "created": 1699999999,
                "model": "gpt-4",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "Response"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            }
            
            # Create conversation with messages
            for i in range(2):
                await client.post(
                    "/api/v1/chat/completions",
                    json={
                        "project_id": chat_setup["project_id"],
                        "messages": [{"role": "user", "content": f"Message {i}"}],
                        "model": "gpt-4",
                    },
                    headers=chat_setup["headers"]
                )
        
        # Get conversations to find the one we created
        list_response = await client.get(
            f"/api/v1/projects/{chat_setup['project_id']}/conversations",
            headers=chat_setup["headers"]
        )
        conversation_id = list_response.json()[0]["id"]
        
        # Get message history
        response = await client.get(
            f"/api/v1/conversations/{conversation_id}/messages",
            headers=chat_setup["headers"]
        )
        
        assert response.status_code == 200
        messages = response.json()
        assert isinstance(messages, list)
        assert len(messages) == 4  # 2 user + 2 assistant
        
        for msg in messages:
            assert "id" in msg
            assert "conversation_id" in msg
            assert "role" in msg
            assert "content" in msg
            assert msg["role"] in ["user", "assistant"]

    @pytest.mark.asyncio
    async def test_model_listing_schema(
        self, client: AsyncClient, chat_setup: dict
    ):
        """Test model listing endpoint schema."""
        with patch("app.services.provider_service.ProviderService.list_models") as mock:
            mock.return_value = [
                {"id": "gpt-4", "object": "model", "owned_by": "openai"},
                {"id": "gpt-3.5-turbo", "object": "model", "owned_by": "openai"},
            ]
            
            response = await client.get(
                "/api/v1/chat/models",
                headers=chat_setup["headers"]
            )
        
        assert response.status_code == 200
        models = response.json()
        assert isinstance(models, list)
        assert len(models) == 2
        
        for model in models:
            assert "id" in model
            assert "object" in model
            assert "owned_by" in model

    @pytest.mark.asyncio
    async def test_chat_error_responses(
        self, client: AsyncClient, chat_setup: dict
    ):
        """Test chat error response formats."""
        # Unsupported model
        response = await client.post(
            "/api/v1/chat/completions",
            json={
                "project_id": chat_setup["project_id"],
                "messages": [{"role": "user", "content": "Test"}],
                "model": "unsupported-model",
            },
            headers=chat_setup["headers"]
        )
        assert response.status_code == 400
        error = response.json()
        assert "detail" in error
        
        # Non-existent conversation
        response = await client.post(
            "/api/v1/chat/completions",
            json={
                "conversation_id": str(uuid4()),
                "messages": [{"role": "user", "content": "Test"}],
                "model": "gpt-4",
            },
            headers=chat_setup["headers"]
        )
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_openapi_schema_chat_endpoints(
        self, client: AsyncClient
    ):
        """Test OpenAPI schema includes chat endpoints."""
        response = await client.get("/openapi.json")
        schema = response.json()
        paths = schema.get("paths", {})
        
        # Check chat endpoints
        assert "/api/v1/chat/completions" in paths
        assert "post" in paths["/api/v1/chat/completions"]
        
        assert "/api/v1/chat/models" in paths
        assert "get" in paths["/api/v1/chat/models"]
        
        # Check conversation endpoints
        conv_paths = [p for p in paths if "conversation" in p]
        assert len(conv_paths) > 0


class TestChatAPIPropertyBased:
    """Property-based tests for chat API."""

    from hypothesis import given, strategies as st, assume
    
    @given(
        message=st.text(min_size=1, max_size=1000),
        temperature=st.floats(min_value=0.0, max_value=2.0),
        max_tokens=st.integers(min_value=1, max_value=8192),
    )
    @pytest.mark.asyncio
    async def test_chat_completion_accepts_valid_params(
        self, message: str, temperature: float, max_tokens: int,
        client: AsyncClient, chat_setup: dict
    ):
        """Test chat completion accepts various valid parameters."""
        assume(len(message.strip()) > 0)
        
        with patch("app.services.provider_service.ProviderService.chat_completion") as mock:
            mock.return_value = {
                "id": "test", "object": "chat.completion", "created": 1699999999,
                "model": "gpt-4",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "OK"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            }
            
            response = await client.post(
                "/api/v1/chat/completions",
                json={
                    "project_id": chat_setup["project_id"],
                    "messages": [{"role": "user", "content": message}],
                    "model": "gpt-4",
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                },
                headers=chat_setup["headers"]
            )
        
        assert response.status_code == 200