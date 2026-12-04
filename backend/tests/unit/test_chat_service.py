"""
Unit tests for ChatService.

Tests cover:
- Chat completion (non-streaming)
- Streaming chat completion
- Conversation management
- Message handling
- Model selection
- Token counting
- Tool calling
"""
import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from app.models.conversation import Conversation, ConversationCreate, ConversationUpdate
from app.models.message import Message, MessageCreate, MessageUpdate
from app.models.project import Project
from app.models.ai_provider import AIProvider
from app.schemas.chat import (
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatMessage,
    ChatChoice,
    UsageInfo,
)
from app.services.chat_service import ChatService
from app.services.provider_service import ProviderService
from app.services.conversation_service import ConversationService
from app.services.message_service import MessageService
from app.services.usage_service import UsageService


class TestChatServiceUnit:
    """Unit tests for ChatService with mocked dependencies."""

    @pytest.fixture
    def mock_provider_service(self) -> MagicMock:
        """Create a mock ProviderService."""
        service = MagicMock(spec=ProviderService)
        service.chat_completion = AsyncMock()
        service.stream_chat_completion = AsyncMock()
        service.get_model_info = AsyncMock()
        service.count_tokens = AsyncMock()
        return service

    @pytest.fixture
    def mock_conversation_service(self) -> MagicMock:
        """Create a mock ConversationService."""
        service = MagicMock(spec=ConversationService)
        service.create = AsyncMock()
        service.get = AsyncMock()
        service.update = AsyncMock()
        service.list_by_project = AsyncMock()
        return service

    @pytest.fixture
    def mock_message_service(self) -> MagicMock:
        """Create a mock MessageService."""
        service = MagicMock(spec=MessageService)
        service.create = AsyncMock()
        service.get = AsyncMock()
        service.list_by_conversation = AsyncMock()
        service.update = AsyncMock()
        return service

    @pytest.fixture
    def mock_usage_service(self) -> MagicMock:
        """Create a mock UsageService."""
        service = MagicMock(spec=UsageService)
        service.record_usage = AsyncMock()
        return service

    @pytest.fixture
    def chat_service(
        self,
        mock_provider_service: MagicMock,
        mock_conversation_service: MagicMock,
        mock_message_service: MagicMock,
        mock_usage_service: MagicMock,
    ) -> ChatService:
        """Create ChatService with mocked dependencies."""
        return ChatService(
            provider_service=mock_provider_service,
            conversation_service=mock_conversation_service,
            message_service=mock_message_service,
            usage_service=mock_usage_service,
        )

    @pytest.fixture
    def sample_project(self) -> Project:
        """Create a sample project."""
        return Project(
            id=uuid4(),
            name="Test Project",
            workspace_id=uuid4(),
            created_by_id=uuid4(),
        )

    @pytest.fixture
    def sample_conversation(self, sample_project: Project) -> Conversation:
        """Create a sample conversation."""
        return Conversation(
            id=uuid4(),
            title="Test Conversation",
            project_id=sample_project.id,
            user_id=uuid4(),
            model="gpt-4",
            system_prompt="You are a helpful assistant.",
            temperature=0.7,
            max_tokens=2000,
        )

    @pytest.fixture
    def sample_messages(self, sample_conversation: Conversation) -> list[Message]:
        """Create sample messages."""
        return [
            Message(
                id=uuid4(),
                conversation_id=sample_conversation.id,
                role="user",
                content="Hello!",
                user_id=uuid4(),
            ),
            Message(
                id=uuid4(),
                conversation_id=sample_conversation.id,
                role="assistant",
                content="Hi there! How can I help you?",
                model="gpt-4",
                tokens_used=50,
            ),
        ]

    @pytest.fixture
    def sample_provider(self) -> AIProvider:
        """Create a sample AI provider."""
        return AIProvider(
            id=uuid4(),
            name="OpenAI",
            provider_type="openai",
            api_key_encrypted="encrypted",
            base_url="https://api.openai.com/v1",
            is_active=True,
            is_default=True,
            config={"models": ["gpt-4", "gpt-3.5-turbo"]},
        )

    # --- Chat Completion Tests ---

    @pytest.mark.asyncio
    async def test_chat_completion_success(
        self, chat_service: ChatService, mock_provider_service: MagicMock,
        mock_conversation_service: MagicMock, mock_message_service: MagicMock,
        mock_usage_service: MagicMock, sample_conversation: Conversation,
        sample_messages: list[Message], sample_provider: AIProvider
    ):
        """Test successful non-streaming chat completion."""
        # Setup mocks
        mock_conversation_service.get.return_value = sample_conversation
        mock_message_service.list_by_conversation.return_value = sample_messages
        mock_provider_service.get_model_info.return_value = {
            "max_tokens": 8192,
            "supports_streaming": True,
            "supports_tools": True,
        }
        mock_provider_service.count_tokens.return_value = 100
        
        # Mock provider response
        mock_provider_service.chat_completion.return_value = {
            "id": "chatcmpl-test123",
            "choices": [{
                "index": 0,
                "message": {"role": "assistant", "content": "Hello! How can I help?"},
                "finish_reason": "stop",
            }],
            "usage": {"prompt_tokens": 50, "completion_tokens": 20, "total_tokens": 70},
            "model": "gpt-4",
        }
        
        request = ChatCompletionRequest(
            conversation_id=sample_conversation.id,
            messages=[ChatMessage(role="user", content="Hello!")],
            model="gpt-4",
            stream=False,
        )
        
        response = await chat_service.chat_completion(request, sample_conversation.user_id)
        
        assert isinstance(response, ChatCompletionResponse)
        assert response.choices[0].message.content == "Hello! How can I help?"
        assert response.usage.total_tokens == 70
        mock_provider_service.chat_completion.assert_called_once()
        mock_message_service.create.assert_called()  # User message
        mock_message_service.create.assert_called()  # Assistant message
        mock_usage_service.record_usage.assert_called_once()

    @pytest.mark.asyncio
    async def test_chat_completion_with_new_conversation(
        self, chat_service: ChatService, mock_provider_service: MagicMock,
        mock_conversation_service: MagicMock, mock_message_service: MagicMock,
        sample_project: Project
    ):
        """Test chat completion creates new conversation if not provided."""
        user_id = uuid4()
        mock_provider_service.get_model_info.return_value = {"max_tokens": 8192}
        mock_provider_service.count_tokens.return_value = 50
        mock_provider_service.chat_completion.return_value = {
            "id": "chatcmpl-test123",
            "choices": [{
                "index": 0,
                "message": {"role": "assistant", "content": "Response"},
                "finish_reason": "stop",
            }],
            "usage": {"prompt_tokens": 30, "completion_tokens": 20, "total_tokens": 50},
            "model": "gpt-4",
        }
        
        new_conversation = Conversation(
            id=uuid4(),
            title="New Conversation",
            project_id=sample_project.id,
            user_id=user_id,
            model="gpt-4",
        )
        mock_conversation_service.create.return_value = new_conversation
        mock_message_service.list_by_conversation.return_value = []
        
        request = ChatCompletionRequest(
            project_id=sample_project.id,
            messages=[ChatMessage(role="user", content="Hello!")],
            model="gpt-4",
        )
        
        response = await chat_service.chat_completion(request, user_id)
        
        assert response is not None
        mock_conversation_service.create.assert_called_once()

    @pytest.mark.asyncio
    async def test_chat_completion_conversation_not_found(
        self, chat_service: ChatService, mock_conversation_service: MagicMock,
        sample_conversation: Conversation
    ):
        """Test chat completion fails for non-existent conversation."""
        mock_conversation_service.get.return_value = None
        
        request = ChatCompletionRequest(
            conversation_id=sample_conversation.id,
            messages=[ChatMessage(role="user", content="Hello!")],
        )
        
        with pytest.raises(ValueError, match="Conversation not found"):
            await chat_service.chat_completion(request, uuid4())

    @pytest.mark.asyncio
    async def test_chat_completion_model_not_allowed(
        self, chat_service: ChatService, mock_provider_service: MagicMock,
        mock_conversation_service: MagicMock, sample_conversation: Conversation
    ):
        """Test chat completion fails for unsupported model."""
        mock_conversation_service.get.return_value = sample_conversation
        mock_provider_service.get_model_info.return_value = None  # Model not supported
        
        request = ChatCompletionRequest(
            conversation_id=sample_conversation.id,
            messages=[ChatMessage(role="user", content="Hello!")],
            model="unsupported-model",
        )
        
        with pytest.raises(ValueError, match="Model not supported"):
            await chat_service.chat_completion(request, sample_conversation.user_id)

    # --- Streaming Chat Tests ---

    @pytest.mark.asyncio
    async def test_stream_chat_completion_success(
        self, chat_service: ChatService, mock_provider_service: MagicMock,
        mock_conversation_service: MagicMock, mock_message_service: MagicMock,
        mock_usage_service: MagicMock, sample_conversation: Conversation,
        sample_messages: list[Message]
    ):
        """Test successful streaming chat completion."""
        mock_conversation_service.get.return_value = sample_conversation
        mock_message_service.list_by_conversation.return_value = sample_messages
        mock_provider_service.get_model_info.return_value = {"max_tokens": 8192, "supports_streaming": True}
        mock_provider_service.count_tokens.return_value = 100
        
        # Mock streaming response
        async def mock_stream():
            chunks = [
                {"choices": [{"delta": {"content": "Hello"}, "finish_reason": None}]},
                {"choices": [{"delta": {"content": " there"}, "finish_reason": None}]},
                {"choices": [{"delta": {}, "finish_reason": "stop"}]},
            ]
            for chunk in chunks:
                yield chunk
        
        mock_provider_service.stream_chat_completion.return_value = mock_stream()
        
        request = ChatCompletionRequest(
            conversation_id=sample_conversation.id,
            messages=[ChatMessage(role="user", content="Hi")],
            model="gpt-4",
            stream=True,
        )
        
        # Collect streamed chunks
        chunks = []
        async for chunk in chat_service.stream_chat_completion(request, sample_conversation.user_id):
            chunks.append(chunk)
        
        assert len(chunks) == 3
        assert chunks[0].choices[0].delta.content == "Hello"
        assert chunks[1].choices[0].delta.content == " there"
        assert chunks[2].choices[0].finish_reason == "stop"
        
        # Verify assistant message was created after streaming
        mock_message_service.create.assert_called()

    @pytest.mark.asyncio
    async def test_stream_chat_completion_not_supported(
        self, chat_service: ChatService, mock_provider_service: MagicMock,
        mock_conversation_service: MagicMock, sample_conversation: Conversation
    ):
        """Test streaming fails when model doesn't support it."""
        mock_conversation_service.get.return_value = sample_conversation
        mock_provider_service.get_model_info.return_value = {"supports_streaming": False}
        
        request = ChatCompletionRequest(
            conversation_id=sample_conversation.id,
            messages=[ChatMessage(role="user", content="Hi")],
            model="gpt-4",
            stream=True,
        )
        
        with pytest.raises(ValueError, match="Model does not support streaming"):
            async for _ in chat_service.stream_chat_completion(request, sample_conversation.user_id):
                pass

    # --- Conversation Management Tests ---

    @pytest.mark.asyncio
    async def test_create_conversation(
        self, chat_service: ChatService, mock_conversation_service: MagicMock,
        sample_project: Project
    ):
        """Test conversation creation."""
        user_id = uuid4()
        new_conversation = Conversation(
            id=uuid4(),
            title="New Chat",
            project_id=sample_project.id,
            user_id=user_id,
            model="gpt-4",
        )
        mock_conversation_service.create.return_value = new_conversation
        
        conversation = await chat_service.create_conversation(
            project_id=sample_project.id,
            user_id=user_id,
            title="New Chat",
            model="gpt-4",
        )
        
        assert conversation.title == "New Chat"
        assert conversation.model == "gpt-4"
        mock_conversation_service.create.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_conversation(
        self, chat_service: ChatService, mock_conversation_service: MagicMock,
        sample_conversation: Conversation
    ):
        """Test getting conversation."""
        mock_conversation_service.get.return_value = sample_conversation
        
        conversation = await chat_service.get_conversation(
            sample_conversation.id, sample_conversation.user_id
        )
        
        assert conversation.id == sample_conversation.id
        mock_conversation_service.get.assert_called_once_with(sample_conversation.id)

    @pytest.mark.asyncio
    async def test_update_conversation(
        self, chat_service: ChatService, mock_conversation_service: MagicMock,
        sample_conversation: Conversation
    ):
        """Test updating conversation."""
        updated = Conversation(
            **sample_conversation.model_dump(),
            title="Updated Title",
            model="gpt-3.5-turbo",
        )
        mock_conversation_service.get.return_value = sample_conversation
        mock_conversation_service.update.return_value = updated
        
        conversation = await chat_service.update_conversation(
            sample_conversation.id,
            sample_conversation.user_id,
            title="Updated Title",
            model="gpt-3.5-turbo",
        )
        
        assert conversation.title == "Updated Title"
        assert conversation.model == "gpt-3.5-turbo"
        mock_conversation_service.update.assert_called_once()

    @pytest.mark.asyncio
    async def test_list_conversations(
        self, chat_service: ChatService, mock_conversation_service: MagicMock,
        sample_project: Project, sample_conversation: Conversation
    ):
        """Test listing conversations."""
        mock_conversation_service.list_by_project.return_value = [sample_conversation]
        
        conversations = await chat_service.list_conversations(
            sample_project.id, sample_conversation.user_id
        )
        
        assert len(conversations) == 1
        assert conversations[0].id == sample_conversation.id

    # --- Message History Tests ---

    @pytest.mark.asyncio
    async def test_get_message_history(
        self, chat_service: ChatService, mock_message_service: MagicMock,
        sample_conversation: Conversation, sample_messages: list[Message]
    ):
        """Test getting message history."""
        mock_message_service.list_by_conversation.return_value = sample_messages
        
        messages = await chat_service.get_message_history(
            sample_conversation.id, sample_conversation.user_id
        )
        
        assert len(messages) == 2
        assert messages[0].role == "user"
        assert messages[1].role == "assistant"

    @pytest.mark.asyncio
    async def test_delete_message(
        self, chat_service: ChatService, mock_message_service: MagicMock,
        sample_messages: list[Message]
    ):
        """Test deleting a message."""
        message = sample_messages[0]
        mock_message_service.get.return_value = message
        mock_message_service.delete = AsyncMock()
        
        result = await chat_service.delete_message(message.id, message.user_id)
        
        assert result == {"message": "Message deleted"}
        mock_message_service.delete.assert_called_once_with(message.id)

    # --- Token Counting Tests ---

    @pytest.mark.asyncio
    async def test_count_tokens(
        self, chat_service: ChatService, mock_provider_service: MagicMock,
        sample_conversation: Conversation
    ):
        """Test token counting for messages."""
        mock_provider_service.count_tokens.return_value = 150
        
        messages = [
            ChatMessage(role="system", content="You are helpful"),
            ChatMessage(role="user", content="Hello world"),
        ]
        
        count = await chat_service.count_tokens(messages, "gpt-4")
        
        assert count == 150
        mock_provider_service.count_tokens.assert_called_once_with(messages, "gpt-4")

    # --- Tool Calling Tests ---

    @pytest.mark.asyncio
    async def test_chat_completion_with_tools(
        self, chat_service: ChatService, mock_provider_service: MagicMock,
        mock_conversation_service: MagicMock, mock_message_service: MagicMock,
        mock_usage_service: MagicMock, sample_conversation: Conversation,
        sample_messages: list[Message]
    ):
        """Test chat completion with tool calling."""
        mock_conversation_service.get.return_value = sample_conversation
        mock_message_service.list_by_conversation.return_value = sample_messages
        mock_provider_service.get_model_info.return_value = {
            "max_tokens": 8192,
            "supports_tools": True,
        }
        mock_provider_service.count_tokens.return_value = 200
        
        # Mock tool call response
        mock_provider_service.chat_completion.return_value = {
            "id": "chatcmpl-test123",
            "choices": [{
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [{
                        "id": "call_123",
                        "type": "function",
                        "function": {"name": "get_weather", "arguments": '{"location": "NYC"}'},
                    }],
                },
                "finish_reason": "tool_calls",
            }],
            "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
            "model": "gpt-4",
        }
        
        from app.schemas.chat import ChatTool, ChatToolChoice
        request = ChatCompletionRequest(
            conversation_id=sample_conversation.id,
            messages=[ChatMessage(role="user", content="What's the weather?")],
            model="gpt-4",
            tools=[ChatTool(type="function", function={"name": "get_weather", "parameters": {}})],
            tool_choice=ChatToolChoice(type="auto"),
        )
        
        response = await chat_service.chat_completion(request, sample_conversation.user_id)
        
        assert response.choices[0].message.tool_calls is not None
        assert len(response.choices[0].message.tool_calls) == 1
        assert response.choices[0].message.tool_calls[0].function.name == "get_weather"
        mock_provider_service.chat_completion.assert_called_once()

    @pytest.mark.asyncio
    async def test_chat_completion_tools_not_supported(
        self, chat_service: ChatService, mock_provider_service: MagicMock,
        mock_conversation_service: MagicMock, sample_conversation: Conversation
    ):
        """Test tool calling fails when model doesn't support it."""
        mock_conversation_service.get.return_value = sample_conversation
        mock_provider_service.get_model_info.return_value = {"supports_tools": False}
        
        from app.schemas.chat import ChatTool
        request = ChatCompletionRequest(
            conversation_id=sample_conversation.id,
            messages=[ChatMessage(role="user", content="Test")],
            model="gpt-4",
            tools=[ChatTool(type="function", function={"name": "test", "parameters": {}})],
        )
        
        with pytest.raises(ValueError, match="Model does not support tool calling"):
            await chat_service.chat_completion(request, sample_conversation.user_id)

    # --- Error Handling Tests ---

    @pytest.mark.asyncio
    async def test_chat_completion_provider_error(
        self, chat_service: ChatService, mock_provider_service: MagicMock,
        mock_conversation_service: MagicMock, sample_conversation: Conversation,
        sample_messages: list[Message]
    ):
        """Test handling of provider errors."""
        mock_conversation_service.get.return_value = sample_conversation
        mock_message_service.list_by_conversation.return_value = sample_messages
        mock_provider_service.get_model_info.return_value = {"max_tokens": 8192}
        mock_provider_service.count_tokens.return_value = 100
        mock_provider_service.chat_completion.side_effect = Exception("Provider unavailable")
        
        request = ChatCompletionRequest(
            conversation_id=sample_conversation.id,
            messages=[ChatMessage(role="user", content="Hello")],
            model="gpt-4",
        )
        
        with pytest.raises(Exception, match="Provider unavailable"):
            await chat_service.chat_completion(request, sample_conversation.user_id)

    @pytest.mark.asyncio
    async def test_chat_completion_token_limit_exceeded(
        self, chat_service: ChatService, mock_provider_service: MagicMock,
        mock_conversation_service: MagicMock, mock_message_service: MagicMock,
        sample_conversation: Conversation, sample_messages: list[Message]
    ):
        """Test handling of token limit exceeded."""
        mock_conversation_service.get.return_value = sample_conversation
        mock_message_service.list_by_conversation.return_value = sample_messages
        mock_provider_service.get_model_info.return_value = {"max_tokens": 1000}
        mock_provider_service.count_tokens.return_value = 2000  # Exceeds limit
        
        request = ChatCompletionRequest(
            conversation_id=sample_conversation.id,
            messages=[ChatMessage(role="user", content="Hello")],
            model="gpt-4",
        )
        
        with pytest.raises(ValueError, match="Token limit exceeded"):
            await chat_service.chat_completion(request, sample_conversation.user_id)


