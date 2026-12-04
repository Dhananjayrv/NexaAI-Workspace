"""
AI Provider service for NexaAI Workspace.

Provides multi-provider AI abstraction with unified interface,
cost tracking, fallback chains, and circuit breaker pattern.
"""
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum as PyEnum
from typing import TYPE_CHECKING, Any, AsyncGenerator, Optional
from uuid import UUID

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage
from langchain_core.callbacks import AsyncCallbackHandler
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import (
    NotFoundError,
    AIProviderError,
    AIProviderRateLimitedError,
    AIContentFilteredError,
    ErrorCode,
)
from app.models import (
    AIProvider,
    AIProviderCreate,
    AIProviderUpdate,
    AIProviderType,
    AIProviderStatus,
    AIModel,
)
from app.core.security import encryption_service

if TYPE_CHECKING:
    from app.models import User


class ProviderCapability(str, PyEnum):
    """AI Provider capabilities."""

    CHAT = "chat"
    COMPLETION = "completion"
    EMBEDDING = "embedding"
    IMAGE_GENERATION = "image_generation"
    IMAGE_ANALYSIS = "image_analysis"
    AUDIO_TRANSCRIPTION = "audio_transcription"
    AUDIO_GENERATION = "audio_generation"
    TOOL_CALLING = "tool_calling"
    VISION = "vision"
    REASONING = "reasoning"
    STREAMING = "streaming"


@dataclass
class ModelInfo:
    """Information about an AI model."""

    id: str
    name: str
    provider: AIProviderType
    capabilities: list[ProviderCapability] = field(default_factory=list)
    context_window: int = 4096
    max_output_tokens: int = 4096
    input_cost_per_million: float = 0.0
    output_cost_per_million: float = 0.0
    is_deprecated: bool = False
    description: str | None = None


@dataclass
class GenerationResult:
    """Result of text generation."""

    content: str
    model: str
    provider: AIProviderType
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cost_usd: float = 0.0
    finish_reason: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    citations: list[dict] = field(default_factory=list)
    tool_calls: list[dict] = field(default_factory=list)


@dataclass
class StreamChunk:
    """Streaming response chunk."""

    content: str
    is_final: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)
    tokens_used: int | None = None
    cost_usd: float | None = None


class CircuitBreakerState(str, PyEnum):
    """Circuit breaker states."""

    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Failing, reject requests
    HALF_OPEN = "half_open"  # Testing recovery


@dataclass
class CircuitBreaker:
    """Circuit breaker for provider fault tolerance."""

    failure_threshold: int = 5
    recovery_timeout: int = 60  # seconds
    half_open_max_calls: int = 3

    state: CircuitBreakerState = CircuitBreakerState.CLOSED
    failure_count: int = 0
    success_count: int = 0
    last_failure_time: datetime | None = None
    half_open_calls: int = 0

    def record_success(self) -> None:
        """Record successful call."""
        self.failure_count = 0
        if self.state == CircuitBreakerState.HALF_OPEN:
            self.success_count += 1
            if self.success_count >= self.half_open_max_calls:
                self.state = CircuitBreakerState.CLOSED
                self.success_count = 0

    def record_failure(self) -> None:
        """Record failed call."""
        self.failure_count += 1
        self.last_failure_time = datetime.now(UTC)

        if self.state == CircuitBreakerState.HALF_OPEN:
            self.state = CircuitBreakerState.OPEN
            self.half_open_calls = 0
        elif self.failure_count >= self.failure_threshold:
            self.state = CircuitBreakerState.OPEN

    def can_execute(self) -> bool:
        """Check if request can be executed."""
        if self.state == CircuitBreakerState.CLOSED:
            return True

        if self.state == CircuitBreakerState.OPEN:
            if self.last_failure_time:
                elapsed = (datetime.now(UTC) - self.last_failure_time).total_seconds()
                if elapsed >= self.recovery_timeout:
                    self.state = CircuitBreakerState.HALF_OPEN
                    self.half_open_calls = 0
                    return True
            return False

        # HALF_OPEN
        if self.half_open_calls < self.half_open_max_calls:
            self.half_open_calls += 1
            return True
        return False


class AIProviderBase(ABC):
    """Abstract base class for AI providers."""

    def __init__(self, provider_type: AIProviderType):
        self.provider_type = provider_type
        self.circuit_breaker = CircuitBreaker()
        self._models: list[ModelInfo] = []
        self._llm_cache: dict[str, BaseChatModel] = {}

    @property
    @abstractmethod
    def supported_models(self) -> list[ModelInfo]:
        """List of supported models."""
        pass

    @property
    @abstractmethod
    def default_model(self) -> str:
        """Default model identifier."""
        pass

    @abstractmethod
    async def create_llm(
        self,
        model: str,
        api_key: str,
        base_url: str | None,
        organization_id: str | None,
        settings: dict,
        streaming: bool,
    ) -> BaseChatModel:
        """Create LangChain LLM instance."""
        pass

    @abstractmethod
    async def list_models(self, api_key: str, base_url: str | None) -> list[ModelInfo]:
        """Fetch available models from provider API."""
        pass

    @abstractmethod
    async def health_check(self, api_key: str, base_url: str | None, model: str) -> bool:
        """Check provider health."""
        pass

    def get_model_info(self, model_id: str) -> ModelInfo | None:
        """Get model info by ID."""
        for model in self.supported_models:
            if model.id == model_id:
                return model
        return None

    def calculate_cost(
        self, model: str, prompt_tokens: int, completion_tokens: int
    ) -> float:
        """Calculate cost for token usage."""
        model_info = self.get_model_info(model)
        if not model_info:
            return 0.0

        input_cost = (prompt_tokens / 1_000_000) * model_info.input_cost_per_million
        output_cost = (completion_tokens / 1_000_000) * model_info.output_cost_per_million
        return round(input_cost + output_cost, 6)


