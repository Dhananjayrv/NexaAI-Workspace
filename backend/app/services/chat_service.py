"""
Enhanced Chat service for NexaAI Workspace.

Integrates Repo A's ChatService patterns with:
- Multi-provider AI support with fallback
- LangChain graph for multi-step reasoning
- Tool calling (web search, file ops, code execution, RAG)
- Conversation context management (windowing, summarization)
- Streaming with proper chunk handling
- Conversation branching support
"""
import json
import time
import uuid
from datetime import UTC, datetime
from typing import AsyncGenerator, Optional
from uuid import UUID

from langchain_core.messages import (
    HumanMessage, SystemMessage, AIMessage, ToolMessage, BaseMessage
)
from langchain_core.callbacks import AsyncCallbackHandler
from langchain_core.tools import BaseTool, tool
from langchain_core.runnables import RunnableConfig
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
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
    ConversationCreate,
    Message,
    MessageRole,
    MessageStatus,
    MessageType,
    AIProvider,
    Workspace,
    User,
)
from app.services.provider_service import ProviderService, ProviderFactory, ProviderCapability
from app.services.rag_service import RAGService
from app.services.moderation_service import ModerationService
from app.services.graph_service import GraphService, GraphState


class StreamCallbackHandler(AsyncCallbackHandler):
    """Callback handler for streaming LLM responses."""

    def __init__(self):
        self.tokens: list[str] = []
        self.finished = False
        self.tool_calls: list[dict] = []

    async def on_llm_new_token(self, token: str, **kwargs) -> None:
        self.tokens.append(token)

    async def on_llm_end(self, response, **kwargs) -> None:
        self.finished = True
        # Extract tool calls if present
        if hasattr(response, "tool_calls") and response.tool_calls:
            self.tool_calls = response.tool_calls

    async def on_llm_error(self, error, **kwargs) -> None:
        self.finished = True
        raise error

    async def on_tool_start(self, serialized, input_str, **kwargs) -> None:
        pass

    async def on_tool_end(self, output, **kwargs) -> None:
        pass