# Property-based tests
from hypothesis import given, strategies as st, assume

class TestChatServicePropertyBased:
    """Property-based tests for ChatService."""

    @given(
        temperature=st.floats(min_value=0.0, max_value=2.0),
        max_tokens=st.integers(min_value=1, max_value=8192),
    )
    @pytest.mark.asyncio
    async def test_chat_completion_valid_parameters(
        self, temperature: float, max_tokens: int,
        chat_service: ChatService, mock_provider_service: MagicMock,
        mock_conversation_service: MagicMock, mock_message_service: MagicMock,
        sample_conversation: Conversation, sample_messages: list[Message]
    ):
        """Test chat completion with various valid parameters."""
        mock_conversation_service.get.return_value = sample_conversation
        mock_message_service.list_by_conversation.return_value = sample_messages
        mock_provider_service.get_model_info.return_value = {"max_tokens": 8192}
        mock_provider_service.count_tokens.return_value = 100
        mock_provider_service.chat_completion.return_value = {
            "id": "test", "choices": [{"index": 0, "message": {"role": "assistant", "content": "OK"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 50, "completion_tokens": 10, "total_tokens": 60},
            "model": "gpt-4",
        }
        
        request = ChatCompletionRequest(
            conversation_id=sample_conversation.id,
            messages=[ChatMessage(role="user", content="Test")],
            model="gpt-4",
            temperature=temperature,
            max_tokens=max_tokens,
        )
        
        response = await chat_service.chat_completion(request, sample_conversation.user_id)
        assert response is not None

    @given(
        message_content=st.text(min_size=1, max_size=4000),
    )
    @pytest.mark.asyncio
    async def test_chat_completion_various_messages(
        self, message_content: str,
        chat_service: ChatService, mock_provider_service: MagicMock,
        mock_conversation_service: MagicMock, mock_message_service: MagicMock,
        sample_conversation: Conversation, sample_messages: list[Message]
    ):
        """Test chat completion with various message contents."""
        assume(len(message_content.strip()) > 0)
        
        mock_conversation_service.get.return_value = sample_conversation
        mock_message_service.list_by_conversation.return_value = sample_messages
        mock_provider_service.get_model_info.return_value = {"max_tokens": 8192}
        mock_provider_service.count_tokens.return_value = len(message_content) // 4 + 50
        mock_provider_service.chat_completion.return_value = {
            "id": "test", "choices": [{"index": 0, "message": {"role": "assistant", "content": "OK"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 50, "completion_tokens": 10, "total_tokens": 60},
            "model": "gpt-4",
        }
        
        request = ChatCompletionRequest(
            conversation_id=sample_conversation.id,
            messages=[ChatMessage(role="user", content=message_content)],
            model="gpt-4",
        )
        
        response = await chat_service.chat_completion(request, sample_conversation.user_id)
        assert response is not None