# ============================================================
# PROVIDER IMPLEMENTATIONS
# ============================================================

class OpenAIProvider(AIProviderBase):
    """OpenAI provider (GPT-4o, GPT-4o-mini, GPT-3.5-turbo)."""

    def __init__(self):
        super().__init__(AIProviderType.OPENAI)
        self._models = [
            ModelInfo(
                id="gpt-4o",
                name="GPT-4o",
                provider=AIProviderType.OPENAI,
                capabilities=[
                    ProviderCapability.CHAT, ProviderCapability.TOOL_CALLING,
                    ProviderCapability.VISION, ProviderCapability.REASONING, ProviderCapability.STREAMING
                ],
                context_window=128000,
                max_output_tokens=16384,
                input_cost_per_million=5.00,
                output_cost_per_million=15.00,
                description="Most capable GPT-4 model with vision and tool calling",
            ),
            ModelInfo(
                id="gpt-4o-mini",
                name="GPT-4o Mini",
                provider=AIProviderType.OPENAI,
                capabilities=[
                    ProviderCapability.CHAT, ProviderCapability.TOOL_CALLING,
                    ProviderCapability.VISION, ProviderCapability.REASONING, ProviderCapability.STREAMING
                ],
                context_window=128000,
                max_output_tokens=16384,
                input_cost_per_million=0.15,
                output_cost_per_million=0.60,
                description="Cost-efficient small model with vision",
            ),
            ModelInfo(
                id="gpt-4o-2024-11-20",
                name="GPT-4o (Nov 2024)",
                provider=AIProviderType.OPENAI,
                capabilities=[
                    ProviderCapability.CHAT, ProviderCapability.TOOL_CALLING,
                    ProviderCapability.VISION, ProviderCapability.REASONING, ProviderCapability.STREAMING
                ],
                context_window=128000,
                max_output_tokens=16384,
                input_cost_per_million=5.00,
                output_cost_per_million=15.00,
                is_deprecated=False,
            ),
            ModelInfo(
                id="gpt-4-turbo",
                name="GPT-4 Turbo",
                provider=AIProviderType.OPENAI,
                capabilities=[
                    ProviderCapability.CHAT, ProviderCapability.TOOL_CALLING,
                    ProviderCapability.VISION, ProviderCapability.STREAMING
                ],
                context_window=128000,
                max_output_tokens=4096,
                input_cost_per_million=10.00,
                output_cost_per_million=30.00,
            ),
            ModelInfo(
                id="gpt-3.5-turbo",
                name="GPT-3.5 Turbo",
                provider=AIProviderType.OPENAI,
                capabilities=[ProviderCapability.CHAT, ProviderCapability.STREAMING],
                context_window=16385,
                max_output_tokens=4096,
                input_cost_per_million=0.50,
                output_cost_per_million=1.50,
            ),
        ]

    @property
    def supported_models(self) -> list[ModelInfo]:
        return self._models

    @property
    def default_model(self) -> str:
        return "gpt-4o-mini"

    async def create_llm(
        self,
        model: str,
        api_key: str,
        base_url: str | None,
        organization_id: str | None,
        settings: dict,
        streaming: bool,
    ) -> BaseChatModel:
        from langchain_openai import ChatOpenAI

        common_params = {
            "model": model,
            "temperature": settings.get("temperature", 0.7),
            "max_tokens": settings.get("max_tokens"),
            "top_p": settings.get("top_p", 1.0),
            "streaming": streaming,
        }

        return ChatOpenAI(
            api_key=api_key,
            base_url=base_url,
            organization=organization_id,
            **common_params,
        )

    async def list_models(self, api_key: str, base_url: str | None) -> list[ModelInfo]:
        try:
            from openai import AsyncOpenAI
            client = AsyncOpenAI(api_key=api_key, base_url=base_url)
            models = await client.models.list()
            # Filter for chat models
            chat_models = [m for m in models.data if "gpt" in m.id.lower()]
            return [
                ModelInfo(
                    id=m.id,
                    name=m.id,
                    provider=AIProviderType.OPENAI,
                    capabilities=[ProviderCapability.CHAT, ProviderCapability.STREAMING],
                )
                for m in chat_models
            ]
        except Exception:
            return self._models

    async def health_check(self, api_key: str, base_url: str | None, model: str) -> bool:
        try:
            llm = await self.create_llm(model, api_key, base_url, None, {}, False)
            from langchain_core.messages import HumanMessage
            await llm.ainvoke([HumanMessage(content="Hello")])
            return True
        except Exception:
            return False


