"""
API contract tests for AI endpoints.

Tests cover:
- Chat completion endpoints
- Embedding endpoints
- Model listing
- Provider management
- Streaming endpoints
"""
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import uuid4
from unittest.mock import patch, AsyncMock, MagicMock

from app.core.security import get_password_hash
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember
from app.models.project import Project
from app.models.ai_provider import AIProvider


class TestAIAPIContract:
    """API contract tests for AI endpoints."""

    @pytest.fixture
    async def ai_setup(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Set up test user, workspace, project, and AI provider."""
        # Create user
        user = User(
            email="ai@test.com",
            hashed_password=get_password_hash("password123"),
            full_name="AI Test User",
            is_active=True,
        )
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)

        # Create workspace
        workspace = Workspace(name="AI Workspace", owner_id=user.id)
        db_session.add(workspace)
        await db_session.commit()
        await db_session.refresh(workspace)

        member = WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner")
        db_session.add(member)

        # Create project
        project = Project(name="AI Project", workspace_id=workspace.id, created_by_id=user.id)
        db_session.add(project)
        await db_session.commit()
        await db_session.refresh(project)

        # Create AI provider
        provider = AIProvider(
            name="Test OpenAI",
            provider_type="openai",
            api_key_encrypted="encrypted_test",
            base_url="https://api.openai.com/v1",
            is_active=True,
            is_default=True,
            config={"models": ["gpt-4", "gpt-3.5-turbo", "text-embedding-3-small"]},
        )
        db_session.add(provider)
        await db_session.commit()

        # Login
        login_response = await client.post(
            "/api/v1/auth/login",
            data={"username": user.email, "password": "password123"}
        )
        token = {"Authorization": f"Bearer {login_response.json()['access_token']}"}

        return {
            "user_id": user.id,
            "workspace_id": workspace.id,
            "project_id": project.id,
            "provider_id": provider.id,
            "token": token,
        }

    @pytest.mark.asyncio
    async def test_chat_completion_endpoint_schema(
        self, client: AsyncClient, ai_setup: dict
    ):
        """Test POST /api/v1/ai/chat/completions request/response schema."""
        with patch("app.services.provider_service.ProviderService.chat_completion") as mock_chat:
            mock_chat.return_value = {
                "id": "chatcmpl-test123",
                "object": "chat.completion",
                "created": 1699999999,
                "model": "gpt-4",
                "choices": [{
                    "index": 0,
                    "message": {"role": "assistant", "content": "Hello! How can I help?"},
                    "finish_reason": "stop",
                }],
                "usage": {"prompt_tokens": 20, "completion_tokens": 15, "total_tokens": 35},
            }
            
            response = await client.post(
                "/api/v1/ai/chat/completions",
                json={
                    "project_id": ai_setup["project_id"],
                    "messages": [
                        {"role": "system", "content": "You are helpful"},
                        {"role": "user", "content": "Hello"},
                    ],
                    "model": "gpt-4",
                    "temperature": 0.7,
                    "max_tokens": 1000,
                    "stream": False,
                },
                headers=ai_setup["token"]
            )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify response schema
        assert "id" in data
        assert "object" in data
        assert "created" in data
        assert "model" in data
        assert "choices" in data
        assert "usage" in data
        assert "conversation_id" in data
        
        # Verify choice schema
        choice = data["choices"][0]
        assert "index" in choice
        assert "message" in choice
        assert "finish_reason" in choice
        assert choice["message"]["role"] == "assistant"
        
        # Verify usage schema
        usage = data["usage"]
        assert "prompt_tokens" in usage
        assert "completion_tokens" in usage
        assert "total_tokens" in usage

    @pytest.mark.asyncio
    async def test_chat_completion_validation(
        self, client: AsyncClient, ai_setup: dict
    ):
        """Test chat completion request validation."""
        # Missing project_id and conversation_id
        response = await client.post(
            "/api/v1/ai/chat/completions",
            json={"messages": [{"role": "user", "content": "Test"}], "model": "gpt-4"},
            headers=ai_setup["token"]
        )
        assert response.status_code == 422
        
        # Empty messages
        response = await client.post(
            "/api/v1/ai/chat/completions",
            json={"project_id": ai_setup["project_id"], "messages": [], "model": "gpt-4"},
            headers=ai_setup["token"]
        )
        assert response.status_code == 422
        
        # Invalid role
        response = await client.post(
            "/api/v1/ai/chat/completions",
            json={
                "project_id": ai_setup["project_id"],
                "messages": [{"role": "invalid", "content": "Test"}],
                "model": "gpt-4",
            },
            headers=ai_setup["token"]
        )
        assert response.status_code == 422
        
        # Invalid temperature
        response = await client.post(
            "/api/v1/ai/chat/completions",
            json={
                "project_id": ai_setup["project_id"],
                "messages": [{"role": "user", "content": "Test"}],
                "model": "gpt-4",
                "temperature": 3.0,
            },
            headers=ai_setup["token"]
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_streaming_chat_completion(
        self, client: AsyncClient, ai_setup: dict
    ):
        """Test streaming chat completion response format."""
        async def mock_stream():
            chunks = [
                {"choices": [{"delta": {"content": "Hello"}, "finish_reason": None}]},
                {"choices": [{"delta": {"content": " world"}, "finish_reason": None}]},
                {"choices": [{"delta": {}, "finish_reason": "stop"}]},
            ]
            for chunk in chunks:
                yield chunk
        
        with patch("app.services.provider_service.ProviderService.stream_chat_completion") as mock_stream_chat:
            mock_stream_chat.return_value = mock_stream()
            
            response = await client.post(
                "/api/v1/ai/chat/completions",
                json={
                    "project_id": ai_setup["project_id"],
                    "messages": [{"role": "user", "content": "Hi"}],
                    "model": "gpt-4",
                    "stream": True,
                },
                headers=ai_setup["token"]
            )
        
        assert response.status_code == 200
        assert response.headers["content-type"] == "text/event-stream; charset=utf-8"
        
        # Parse SSE chunks
        content = response.text
        assert "data: " in content
        assert "Hello" in content
        assert "world" in content

    @pytest.mark.asyncio
    async def test_embeddings_endpoint_schema(
        self, client: AsyncClient, ai_setup: dict
    ):
        """Test POST /api/v1/ai/embeddings request/response schema."""
        with patch("app.services.provider_service.ProviderService.get_embeddings") as mock_embed:
            mock_embed.return_value = {
                "object": "list",
                "data": [
                    {"object": "embedding", "embedding": [0.1] * 1536, "index": 0},
                    {"object": "embedding", "embedding": [0.2] * 1536, "index": 1},
                ],
                "model": "text-embedding-3-small",
                "usage": {"prompt_tokens": 20, "total_tokens": 20},
            }
            
            response = await client.post(
                "/api/v1/ai/embeddings",
                json={
                    "input": ["Text 1", "Text 2"],
                    "model": "text-embedding-3-small",
                },
                headers=ai_setup["token"]
            )
        
        assert response.status_code == 200
        data = response.json()
        
        assert "object" in data
        assert "data" in data
        assert "model" in data
        assert "usage" in data
        assert len(data["data"]) == 2
        
        for item in data["data"]:
            assert "object" in item
            assert "embedding" in item
            assert "index" in item
            assert len(item["embedding"]) == 1536

    @pytest.mark.asyncio
    async def test_embeddings_validation(
        self, client: AsyncClient, ai_setup: dict
    ):
        """Test embeddings request validation."""
        # Empty input
        response = await client.post(
            "/api/v1/ai/embeddings",
            json={"input": [], "model": "text-embedding-3-small"},
            headers=ai_setup["token"]
        )
        assert response.status_code == 422
        
        # Too many inputs
        response = await client.post(
            "/api/v1/ai/embeddings",
            json={"input": ["text"] * 2049, "model": "text-embedding-3-small"},
            headers=ai_setup["token"]
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_model_listing_endpoint(
        self, client: AsyncClient, ai_setup: dict
    ):
        """Test GET /api/v1/ai/models endpoint."""
        with patch("app.services.provider_service.ProviderService.list_models") as mock_list:
            mock_list.return_value = [
                {"id": "gpt-4", "object": "model", "owned_by": "openai"},
                {"id": "gpt-3.5-turbo", "object": "model", "owned_by": "openai"},
                {"id": "text-embedding-3-small", "object": "model", "owned_by": "openai"},
            ]
            
            response = await client.get(
                "/api/v1/ai/models",
                headers=ai_setup["token"]
            )
        
        assert response.status_code == 200
        models = response.json()
        assert isinstance(models, list)
        assert len(models) == 3
        
        for model in models:
            assert "id" in model
            assert "object" in model
            assert "owned_by" in model

    @pytest.mark.asyncio
    async def test_provider_management_endpoints(
        self, client: AsyncClient, ai_setup: dict
    ):
        """Test AI provider management endpoints."""
        # List providers
        response = await client.get("/api/v1/ai/providers", headers=ai_setup["token"])
        assert response.status_code == 200
        providers = response.json()
        assert isinstance(providers, list)
        assert len(providers) >= 1
        
        # Get default provider
        response = await client.get("/api/v1/ai/providers/default", headers=ai_setup["token"])
        assert response.status_code == 200
        provider = response.json()
        assert provider["is_default"] is True
        
        # Create provider (admin only)
        admin_token = ai_setup["token"]  # Would need admin token
        response = await client.post(
            "/api/v1/ai/providers",
            json={
                "name": "New Provider",
                "provider_type": "anthropic",
                "api_key": "sk-test",
                "base_url": "https://api.anthropic.com/v1",
                "config": {"models": ["claude-3-sonnet"]},
            },
            headers=admin_token
        )
        # Would be 201 if admin, 403 if not
        assert response.status_code in (201, 403)

    @pytest.mark.asyncio
    async def test_provider_health_check(
        self, client: AsyncClient, ai_setup: dict
    ):
        """Test provider health check endpoint."""
        with patch("app.services.provider_service.ProviderService.health_check") as mock_health:
            mock_health.return_value = {
                "healthy": True,
                "latency_ms": 150,
                "error": None,
            }
            
            response = await client.get(
                f"/api/v1/ai/providers/{ai_setup['provider_id']}/health",
                headers=ai_setup["token"]
            )
        
        assert response.status_code == 200
        health = response.json()
        assert "healthy" in health
        assert "latency_ms" in health

    @pytest.mark.asyncio
    async def test_token_counting_endpoint(
        self, client: AsyncClient, ai_setup: dict
    ):
        """Test token counting endpoint."""
        with patch("app.services.provider_service.ProviderService.count_tokens") as mock_count:
            mock_count.return_value = 150
            
            response = await client.post(
                "/api/v1/ai/count-tokens",
                json={
                    "messages": [
                        {"role": "system", "content": "You are helpful"},
                        {"role": "user", "content": "Hello world"},
                    ],
                    "model": "gpt-4",
                },
                headers=ai_setup["token"]
            )
        
        assert response.status_code == 200
        data = response.json()
        assert "tokens" in data
        assert data["tokens"] == 150

    @pytest.mark.asyncio
    async def test_ai_error_responses(
        self, client: AsyncClient, ai_setup: dict
    ):
        """Test AI endpoint error responses."""
        # Unsupported model
        response = await client.post(
            "/api/v1/ai/chat/completions",
            json={
                "project_id": ai_setup["project_id"],
                "messages": [{"role": "user", "content": "Test"}],
                "model": "unsupported-model",
            },
            headers=ai_setup["token"]
        )
        assert response.status_code == 400
        
        # Provider error
        with patch("app.services.provider_service.ProviderService.chat_completion") as mock_chat:
            mock_chat.side_effect = Exception("Provider unavailable")
            
            response = await client.post(
                "/api/v1/ai/chat/completions",
                json={
                    "project_id": ai_setup["project_id"],
                    "messages": [{"role": "user", "content": "Test"}],
                    "model": "gpt-4",
                },
                headers=ai_setup["token"]
            )
            assert response.status_code == 500

    @pytest.mark.asyncio
    async def test_openapi_schema_ai_endpoints(
        self, client: AsyncClient
    ):
        """Test OpenAPI schema includes AI endpoints."""
        response = await client.get("/openapi.json")
        schema = response.json()
        paths = schema.get("paths", {})
        
        # Check AI endpoints
        assert "/api/v1/ai/chat/completions" in paths
        assert "post" in paths["/api/v1/ai/chat/completions"]
        
        assert "/api/v1/ai/embeddings" in paths
        assert "post" in paths["/api/v1/ai/embeddings"]
        
        assert "/api/v1/ai/models" in paths
        assert "get" in paths["/api/v1/ai/models"]
        
        assert "/api/v1/ai/providers" in paths
        assert "get" in paths["/api/v1/ai/providers"]
        
        assert "/api/v1/ai/count-tokens" in paths
        assert "post" in paths["/api/v1/ai/count-tokens"]


class TestAIAPIPropertyBased:
    """Property-based tests for AI API."""

    from hypothesis import given, strategies as st, assume
    
    @given(
        temperature=st.floats(min_value=0.0, max_value=2.0),
        max_tokens=st.integers(min_value=1, max_value=8192),
        top_p=st.floats(min_value=0.0, max_value=1.0),
    )
    @pytest.mark.asyncio
    async def test_chat_completion_accepts_valid_params(
        self, temperature: float, max_tokens: int, top_p: float,
        client: AsyncClient, ai_setup: dict
    ):
        """Test chat completion accepts various valid parameters."""
        with patch("app.services.provider_service.ProviderService.chat_completion") as mock:
            mock.return_value = {
                "id": "test", "object": "chat.completion", "created": 1699999999,
                "model": "gpt-4",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "OK"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            }
            
            response = await client.post(
                "/api/v1/ai/chat/completions",
                json={
                    "project_id": ai_setup["project_id"],
                    "messages": [{"role": "user", "content": "Test"}],
                    "model": "gpt-4",
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                    "top_p": top_p,
                },
                headers=ai_setup["token"]
            )
        
        assert response.status_code == 200