class ChatService:
    """Enhanced chat service with streaming, tools, and graph-based reasoning."""

    def __init__(
        self,
        session: AsyncSession,
        workspace_id: UUID,
        user_id: UUID,
    ):
        self.session = session
        self.workspace_id = workspace_id
        self.user_id = user_id
        self.provider_service = ProviderService(session, workspace_id)
        self.rag_service = RAGService(session, workspace_id)
        self.moderation_service = ModerationService()
        self.graph_service = GraphService(session, workspace_id, user_id)

        # Initialize tools
        self._tools = self._initialize_tools()

    def _initialize_tools(self) -> dict[str, BaseTool]:
        """Initialize available tools."""
        tools = {}

        @tool
        async def web_search(query: str, max_results: int = 5) -> str:
            """Search the web for current information."""
            # In production, integrate with search API (SerpAPI, Brave, etc.)
            return f"Web search results for: {query} (placeholder)"

        @tool
        async def read_file(file_path: str) -> str:
            """Read a file from the workspace."""
            # In production, implement file reading with proper permissions
            return f"File content for: {file_path} (placeholder)"

        @tool
        async def write_file(file_path: str, content: str) -> str:
            """Write content to a file in the workspace."""
            # In production, implement file writing with proper permissions
            return f"Written to: {file_path} (placeholder)"

        @tool
        async def execute_code(code: str, language: str = "python") -> str:
            """Execute code in a sandboxed environment."""
            # In production, use secure sandbox (e.g., E2B, Daytona)
            return f"Code execution result for {language} (placeholder)"

        @tool
        async def rag_query(query: str, top_k: int = 5) -> str:
            """Query the RAG system for relevant documents."""
            results = await self.rag_service.query(query=query, top_k=top_k)
            if not results:
                return "No relevant documents found."
            return "\n\n".join([
                f"[{i+1}] {r['content'][:500]} (Source: {r.get('document_title', 'Unknown')})"
                for i, r in enumerate(results)
            ])

        tools = {
            "web_search": web_search,
            "read_file": read_file,
            "write_file": write_file,
            "execute_code": execute_code,
            "rag_query": rag_query,
        }

        return tools

    # ============================================================
    # CONVERSATION MANAGEMENT
    # ============================================================

    async def create_conversation(
        self, user: User, conversation_in: ConversationCreate
    ) -> Conversation:
        """Create a new conversation."""
        conversation = Conversation(
            workspace_id=conversation_in.workspace_id,
            project_id=conversation_in.project_id,
            user_id=user.id,
            ai_provider_id=conversation_in.ai_provider_id,
            title=conversation_in.title,
            mode=conversation_in.mode,
            system_prompt=conversation_in.system_prompt,
            temperature=conversation_in.temperature,
            max_tokens=conversation_in.max_tokens,
            top_p=conversation_in.top_p,
            settings={},
        )

        self.session.add(conversation)
        await self.session.commit()
        await self.session.refresh(conversation)

        return conversation

    async def get_conversation(self, conversation_id: UUID) -> Conversation | None:
        """Get conversation by ID."""
        result = await self.session.execute(
            select(Conversation).where(Conversation.id == conversation_id)
        )
        return result.scalar_one_or_none()

    # ... (other conversation management methods from existing code)

    # ============================================================
    # BRANCHING
    # ============================================================

    async def branch_conversation(
        self,
        workspace: Workspace,
        conversation_id: UUID,
        user: User,
        branch_from_message_id: UUID,
        title: str | None = None,
    ) -> Conversation | None:
        """Create a branched conversation from a message."""
        parent_conversation = await self.get_conversation(conversation_id)
        if not parent_conversation or parent_conversation.workspace_id != workspace.id:
            return None

        result = await self.session.execute(
            select(Message).where(Message.id == branch_from_message_id)
        )
        branch_message = result.scalar_one_or_none()
        if not branch_message:
            return None

        new_conversation = Conversation(
            workspace_id=workspace.id,
            project_id=parent_conversation.project_id,
            user_id=user.id,
            ai_provider_id=parent_conversation.ai_provider_id,
            title=title or f"Branch from {parent_conversation.title}",
            mode=parent_conversation.mode,
            system_prompt=parent_conversation.system_prompt,
            temperature=parent_conversation.temperature,
            max_tokens=parent_conversation.max_tokens,
            top_p=parent_conversation.top_p,
            parent_conversation_id=conversation_id,
            branch_from_message_id=branch_from_message_id,
            branch_depth=parent_conversation.branch_depth + 1,
            settings=parent_conversation.settings.copy(),
        )

        self.session.add(new_conversation)
        await self.session.flush()

        # Copy messages up to branch point
        messages_result = await self.session.execute(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .where(Message.created_at <= branch_message.created_at)
            .order_by(Message.created_at)
        )
        messages = messages_result.scalars().all()

        for msg in messages:
            new_msg = Message(
                conversation_id=new_conversation.id,
                user_id=msg.user_id,
                role=msg.role,
                content=msg.content,
                status=MessageStatus.COMPLETED,
                message_type=msg.message_type,
                metadata=msg.metadata.copy(),
                citations=msg.citations.copy(),
                tool_calls=msg.tool_calls.copy(),
                prompt_tokens=msg.prompt_tokens,
                completion_tokens=msg.completion_tokens,
                total_tokens=msg.total_tokens,
                cost_usd=msg.cost_usd,
                model_name=msg.model_name,
                model_provider=msg.model_provider,
            )
            self.session.add(new_msg)

        new_conversation.message_count = len(messages)
        self.session.add(new_conversation)

        await self.session.commit()
        await self.session.refresh(new_conversation)

        return new_conversation

    # ============================================================
    # CHAT COMPLETION WITH TOOLS & GRAPH
    # ============================================================

    async def generate_completion(
        self,
        conversation: Conversation,
        provider: AIProvider,
        user_message: str,
        model: str,
        temperature: float | None = None,
        max_tokens: int | None = None,
        top_p: float | None = None,
        use_rag: bool = False,
        rag_top_k: int | None = None,
        system_prompt: str | None = None,
        stream: bool = False,
        metadata: dict | None = None,
        use_graph: bool = False,
        tools: list[str] | None = None,
    ) -> dict:
        """Generate chat completion with optional tool calling and graph reasoning."""
        start_time = time.time()

        # Content moderation
        moderation_result = await self.moderation_service.moderate(user_message)
        if moderation_result.get("flagged"):
            raise AIContentFilteredError("Message flagged by content moderation")

        # Use graph for complex reasoning if requested
        if use_graph:
            return await self._generate_with_graph(
                conversation=conversation,
                provider=provider,
                user_message=user_message,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                top_p=top_p,
                use_rag=use_rag,
                rag_top_k=rag_top_k,
                system_prompt=system_prompt,
                tools=tools,
                metadata=metadata,
            )

        # Build message history
        messages = await self._build_langchain_messages(conversation, user_message, system_prompt)

        # RAG retrieval
        citations = []
        if use_rag:
            rag_results = await self.rag_service.query(
                query=user_message,
                top_k=rag_top_k or settings.RAG_TOP_K,
            )
            citations = rag_results
            if citations:
                context = self._format_citations_for_context(citations)
                messages.insert(-1, HumanMessage(content=f"Context:\n{context}"))

        # Get LLM from provider
        llm = await self.provider_service.get_llm(provider, model)

        # Configure LLM
        llm.temperature = temperature or conversation.temperature
        llm.max_tokens = max_tokens or conversation.max_tokens
        llm.top_p = top_p or conversation.top_p

        # Bind tools if requested
        if tools:
            selected_tools = [self._tools[t] for t in tools if t in self._tools]
            if selected_tools:
                llm = llm.bind_tools(selected_tools)

        try:
            # Generate response
            response = await llm.ainvoke(messages)
            content = response.content if hasattr(response, "content") else str(response)

            # Handle tool calls
            tool_calls = []
            if hasattr(response, "tool_calls") and response.tool_calls:
                tool_calls = response.tool_calls
                # Execute tools and get results
                tool_results = await self._execute_tool_calls(tool_calls)
                # Could do a second pass with tool results here

            # Extract token usage
            prompt_tokens = 0
            completion_tokens = 0
            total_tokens = 0

            if hasattr(response, "usage_metadata"):
                usage = response.usage_metadata
                prompt_tokens = usage.get("input_tokens", 0)
                completion_tokens = usage.get("output_tokens", 0)
                total_tokens = usage.get("total_tokens", 0)

            # Calculate cost
            cost_usd = self._calculate_cost(provider, model, prompt_tokens, completion_tokens)

            # Save user message
            user_msg = Message(
                conversation_id=conversation.id,
                user_id=self.user_id,
                role=MessageRole.USER,
                content=user_message,
                status=MessageStatus.COMPLETED,
                metadata=metadata or {},
            )
            self.session.add(user_msg)

            # Save assistant message
            assistant_msg = Message(
                conversation_id=conversation.id,
                user_id=self.user_id,
                role=MessageRole.ASSISTANT,
                content=content,
                status=MessageStatus.COMPLETED,
                message_type=MessageType.TEXT,
                metadata={"model": model, "provider": provider.provider_type.value},
                citations=citations,
                tool_calls=tool_calls,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                cost_usd=cost_usd,
                model_name=model,
                model_provider=provider.provider_type.value,
                generation_time_ms=int((time.time() - start_time) * 1000),
            )
            self.session.add(assistant_msg)

            # Update conversation stats
            conversation.message_count += 2
            conversation.total_tokens_used += total_tokens
            conversation.total_cost_usd += cost_usd
            conversation.last_message_at = datetime.now(UTC)
            conversation.last_message_preview = content[:200]
            self.session.add(conversation)

            await self.session.commit()

            return {
                "message_id": assistant_msg.id,
                "content": content,
                "model": model,
                "provider": provider.provider_type.value,
                "tokens_used": total_tokens,
                "cost_usd": cost_usd,
                "citations": citations,
                "tool_calls": tool_calls,
                "metadata": {"generation_time_ms": assistant_msg.generation_time_ms},
            }

        except Exception as e:
            error_msg = str(e)
            if "rate limit" in error_msg.lower():
                raise AIProviderRateLimitedError(
                    message="Rate limit exceeded", provider=provider.provider_type.value
                )
            elif "content filter" in error_msg.lower() or "safety" in error_msg.lower():
                raise AIContentFilteredError("Content filtered by provider")
            raise AIProviderError(f"Generation failed: {error_msg}", provider=provider.provider_type.value)

    async def _generate_with_graph(
        self,
        conversation: Conversation,
        provider: AIProvider,
        user_message: str,
        model: str,
        temperature: float | None,
        max_tokens: int | None,
        top_p: float | None,
        use_rag: bool,
        rag_top_k: int | None,
        system_prompt: str | None,
        tools: list[str] | None,
        metadata: dict | None,
    ) -> dict:
        """Generate completion using LangChain graph for multi-step reasoning."""
        # Get provider instance for model info
        provider_impl = ProviderFactory.get_provider(provider.provider_type)

        # Build graph state
        state = GraphState(
            conversation_id=conversation.id,
            user_message=user_message,
            model=model,
            provider=provider.provider_type,
            temperature=temperature or conversation.temperature,
            max_tokens=max_tokens or conversation.max_tokens,
            top_p=top_p or conversation.top_p,
            system_prompt=system_prompt or conversation.system_prompt,
            use_rag=use_rag,
            rag_top_k=rag_top_k or settings.RAG_TOP_K,
            tools=tools or [],
            metadata=metadata or {},
        )

        # Execute graph
        result = await self.graph_service.execute(state)

        # Save messages
        user_msg = Message(
            conversation_id=conversation.id,
            user_id=self.user_id,
            role=MessageRole.USER,
            content=user_message,
            status=MessageStatus.COMPLETED,
            metadata=metadata or {},
        )
        self.session.add(user_msg)

        assistant_msg = Message(
            conversation_id=conversation.id,
            user_id=self.user_id,
            role=MessageRole.ASSISTANT,
            content=result.content,
            status=MessageStatus.COMPLETED,
            message_type=MessageType.TEXT,
            metadata={"model": model, "provider": provider.provider_type.value, "graph_steps": result.steps},
            citations=result.citations,
            tool_calls=result.tool_calls,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            total_tokens=result.total_tokens,
            cost_usd=result.cost_usd,
            model_name=model,
            model_provider=provider.provider_type.value,
            generation_time_ms=int((time.time() - start_time) * 1000),
        )
        self.session.add(assistant_msg)

        # Update conversation
        conversation.message_count += 2
        conversation.total_tokens_used += result.total_tokens
        conversation.total_cost_usd += result.cost_usd
        conversation.last_message_at = datetime.now(UTC)
        conversation.last_message_preview = result.content[:200]
        self.session.add(conversation)

        await self.session.commit()

        return {
            "message_id": assistant_msg.id,
            "content": result.content,
            "model": model,
            "provider": provider.provider_type.value,
            "tokens_used": result.total_tokens,
            "cost_usd": result.cost_usd,
            "citations": result.citations,
            "tool_calls": result.tool_calls,
            "metadata": {"graph_steps": result.steps, "generation_time_ms": assistant_msg.generation_time_ms},
        }

    # ============================================================
    # STREAMING CHAT COMPLETION
    # ============================================================

    async def stream_completion(
        self,
        conversation: Conversation,
        provider: AIProvider,
        user_message: str,
        model: str,
        temperature: float | None = None,
        max_tokens: int | None = None,
        top_p: float | None = None,
        use_rag: bool = False,
        rag_top_k: int | None = None,
        system_prompt: str | None = None,
        metadata: dict | None = None,
        tools: list[str] | None = None,
    ) -> AsyncGenerator[dict, None]:
        """Stream chat completion via SSE with tool call support."""
        start_time = time.time()

        # Content moderation
        moderation_result = await self.moderation_service.moderate(user_message)
        if moderation_result.get("flagged"):
            yield {
                "type": "error",
                "error": "Message flagged by content moderation",
            }
            return

        # Build message history
        messages = await self._build_langchain_messages(conversation, user_message, system_prompt)

        # RAG retrieval
        citations = []
        if use_rag:
            rag_results = await self.rag_service.query(
                query=user_message,
                top_k=rag_top_k or settings.RAG_TOP_K,
            )
            citations = rag_results
            if citations:
                context = self._format_citations_for_context(citations)
                messages.insert(-1, HumanMessage(content=f"Context:\n{context}"))
                # Yield citations
                yield {
                    "type": "citations",
                    "citations": citations,
                }

        # Get LLM from provider
        llm = await self.provider_service.get_llm(provider, model, streaming=True)

        # Configure LLM
        llm.temperature = temperature or conversation.temperature
        llm.max_tokens = max_tokens or conversation.max_tokens
        llm.top_p = top_p or conversation.top_p

        # Bind tools if requested
        if tools:
            selected_tools = [self._tools[t] for t in tools if t in self._tools]
            if selected_tools:
                llm = llm.bind_tools(selected_tools)

        # Save user message
        user_msg = Message(
            conversation_id=conversation.id,
            user_id=self.user_id,
            role=MessageRole.USER,
            content=user_message,
            status=MessageStatus.COMPLETED,
            metadata=metadata or {},
        )
        self.session.add(user_msg)
        await self.session.commit()

        # Create assistant message placeholder
        assistant_msg = Message(
            conversation_id=conversation.id,
            user_id=self.user_id,
            role=MessageRole.ASSISTANT,
            content="",
            status=MessageStatus.STREAMING,
            message_type=MessageType.TEXT,
            metadata={"model": model, "provider": provider.provider_type.value},
            citations=citations,
        )
        self.session.add(assistant_msg)
        await self.session.commit()

        full_content = ""
        prompt_tokens = 0
        completion_tokens = 0
        tool_calls = []

        try:
            # Stream response
            async for chunk in llm.astream(messages):
                content = chunk.content if hasattr(chunk, "content") else str(chunk)
                if content:
                    full_content += content
                    yield {
                        "type": "content",
                        "content": content,
                        "message_id": assistant_msg.id,
                    }

                    # Update message in DB periodically
                    assistant_msg.content = full_content
                    self.session.add(assistant_msg)

                # Check for tool calls in chunk
                if hasattr(chunk, "tool_calls") and chunk.tool_calls:
                    tool_calls.extend(chunk.tool_calls)
                    yield {
                        "type": "tool_calls",
                        "tool_calls": chunk.tool_calls,
                    }

            # Execute tool calls if any
            if tool_calls:
                tool_results = await self._execute_tool_calls(tool_calls)
                yield {
                    "type": "tool_results",
                    "tool_results": tool_results,
                }
                # Could continue streaming with tool results here

            # Finalize
            generation_time = int((time.time() - start_time) * 1000)

            # Update message
            assistant_msg.content = full_content
            assistant_msg.status = MessageStatus.COMPLETED
            assistant_msg.prompt_tokens = prompt_tokens
            assistant_msg.completion_tokens = completion_tokens
            assistant_msg.total_tokens = prompt_tokens + completion_tokens
            assistant_msg.cost_usd = self._calculate_cost(
                provider, model, prompt_tokens, completion_tokens
            )
            assistant_msg.model_name = model
            assistant_msg.model_provider = provider.provider_type.value
            assistant_msg.generation_time_ms = generation_time
            assistant_msg.tool_calls = tool_calls
            self.session.add(assistant_msg)

            # Update conversation
            conversation.message_count += 2
            conversation.total_tokens_used += assistant_msg.total_tokens
            conversation.total_cost_usd += assistant_msg.cost_usd
            conversation.last_message_at = datetime.now(UTC)
            conversation.last_message_preview = full_content[:200]
            self.session.add(conversation)

            await self.session.commit()

            # Yield final chunk
            yield {
                "type": "done",
                "message_id": assistant_msg.id,
                "metadata": {
                    "tokens_used": assistant_msg.total_tokens,
                    "cost_usd": assistant_msg.cost_usd,
                    "generation_time_ms": generation_time,
                    "tool_calls": tool_calls,
                },
            }

        except Exception as e:
            assistant_msg.status = MessageStatus.FAILED
            self.session.add(assistant_msg)
            await self.session.commit()

            error_msg = str(e)
            if "rate limit" in error_msg.lower():
                yield {"type": "error", "error": "Rate limit exceeded"}
            elif "content filter" in error_msg.lower() or "safety" in error_msg.lower():
                yield {"type": "error", "error": "Content filtered by provider"}
            else:
                yield {"type": "error", "error": f"Generation failed: {error_msg}"}

    # ============================================================
    # TOOL EXECUTION
    # ============================================================

    async def _execute_tool_calls(self, tool_calls: list[dict]) -> list[dict]:
        """Execute tool calls and return results."""
        results = []
        for tc in tool_calls:
            tool_name = tc.get("name")
            tool_args = tc.get("args", {})
            tool_id = tc.get("id")

            if tool_name in self._tools:
                try:
                    tool = self._tools[tool_name]
                    result = await tool.ainvoke(tool_args)
                    results.append({
                        "tool_call_id": tool_id,
                        "name": tool_name,
                        "result": result,
                        "error": None,
                    })
                except Exception as e:
                    results.append({
                        "tool_call_id": tool_id,
                        "name": tool_name,
                        "result": None,
                        "error": str(e),
                    })
            else:
                results.append({
                    "tool_call_id": tool_id,
                    "name": tool_name,
                    "result": None,
                    "error": f"Unknown tool: {tool_name}",
                })
        return results

    # ============================================================
    # HELPER METHODS
    # ============================================================

    async def _build_langchain_messages(
        self,
        conversation: Conversation,
        user_message: str,
        system_prompt: str | None = None,
    ) -> list[BaseMessage]:
        """Build LangChain message list from conversation history."""
        messages = []

        # System prompt
        sys_prompt = system_prompt or conversation.system_prompt
        if sys_prompt:
            messages.append(SystemMessage(content=sys_prompt))

        # Get recent messages with context windowing
        # Use summarization for older messages if needed
        recent_messages = await self._get_windowed_messages(conversation.id)

        for msg in recent_messages:
            if msg.role == MessageRole.USER:
                messages.append(HumanMessage(content=msg.content))
            elif msg.role == MessageRole.ASSISTANT:
                messages.append(AIMessage(content=msg.content))
            elif msg.role == MessageRole.SYSTEM:
                messages.append(SystemMessage(content=msg.content))

        # Current user message
        messages.append(HumanMessage(content=user_message))

        return messages

    async def _get_windowed_messages(
        self, conversation_id: UUID, max_tokens: int = 8000
    ) -> list[Message]:
        """Get messages with context windowing and optional summarization."""
        # Get recent messages first (last 20)
        result = await self.session.execute(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .where(Message.status == MessageStatus.COMPLETED)
            .order_by(Message.created_at.desc())
            .limit(20)
        )
        recent = list(result.scalars().all())
        recent.reverse()

        # Estimate tokens
        total_tokens = sum(m.total_tokens or (len(m.content) // 4) for m in recent)

        if total_tokens <= max_tokens:
            return recent

        # Need summarization for older messages
        # For now, just return recent messages
        # TODO: Implement conversation summarization
        return recent

    def _format_citations_for_context(self, citations: list[dict]) -> str:
        """Format citations for LLM context."""
        parts = []
        for i, cit in enumerate(citations, 1):
            parts.append(f"[{i}] {cit.get('content', '')[:500]} (Source: {cit.get('document_title', 'Unknown')})")
        return "\n\n".join(parts)

    def _calculate_cost(
        self, provider: AIProvider, model: str, prompt_tokens: int, completion_tokens: int
    ) -> float:
        """Calculate cost based on provider pricing."""
        model_costs = provider.model_costs.get(model, {})
        input_cost = model_costs.get("input", provider.default_input_cost_per_million)
        output_cost = model_costs.get("output", provider.default_output_cost_per_million)

        cost = (prompt_tokens / 1_000_000) * input_cost + (completion_tokens / 1_000_000) * output_cost
        return round(cost, 6)

    async def regenerate_message(
        self, message_id: UUID, model: str | None = None, temperature: float | None = None
    ) -> Message | None:
        """Regenerate an assistant message."""
        message = await self.session.get(Message, message_id)
        if not message or message.role != MessageRole.ASSISTANT:
            return None

        conversation = await self.get_conversation(message.conversation_id)
        if not conversation:
            return None

        provider = await self.provider_service.get_provider(conversation.ai_provider_id)
        if not provider:
            provider = await self.provider_service.get_default_provider()

        if not provider:
            raise AIProviderError("No AI provider available")

        # Get previous messages for context
        messages = await self._get_conversation_messages(conversation.id, before=message.created_at)

        # Find user message that prompted this response
        user_message = None
        for msg in reversed(messages):
            if msg.role == MessageRole.USER:
                user_message = msg
                break

        if not user_message:
            return None

        # Regenerate
        result = await self.generate_completion(
            conversation=conversation,
            provider=provider,
            user_message=user_message.content,
            model=model or conversation.ai_provider.default_model,
            temperature=temperature,
            stream=False,
        )

        # Update original message
        message.content = result["content"]
        message.status = MessageStatus.COMPLETED
        message.metadata = result.get("metadata", {})
        message.citations = result.get("citations", [])
        message.tool_calls = result.get("tool_calls", [])
        message.prompt_tokens = result.get("prompt_tokens", 0)
        message.completion_tokens = result.get("completion_tokens", 0)
        message.total_tokens = result.get("total_tokens", 0)
        message.cost_usd = result.get("cost_usd", 0)
        message.model_name = result.get("model")
        message.model_provider = result.get("provider")
        message.is_edited = True
        message.edit_version += 1

        self.session.add(message)
        await self.session.commit()
        await self.session.refresh(message)

        return message

    async def _get_conversation_messages(
        self, conversation_id: UUID, before: datetime | None = None
    ) -> list[Message]:
        """Get conversation messages for context."""
        query = select(Message).where(Message.conversation_id == conversation_id)
        if before:
            query = query.where(Message.created_at < before)
        query = query.order_by(Message.created_at)
        result = await self.session.execute(query)
        return list(result.scalars().all())