class AnthropicProvider(AIProviderBase):
    """Anthropic provider (Claude 3.5 Sonnet, Opus, Haiku)."""

    def __init__(self):
        super().__init__(AIProviderType.ANTHROPIC)
        self._models = [
            ModelInfo(
                id="claude-3-5-sonnet-20241022",
                name="Claude 3.5 Sonnet",
                provider=AIProviderType.ANTHROPIC,
                capabilities=[
                    ProviderCapability.CHAT, ProviderCapability.TOOL_CALLING,
                    ProviderCapability.VISION, ProviderCapability.REASONING, ProviderCapability.STREAMING
                ],
                context_window=200000,
                max_output_tokens=8192,
                input_cost_per_million=3.00,
                output_cost_per_million=15.00,
                description="Most intelligent Claude model",
            ),
            ModelInfo(
                id="claude-3-5-haiku-20241022",
                name="Claude 3.5 Haiku",
                provider=AIProviderType.ANTHROPIC,
                capabilities=[
                    ProviderCapability.CHAT, ProviderCapability.TOOL_CALLING,
                    ProviderCapability.VISION, ProviderCapability.STREAMING
                ],
                context_window=200000,
                max_output_tokens=8192,
                input_cost_per_million=0.80,
                output_cost_per_million=4.00,
                description="Fast and cost-effective",
            ),
            ModelInfo(
                id="claude-3-opus-20240229",
                name="Claude 3 Opus",
                provider=AIProviderType.ANTHROPIC,
                capabilities=[
                    ProviderCapability.CHAT, ProviderCapability.TOOL_CALLING,
                    ProviderCapability.VISION, ProviderCapability.REASONING, ProviderCapability.STREAMING
                ],
                context_window=200000,
                max_output_tokens=4096,
                input_cost_per_million=15.00,
                output_cost_per_million=75.00,
                description="Most powerful for complex tasks",
            ),
            ModelInfo(
                id="claude-3-sonnet-20240229",
                name="Claude 3 Sonnet",
                provider=AIProviderType.ANTHROPIC,
                capabilities=[
                    ProviderCapability.CHAT, ProviderCapability.TOOL_CALLING,
                    ProviderCapability.VISION, ProviderCapability.STREAMING
                ],
                context_window=200000,
                max_output_tokens=4096,
                input_cost_per_million=3.00,
                output_cost_per_million=15.00,
            ),
            ModelInfo(
                id="claude-3-haiku-20240307",
                name="Claude 3 Haiku",
                provider=AIProviderType.ANTHROPIC,
                capabilities=[ProviderCapability.CHAT, ProviderCapability.STREAMING],
                context_window=200000,
                max_output_tokens=4096,
                input_cost_per_million=0.25,
                output_cost_per_million=1.25,
            ),
        ]

    @property
    def supported_models(self) -> list[ModelInfo]:
        return self._models

    @property
    def default_model(self) -> str:
        return "claude-3-5-sonnet-20241022"

    async def create_llm(
        self,
        model: str,
        api_key: str,
        base_url: str | None,
        organization_id: str | None,
        settings: dict,
        streaming: bool,
    ) -> BaseChatModel:
        from langchain_anthropic import ChatAnthropic

        common_params = {
            "model": model,
            "temperature": settings.get("temperature", 0.7),
            "max_tokens": settings.get("max_tokens", 4096),
            "top_p": settings.get("top_p", 1.0),
            "streaming": streaming,
        }

        return ChatAnthropic(
            api_key=api_key,
            base_url=base_url,
            **common_params,
        )

    async def list_models(self, api_key: str, base_url: str | None) -> list[ModelInfo]:
        # Anthropic doesn't have a models list API
        return self._models

    async def health_check(self, api_key: str, base_url: str | None, model: str) -> bool:
        try:
            llm = await self.create_llm(model, api_key, base_url, None, {}, False)
            from langchain_core.messages import HumanMessage
            await llm.ainvoke([HumanMessage(content="Hello")])
            return True
        except Exception:
            return False


class GoogleProvider(AIProviderBase):
    """Google provider (Gemini 1.5 Pro/Flash, 1.0 Pro)."""

    def __init__(self):
        super().__init__(AIProviderType.GOOGLE)
        self._models = [
            ModelInfo(
                id="gemini-1.5-pro",
                name="Gemini 1.5 Pro",
                provider=AIProviderType.GOOGLE,
                capabilities=[
                    ProviderCapability.CHAT, ProviderCapability.TOOL_CALLING,
                    ProviderCapability.VISION, ProviderCapability.REASONING, ProviderCapability.STREAMING
                ],
                context_window=2000000,
                max_output_tokens=8192,
                input_cost_per_million=1.25,
                output_cost_per_million=5.00,
                description="Most capable Gemini model with 2M context",
            ),
            ModelInfo(
                id="gemini-1.5-flash",
                name="Gemini 1.5 Flash",
                provider=AIProviderType.GOOGLE,
                capabilities=[
                    ProviderCapability.CHAT, ProviderCapability.TOOL_CALLING,
                    ProviderCapability.VISION, ProviderCapability.STREAMING
                ],
                context_window=1000000,
                max_output_tokens=8192,
                input_cost_per_million=0.075,
                output_cost_per_million=0.30,
                description="Fast and cost-efficient",
            ),
            ModelInfo(
                id="gemini-1.0-pro",
                name="Gemini 1.0 Pro",
                provider=AIProviderType.GOOGLE,
                capabilities=[ProviderCapability.CHAT, ProviderCapability.STREAMING],
                context_window=32768,
                max_output_tokens=2048,
                input_cost_per_million=0.50,
                output_cost_per_million=1.50,
            ),
        ]

    @property
    def supported_models(self) -> list[ModelInfo]:
        return self._models

    @property
    def default_model(self) -> str:
        return "gemini-1.5-flash"

    async def create_llm(
        self,
        model: str,
        api_key: str,
        base_url: str | None,
        organization_id: str | None,
        settings: dict,
        streaming: bool,
    ) -> BaseChatModel:
        from langchain_google_genai import ChatGoogleGenerativeAI

        common_params = {
            "model": model,
            "temperature": settings.get("temperature", 0.7),
            "max_output_tokens": settings.get("max_tokens"),
            "top_p": settings.get("top_p", 1.0),
            "streaming": streaming,
        }

        return ChatGoogleGenerativeAI(
            google_api_key=api_key,
            **common_params,
        )

    async def list_models(self, api_key: str, base_url: str | None) -> list[ModelInfo]:
        try:
            import google.generativeai as genai
            genai.configure(api_key=api_key)
            models = genai.list_models()
            return [
                ModelInfo(
                    id=m.name.replace("models/", ""),
                    name=m.display_name,
                    provider=AIProviderType.GOOGLE,
                    capabilities=[ProviderCapability.CHAT],
                )
                for m in models
                if "generateContent" in m.supported_generation_methods
            ]
        except Exception:
            return self._models

    async def health_check(self, api_key: str, base_url: str | None, model: str) -> bool:
        try:
            llm = await self.create_llm(model, api_key, base_url, None, {}, False)
            from langchain_core.messages import HumanMessage
            await llm.ainvoke([HumanMessage(content="Hello")])
            return True
        except Exception:
            return False


class GroqProvider(AIProviderBase):
    """Groq provider (Llama 3.1, Mixtral, Gemma)."""

    def __init__(self):
        super().__init__(AIProviderType.GROQ)
        self._models = [
            ModelInfo(
                id="llama-3.1-70b-versatile",
                name="Llama 3.1 70B",
                provider=AIProviderType.GROQ,
                capabilities=[
                    ProviderCapability.CHAT, ProviderCapability.TOOL_CALLING,
                    ProviderCapability.REASONING, ProviderCapability.STREAMING
                ],
                context_window=131072,
                max_output_tokens=8192,
                input_cost_per_million=0.59,
                output_cost_per_million=0.79,
                description="Largest Llama 3.1 model on Groq",
            ),
            ModelInfo(
                id="llama-3.1-8b-instant",
                name="Llama 3.1 8B",
                provider=AIProviderType.GROQ,
                capabilities=[ProviderCapability.CHAT, ProviderCapability.STREAMING],
                context_window=131072,
                max_output_tokens=8192,
                input_cost_per_million=0.05,
                output_cost_per_million=0.08,
                description="Fast and efficient small model",
            ),
            ModelInfo(
                id="mixtral-8x7b-32768",
                name="Mixtral 8x7B",
                provider=AIProviderType.GROQ,
                capabilities=[ProviderCapability.CHAT, ProviderCapability.STREAMING],
                context_window=32768,
                max_output_tokens=8192,
                input_cost_per_million=0.24,
                output_cost_per_million=0.24,
            ),
            ModelInfo(
                id="gemma2-9b-it",
                name="Gemma 2 9B",
                provider=AIProviderType.GROQ,
                capabilities=[ProviderCapability.CHAT, ProviderCapability.STREAMING],
                context_window=8192,
                max_output_tokens=8192,
                input_cost_per_million=0.10,
                output_cost_per_million=0.10,
            ),
        ]

    @property
    def supported_models(self) -> list[ModelInfo]:
        return self._models

    @property
    def default_model(self) -> str:
        return "llama-3.1-8b-instant"

    async def create_llm(
        self,
        model: str,
        api_key: str,
        base_url: str | None,
        organization_id: str | None,
        settings: dict,
        streaming: bool,
    ) -> BaseChatModel:
        from langchain_groq import ChatGroq

        common_params = {
            "model": model,
            "temperature": settings.get("temperature", 0.7),
            "max_tokens": settings.get("max_tokens"),
            "top_p": settings.get("top_p", 1.0),
            "streaming": streaming,
        }

        return ChatGroq(
            api_key=api_key,
            **common_params,
        )

    async def list_models(self, api_key: str, base_url: str | None) -> list[ModelInfo]:
        try:
            from groq import AsyncGroq
            client = AsyncGroq(api_key=api_key)
            models = await client.models.list()
            return [
                ModelInfo(
                    id=m.id,
                    name=m.id,
                    provider=AIProviderType.GROQ,
                    capabilities=[ProviderCapability.CHAT, ProviderCapability.STREAMING],
                )
                for m in models.data
            ]
        except Exception:
            return self._models

    async def health_check(self, api_key: str, base_url: str | None, model: str) -> bool:
        try:
            llm = await self.create_llm(model, api_key, base_url, None, {}, False)
            from langchain_core.messages import HumanMessage
            await llm.ainvoke([HumanMessage(content="Hello")])
            return True
        except Exception:
            return False


class MistralProvider(AIProviderBase):
    """Mistral provider (Mistral Large, Medium, Small)."""

    def __init__(self):
        super().__init__(AIProviderType.MISTRAL)
        self._models = [
            ModelInfo(
                id="mistral-large-latest",
                name="Mistral Large",
                provider=AIProviderType.MISTRAL,
                capabilities=[
                    ProviderCapability.CHAT, ProviderCapability.TOOL_CALLING,
                    ProviderCapability.REASONING, ProviderCapability.STREAMING
                ],
                context_window=128000,
                max_output_tokens=8192,
                input_cost_per_million=4.00,
                output_cost_per_million=12.00,
            ),
            ModelInfo(
                id="mistral-medium-latest",
                name="Mistral Medium",
                provider=AIProviderType.MISTRAL,
                capabilities=[ProviderCapability.CHAT, ProviderCapability.STREAMING],
                context_window=32768,
                max_output_tokens=8192,
                input_cost_per_million=2.70,
                output_cost_per_million=8.10,
            ),
            ModelInfo(
                id="mistral-small-latest",
                name="Mistral Small",
                provider=AIProviderType.MISTRAL,
                capabilities=[ProviderCapability.CHAT, ProviderCapability.STREAMING],
                context_window=32768,
                max_output_tokens=8192,
                input_cost_per_million=0.20,
                output_cost_per_million=0.60,
            ),
        ]

    @property
    def supported_models(self) -> list[ModelInfo]:
        return self._models

    @property
    def default_model(self) -> str:
        return "mistral-small-latest"

    async def create_llm(
        self,
        model: str,
        api_key: str,
        base_url: str | None,
        organization_id: str | None,
        settings: dict,
        streaming: bool,
    ) -> BaseChatModel:
        from langchain_mistralai import ChatMistralAI

        common_params = {
            "model": model,
            "temperature": settings.get("temperature", 0.7),
            "max_tokens": settings.get("max_tokens"),
            "top_p": settings.get("top_p", 1.0),
            "streaming": streaming,
        }

        return ChatMistralAI(
            api_key=api_key,
            **common_params,
        )

    async def list_models(self, api_key: str, base_url: str | None) -> list[ModelInfo]:
        return self._models

    async def health_check(self, api_key: str, base_url: str | None, model: str) -> bool:
        try:
            llm = await self.create_llm(model, api_key, base_url, None, {}, False)
            from langchain_core.messages import HumanMessage
            await llm.ainvoke([HumanMessage(content="Hello")])
            return True
        except Exception:
            return False


class CohereProvider(AIProviderBase):
    """Cohere provider (Command R+, Command R)."""

    def __init__(self):
        super().__init__(AIProviderType.COHERE)
        self._models = [
            ModelInfo(
                id="command-r-plus",
                name="Command R+",
                provider=AIProviderType.COHERE,
                capabilities=[
                    ProviderCapability.CHAT, ProviderCapability.TOOL_CALLING,
                    ProviderCapability.REASONING, ProviderCapability.STREAMING
                ],
                context_window=128000,
                max_output_tokens=4096,
                input_cost_per_million=3.00,
                output_cost_per_million=15.00,
            ),
            ModelInfo(
                id="command-r",
                name="Command R",
                provider=AIProviderType.COHERE,
                capabilities=[
                    ProviderCapability.CHAT, ProviderCapability.TOOL_CALLING,
                    ProviderCapability.STREAMING
                ],
                context_window=128000,
                max_output_tokens=4096,
                input_cost_per_million=0.50,
                output_cost_per_million=1.50,
            ),
        ]

    @property
    def supported_models(self) -> list[ModelInfo]:
        return self._models

    @property
    def default_model(self) -> str:
        return "command-r"

    async def create_llm(
        self,
        model: str,
        api_key: str,
        base_url: str | None,
        organization_id: str | None,
        settings: dict,
        streaming: bool,
    ) -> BaseChatModel:
        from langchain_cohere import ChatCohere

        common_params = {
            "model": model,
            "temperature": settings.get("temperature", 0.7),
            "max_tokens": settings.get("max_tokens"),
            "top_p": settings.get("top_p", 1.0),
            "streaming": streaming,
        }

        return ChatCohere(
            api_key=api_key,
            **common_params,
        )

    async def list_models(self, api_key: str, base_url: str | None) -> list[ModelInfo]:
        return self._models

    async def health_check(self, api_key: str, base_url: str | None, model: str) -> bool:
        try:
            llm = await self.create_llm(model, api_key, base_url, None, {}, False)
            from langchain_core.messages import HumanMessage
            await llm.ainvoke([HumanMessage(content="Hello")])
            return True
        except Exception:
            return False


class OllamaProvider(AIProviderBase):
    """Ollama provider for local models."""

    def __init__(self):
        super().__init__(AIProviderType.OLLAMA)
        # Ollama models are dynamic - fetched from local instance
        self._models = [
            ModelInfo(
                id="llama3.1",
                name="Llama 3.1",
                provider=AIProviderType.OLLAMA,
                capabilities=[ProviderCapability.CHAT, ProviderCapability.STREAMING],
                context_window=131072,
                input_cost_per_million=0.0,
                output_cost_per_million=0.0,
            ),
            ModelInfo(
                id="llama3.1:70b",
                name="Llama 3.1 70B",
                provider=AIProviderType.OLLAMA,
                capabilities=[ProviderCapability.CHAT, ProviderCapability.STREAMING],
                context_window=131072,
                input_cost_per_million=0.0,
                output_cost_per_million=0.0,
            ),
            ModelInfo(
                id="mistral",
                name="Mistral 7B",
                provider=AIProviderType.OLLAMA,
                capabilities=[ProviderCapability.CHAT, ProviderCapability.STREAMING],
                context_window=32768,
                input_cost_per_million=0.0,
                output_cost_per_million=0.0,
            ),
            ModelInfo(
                id="codellama",
                name="Code Llama",
                provider=AIProviderType.OLLAMA,
                capabilities=[ProviderCapability.CHAT, ProviderCapability.STREAMING],
                context_window=16384,
                input_cost_per_million=0.0,
                output_cost_per_million=0.0,
            ),
            ModelInfo(
                id="phi3",
                name="Phi-3",
                provider=AIProviderType.OLLAMA,
                capabilities=[ProviderCapability.CHAT, ProviderCapability.STREAMING],
                context_window=4096,
                input_cost_per_million=0.0,
                output_cost_per_million=0.0,
            ),
            ModelInfo(
                id="gemma2",
                name="Gemma 2",
                provider=AIProviderType.OLLAMA,
                capabilities=[ProviderCapability.CHAT, ProviderCapability.STREAMING],
                context_window=8192,
                input_cost_per_million=0.0,
                output_cost_per_million=0.0,
            ),
        ]

    @property
    def supported_models(self) -> list[ModelInfo]:
        return self._models

    @property
    def default_model(self) -> str:
        return "llama3.1"

    async def create_llm(
        self,
        model: str,
        api_key: str,
        base_url: str | None,
        organization_id: str | None,
        settings: dict,
        streaming: bool,
    ) -> BaseChatModel:
        from langchain_ollama import ChatOllama

        common_params = {
            "model": model,
            "temperature": settings.get("temperature", 0.7),
            "num_predict": settings.get("max_tokens"),
            "top_p": settings.get("top_p", 1.0),
            "streaming": streaming,
        }

        return ChatOllama(
            base_url=base_url or settings.OLLAMA_BASE_URL,
            **common_params,
        )

    async def list_models(self, api_key: str, base_url: str | None) -> list[ModelInfo]:
        try:
            import ollama
            client = ollama.AsyncClient(host=base_url or settings.OLLAMA_BASE_URL)
            models = await client.list()
            return [
                ModelInfo(
                    id=m.model,
                    name=m.model,
                    provider=AIProviderType.OLLAMA,
                    capabilities=[ProviderCapability.CHAT, ProviderCapability.STREAMING],
                    input_cost_per_million=0.0,
                    output_cost_per_million=0.0,
                )
                for m in models.models
            ]
        except Exception:
            return self._models

    async def health_check(self, api_key: str, base_url: str | None, model: str) -> bool:
        try:
            import ollama
            client = ollama.AsyncClient(host=base_url or settings.OLLAMA_BASE_URL)
            await client.list()
            return True
        except Exception:
            return False

    async def pull_model(self, base_url: str | None, model: str) -> bool:
        """Pull a model in Ollama."""
        try:
            import ollama
            client = ollama.AsyncClient(host=base_url or settings.OLLAMA_BASE_URL)
            await client.pull(model)
            return True
        except Exception:
            return False


class CustomProvider(AIProviderBase):
    """Custom OpenAI-compatible endpoint provider."""

    def __init__(self):
        super().__init__(AIProviderType.CUSTOM)
        self._models = []

    @property
    def supported_models(self) -> list[ModelInfo]:
        return self._models

    @property
    def default_model(self) -> str:
        return "custom-model"

    async def create_llm(
        self,
        model: str,
        api_key: str,
        base_url: str | None,
        organization_id: str | None,
        settings: dict,
        streaming: bool,
    ) -> BaseChatModel:
        from langchain_openai import ChatOpenAI

        common_params = {
            "model": model,
            "temperature": settings.get("temperature", 0.7),
            "max_tokens": settings.get("max_tokens"),
            "top_p": settings.get("top_p", 1.0),
            "streaming": streaming,
        }

        return ChatOpenAI(
            api_key=api_key or "dummy",
            base_url=base_url,
            **common_params,
        )

    async def list_models(self, api_key: str, base_url: str | None) -> list[ModelInfo]:
        if not base_url:
            return []
        try:
            from openai import AsyncOpenAI
            client = AsyncOpenAI(api_key=api_key or "dummy", base_url=base_url)
            models = await client.models.list()
            return [
                ModelInfo(
                    id=m.id,
                    name=m.id,
                    provider=AIProviderType.CUSTOM,
                    capabilities=[ProviderCapability.CHAT, ProviderCapability.STREAMING],
                )
                for m in models.data
            ]
        except Exception:
            return []

    async def health_check(self, api_key: str, base_url: str | None, model: str) -> bool:
        if not base_url:
            return False
        try:
            llm = await self.create_llm(model, api_key, base_url, None, {}, False)
            from langchain_core.messages import HumanMessage
            await llm.ainvoke([HumanMessage(content="Hello")])
            return True
        except Exception:
            return False


# ============================================================
# PROVIDER FACTORY
# ============================================================

class ProviderFactory:
    """Factory for creating and managing AI provider instances."""

    _providers: dict[AIProviderType, AIProviderBase] = {}
    _initialized = False

    @classmethod
    def initialize(cls) -> None:
        """Initialize all provider instances."""
        if cls._initialized:
            return

        cls._providers = {
            AIProviderType.OPENAI: OpenAIProvider(),
            AIProviderType.ANTHROPIC: AnthropicProvider(),
            AIProviderType.GOOGLE: GoogleProvider(),
            AIProviderType.GROQ: GroqProvider(),
            AIProviderType.MISTRAL: MistralProvider(),
            AIProviderType.COHERE: CohereProvider(),
            AIProviderType.OLLAMA: OllamaProvider(),
            AIProviderType.CUSTOM: CustomProvider(),
        }
        cls._initialized = True

    @classmethod
    def get_provider(cls, provider_type: AIProviderType) -> AIProviderBase:
        """Get provider instance by type."""
        cls.initialize()
        provider = cls._providers.get(provider_type)
        if not provider:
            raise AIProviderError(f"Unknown provider type: {provider_type}")
        return provider

    @classmethod
    def get_all_providers(cls) -> dict[AIProviderType, AIProviderBase]:
        """Get all provider instances."""
        cls.initialize()
        return cls._providers.copy()

    @classmethod
    async def get_best_provider(
        cls,
        required_capabilities: list[ProviderCapability] | None = None,
        max_cost_per_million: float | None = None,
        prefer_local: bool = False,
    ) -> AIProviderBase | None:
        """Auto-select best provider based on criteria."""
        cls.initialize()

        candidates = []
        for provider_type, provider in cls._providers.items():
            # Skip Ollama if not preferring local
            if provider_type == AIProviderType.OLLAMA and not prefer_local:
                continue

            # Check capabilities
            if required_capabilities:
                model = provider.get_model_info(provider.default_model)
                if not model or not all(cap in model.capabilities for cap in required_capabilities):
                    continue

            # Check cost
            if max_cost_per_million:
                model = provider.get_model_info(provider.default_model)
                if model and (model.input_cost_per_million > max_cost_per_million or
                              model.output_cost_per_million > max_cost_per_million):
                    continue

            # Check circuit breaker
            if not provider.circuit_breaker.can_execute():
                continue

            candidates.append((provider_type, provider))

        if not candidates:
            return None

        # Sort by preference: local first if requested, then by cost
        if prefer_local:
            candidates.sort(key=lambda x: (x[0] != AIProviderType.OLLAMA, x[1].get_model_info(x[1].default_model).input_cost_per_million))
        else:
            candidates.sort(key=lambda x: x[1].get_model_info(x[1].default_model).input_cost_per_million)

        return candidates[0][1]


# Initialize on import
ProviderFactory.initialize()


# ============================================================
# PROVIDER SERVICE (Database Integration)
# ============================================================

class ProviderService:
    """AI Provider management service with database integration."""

    def __init__(self, session: AsyncSession, workspace_id: UUID | None = None):
        self.session = session
        self.workspace_id = workspace_id
        self._llm_cache: dict[str, BaseChatModel] = {}

    # ============================================================
    # PROVIDER CRUD
    # ============================================================

    async def create_provider(
        self, user: "User", provider_in: AIProviderCreate
    ) -> AIProvider:
        """Create AI provider configuration."""
        encrypted_key = encryption_service.encrypt(provider_in.api_key)

        provider = AIProvider(
            workspace_id=provider_in.workspace_id,
            created_by_id=user.id,
            name=provider_in.name,
            provider_type=provider_in.provider_type,
            description=provider_in.description,
            api_key_encrypted=encrypted_key,
            base_url=provider_in.base_url,
            organization_id=provider_in.organization_id,
            default_model=provider_in.default_model,
            models=provider_in.models or [],
            settings=provider_in.settings or {},
            is_default=provider_in.is_default,
        )

        if provider_in.is_default:
            await self._unset_default_providers(provider_in.workspace_id)

        self.session.add(provider)
        await self.session.commit()
        await self.session.refresh(provider)

        return provider

    async def list_providers(
        self,
        pagination,
        provider_type: str | None = None,
        status: str | None = None,
    ) -> tuple[list[AIProvider], int]:
        """List AI providers."""
        if not self.workspace_id:
            raise ValueError("Workspace ID required")

        query = select(AIProvider).where(AIProvider.workspace_id == self.workspace_id)

        if provider_type:
            query = query.where(AIProvider.provider_type == provider_type)
        if status:
            query = query.where(AIProvider.status == status)

        count_result = await self.session.execute(
            select(func.count()).select_from(query.subquery())
        )
        count = count_result.scalar_one()

        query = query.order_by(AIProvider.created_at.desc())
        query = query.offset(pagination.offset).limit(pagination.limit)
        result = await self.session.execute(query)
        providers = list(result.scalars().all())

        return providers, count

    async def get_provider(self, provider_id: UUID) -> AIProvider | None:
        """Get AI provider by ID."""
        result = await self.session.execute(
            select(AIProvider).where(AIProvider.id == provider_id)
        )
        return result.scalar_one_or_none()

    async def get_default_provider(self) -> AIProvider | None:
        """Get default AI provider for workspace."""
        if not self.workspace_id:
            return None

        result = await self.session.execute(
            select(AIProvider)
            .where(AIProvider.workspace_id == self.workspace_id)
            .where(AIProvider.is_default == True)
            .where(AIProvider.status == AIProviderStatus.ACTIVE)
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def update_provider(
        self, provider_id: UUID, provider_in: AIProviderUpdate
    ) -> AIProvider | None:
        """Update AI provider."""
        provider = await self.get_provider(provider_id)
        if not provider:
            return None

        update_data = provider_in.model_dump(exclude_unset=True)

        if "api_key" in update_data:
            provider.api_key_encrypted = encryption_service.encrypt(update_data.pop("api_key"))

        if "is_default" in update_data and update_data["is_default"]:
            await self._unset_default_providers(provider.workspace_id)

        for field, value in update_data.items():
            setattr(provider, field, value)

        self.session.add(provider)
        await self.session.commit()
        await self.session.refresh(provider)

        self._clear_cache(provider_id)

        return provider

    async def delete_provider(self, provider_id: UUID) -> None:
        """Delete AI provider."""
        provider = await self.get_provider(provider_id)
        if not provider:
            raise NotFoundError("AIProvider", provider_id)

        await self.session.delete(provider)
        await self.session.commit()

        self._clear_cache(provider_id)

    async def set_default_provider(self, provider_id: UUID) -> AIProvider | None:
        """Set provider as default."""
        provider = await self.get_provider(provider_id)
        if not provider:
            return None

        await self._unset_default_providers(provider.workspace_id)

        provider.is_default = True
        self.session.add(provider)
        await self.session.commit()
        await self.session.refresh(provider)

        return provider

    async def _unset_default_providers(self, workspace_id: UUID) -> None:
        """Unset all default providers for workspace."""
        result = await self.session.execute(
            select(AIProvider).where(
                AIProvider.workspace_id == workspace_id,
                AIProvider.is_default == True,
            )
        )
        for provider in result.scalars().all():
            provider.is_default = False
            self.session.add(provider)

        await self.session.commit()

    # ============================================================
    # LLM INSTANTIATION
    # ============================================================

    async def get_llm(
        self,
        provider: AIProvider,
        model: str | None = None,
        streaming: bool = False,
    ) -> BaseChatModel:
        """Get LangChain LLM instance for provider."""
        cache_key = f"{provider.id}:{model or provider.default_model}:{streaming}"

        if cache_key in self._llm_cache:
            return self._llm_cache[cache_key]

        model_name = model or provider.default_model
        if not model_name:
            raise AIProviderError("No model specified")

        api_key = encryption_service.decrypt(provider.api_key_encrypted)

        provider_impl = ProviderFactory.get_provider(provider.provider_type)
        llm = await provider_impl.create_llm(
            model_name,
            api_key,
            provider.base_url,
            provider.organization_id,
            provider.settings,
            streaming,
        )

        self._llm_cache[cache_key] = llm
        return llm

    def _clear_cache(self, provider_id: UUID) -> None:
        """Clear LLM cache for provider."""
        keys_to_remove = [k for k in self._llm_cache if k.startswith(str(provider_id))]
        for key in keys_to_remove:
            del self._llm_cache[key]

    # ============================================================
    # PROVIDER TESTING & HEALTH
    # ============================================================

    async def test_provider(self, provider_id: UUID, model: str | None = None) -> dict:
        """Test provider connection."""
        provider = await self.get_provider(provider_id)
        if not provider:
            raise NotFoundError("AIProvider", provider_id)

        provider_impl = ProviderFactory.get_provider(provider.provider_type)
        api_key = encryption_service.decrypt(provider.api_key_encrypted)
        test_model = model or provider.default_model

        try:
            start_time = time.time()
            healthy = await provider_impl.health_check(api_key, provider.base_url, test_model)
            latency_ms = int((time.time() - start_time) * 1000)

            if healthy:
                provider.last_health_check = datetime.now(UTC)
                provider.health_check_error = None
                provider.consecutive_failures = 0
                provider.status = AIProviderStatus.ACTIVE
                self.session.add(provider)
                await self.session.commit()

                return {
                    "success": True,
                    "model": test_model,
                    "latency_ms": latency_ms,
                    "provider": provider.provider_type.value,
                }
            else:
                raise Exception("Health check returned false")

        except Exception as e:
            provider.last_health_check = datetime.now(UTC)
            provider.health_check_error = str(e)
            provider.consecutive_failures += 1
            if provider.consecutive_failures >= 3:
                provider.status = AIProviderStatus.ERROR
            self.session.add(provider)
            await self.session.commit()

            return {
                "success": False,
                "error": str(e),
                "provider": provider.provider_type.value,
            }

    async def list_models(self, provider_id: UUID) -> list[dict]:
        """List available models for provider."""
        provider = await self.get_provider(provider_id)
        if not provider:
            raise NotFoundError("AIProvider", provider_id)

        if provider.models:
            return [
                {"id": model, "name": model, "provider": provider.provider_type.value}
                for model in provider.models
            ]

        provider_impl = ProviderFactory.get_provider(provider.provider_type)
        api_key = encryption_service.decrypt(provider.api_key_encrypted)
        models = await provider_impl.list_models(api_key, provider.base_url)

        return [
            {"id": m.id, "name": m.name, "provider": provider.provider_type.value}
            for m in models
        ]

    async def sync_models(self, provider_id: UUID) -> dict:
        """Sync models from provider API."""
        provider = await self.get_provider(provider_id)
        if not provider:
            raise NotFoundError("AIProvider", provider_id)

        provider_impl = ProviderFactory.get_provider(provider.provider_type)
        api_key = encryption_service.decrypt(provider.api_key_encrypted)
        models = await provider_impl.list_models(api_key, provider.base_url)

        provider.models = [m.id for m in models]
        self.session.add(provider)
        await self.session.commit()

        return {"synced": len(models), "models": [{"id": m.id, "name": m.name} for m in models]}

    # ============================================================
    # HEALTH & STATS
    # ============================================================

    async def get_provider_health(self, provider_id: UUID) -> dict:
        """Get provider health status."""
        provider = await self.get_provider(provider_id)
        if not provider:
            raise NotFoundError("AIProvider", provider_id)

        provider_impl = ProviderFactory.get_provider(provider.provider_type)

        return {
            "status": provider.status.value,
            "last_health_check": provider.last_health_check,
            "health_check_error": provider.health_check_error,
            "consecutive_failures": provider.consecutive_failures,
            "total_requests": provider.total_requests,
            "total_tokens": provider.total_tokens,
            "total_cost_usd": provider.total_cost_usd,
            "last_used_at": provider.last_used_at,
            "circuit_breaker_state": provider_impl.circuit_breaker.state.value,
            "circuit_breaker_failures": provider_impl.circuit_breaker.failure_count,
        }

    async def get_provider_usage(self, provider_id: UUID, days: int) -> dict:
        """Get provider usage statistics."""
        from datetime import datetime, timedelta
        from app.models import UsageRecord, UsageType

        start_date = datetime.now(UTC) - timedelta(days=days)

        result = await self.session.execute(
            select(
                UsageRecord.usage_type,
                func.sum(UsageRecord.total_tokens).label("total_tokens"),
                func.sum(UsageRecord.cost_usd).label("total_cost"),
                func.count(UsageRecord.id).label("request_count"),
            )
            .where(
                UsageRecord.ai_provider_id == provider_id,
                UsageRecord.created_at >= start_date,
            )
            .group_by(UsageRecord.usage_type)
        )

        usage_by_type = {}
        for row in result.mappings().all():
            usage_by_type[row["usage_type"]] = {
                "tokens": row["total_tokens"] or 0,
                "cost": float(row["total_cost"] or 0),
                "requests": row["request_count"] or 0,
            }

        return {
            "provider_id": str(provider_id),
            "period_days": days,
            "usage_by_type": usage_by_type,
        }

    # ============================================================
    # GLOBAL MODEL CATALOG
    # ============================================================

    async def list_catalog_models(
        self,
        pagination,
        provider_type: str | None = None,
        capability: str | None = None,
        deprecated: bool = False,
    ) -> list[AIModel]:
        """List models from global catalog."""
        query = select(AIModel)

        if not deprecated:
            query = query.where(AIModel.is_deprecated == False)

        if provider_type:
            query = query.where(AIModel.provider_type == provider_type)

        if capability:
            query = query.where(AIModel.capabilities.contains([capability]))

        query = query.order_by(AIModel.provider_type, AIModel.model_id)
        query = query.offset(pagination.offset).limit(pagination.limit)

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def get_catalog_model(self, model_id: str) -> AIModel | None:
        """Get model from catalog."""
        result = await self.session.execute(
            select(AIModel).where(AIModel.model_id == model_id)
        )
        return result.scalar_one_or_none()


# Import at bottom
from app.models import User