"""
LangChain Graph service for NexaAI Workspace.

Provides state graph for multi-turn conversations with:
- Tool nodes: web search, file read, code execution, RAG retrieval
- Memory: conversation buffer, summary memory
- Streaming with proper async generators
- Multi-step reasoning workflows
"""
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, AsyncGenerator, Callable, Awaitable
from uuid import UUID

from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, ToolMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from langgraph.checkpoint.memory import MemorySaver
from typing_extensions import Annotated, TypedDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.services.provider_service import ProviderFactory, ProviderCapability, AIProviderType
from app.services.rag_service import RAGService
from app.services.chat_service import ChatService

if TYPE_CHECKING:
    from app.models import Conversation, Message, AIProvider
    from app.services.provider_service import AIProviderBase, ModelInfo


# ============================================================
# GRAPH STATE
# ============================================================

class GraphState(TypedDict):
    """State for the conversation graph."""

    # Conversation context
    conversation_id: UUID
    user_message: str
    model: str
    provider: AIProviderType
    temperature: float
    max_tokens: int
    top_p: float
    system_prompt: str | None
    use_rag: bool
    rag_top_k: int
    tools: list[str]
    metadata: dict[str, Any]

    # Execution state
    messages: Annotated[list[BaseMessage], add_messages]
    current_step: str
    steps: list[dict]  # Track reasoning steps
    citations: list[dict]
    tool_calls: list[dict]
    tool_results: list[dict]

    # Token tracking
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cost_usd: float

    # Final output
    content: str
    finish_reason: str | None

    # Error handling
    error: str | None
    retry_count: int


@dataclass
class GraphResult:
    """Result of graph execution."""

    content: str
    citations: list[dict]
    tool_calls: list[dict]
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cost_usd: float
    steps: list[dict]
    finish_reason: str | None = "stop"


# ============================================================
# GRAPH SERVICE
# ============================================================

class GraphService:
    """LangGraph-based multi-step reasoning service."""

    def __init__(
        self,
        session: AsyncSession,
        workspace_id: UUID,
        user_id: UUID,
    ):
        self.session = session
        self.workspace_id = workspace_id
        self.user_id = user_id
        self.rag_service = RAGService(session, workspace_id)
        self._graph = None
        self._memory = MemorySaver()
        self._chat_service = None  # Set lazily

    def _get_chat_service(self) -> ChatService:
        """Get or create chat service instance."""
        if self._chat_service is None:
            self._chat_service = ChatService(self.session, self.workspace_id, self.user_id)
        return self._chat_service

    @property
    def graph(self) -> StateGraph:
        """Get or create the compiled graph."""
        if self._graph is None:
            self._graph = self._build_graph()
        return self._graph

    def _build_graph(self) -> StateGraph:
        """Build the conversation reasoning graph."""
        workflow = StateGraph(GraphState)

        # Nodes
        workflow.add_node("initialize", self._initialize_node)
        workflow.add_node("retrieve_context", self._retrieve_context_node)
        workflow.add_node("reason", self._reason_node)
        workflow.add_node("execute_tools", self._execute_tools_node)
        workflow.add_node("synthesize", self._synthesize_node)
        workflow.add_node("finalize", self._finalize_node)
        workflow.add_node("error_handler", self._error_handler_node)

        # Edges
        workflow.set_entry_point("initialize")

        workflow.add_edge("initialize", "retrieve_context")
        workflow.add_conditional_edges(
            "retrieve_context",
            self._should_reason,
            {
                "reason": "reason",
                "error": "error_handler",
            }
        )
        workflow.add_conditional_edges(
            "reason",
            self._should_execute_tools,
            {
                "tools": "execute_tools",
                "synthesize": "synthesize",
                "error": "error_handler",
            }
        )
        workflow.add_edge("execute_tools", "reason")  # Loop back for multi-step
        workflow.add_edge("synthesize", "finalize")
        workflow.add_edge("finalize", END)
        workflow.add_edge("error_handler", END)

        return workflow.compile(checkpointer=self._memory)

    # ============================================================
    # GRAPH NODES
    # ============================================================

    async def _initialize_node(self, state: GraphState) -> GraphState:
        """Initialize graph state."""
        state["messages"] = []

        # Add system prompt
        if state.get("system_prompt"):
            state["messages"].append(SystemMessage(content=state["system_prompt"]))

        # Add user message
        state["messages"].append(HumanMessage(content=state["user_message"]))

        state["current_step"] = "initialized"
        state["steps"].append({
            "step": "initialize",
            "timestamp": datetime.now(UTC).isoformat(),
            "action": "Initialized graph with user message",
        })
        state["retry_count"] = 0

        return state

    async def _retrieve_context_node(self, state: GraphState) -> GraphState:
        """Retrieve relevant context (RAG, conversation history)."""
        try:
            state["current_step"] = "retrieving_context"

            # RAG retrieval
            if state.get("use_rag"):
                rag_results = await self.rag_service.query(
                    query=state["user_message"],
                    top_k=state.get("rag_top_k", settings.RAG_TOP_K),
                )
                state["citations"] = rag_results

                if rag_results:
                    context = self._format_citations(rag_results)
                    state["messages"].append(HumanMessage(content=f"Relevant context:\n{context}"))
                    state["steps"].append({
                        "step": "rag_retrieval",
                        "timestamp": datetime.now(UTC).isoformat(),
                        "results_count": len(rag_results),
                        "action": f"Retrieved {len(rag_results)} relevant chunks",
                    })

            # Conversation history (handled in message building)
            state["steps"].append({
                "step": "retrieve_context",
                "timestamp": datetime.now(UTC).isoformat(),
                "action": "Context retrieval complete",
            })

        except Exception as e:
            state["error"] = f"Context retrieval failed: {e}"
            state["steps"].append({
                "step": "retrieve_context",
                "timestamp": datetime.now(UTC).isoformat(),
                "error": str(e),
            })

        return state

    async def _reason_node(self, state: GraphState) -> GraphState:
        """Main reasoning step with LLM."""
        try:
            state["current_step"] = "reasoning"

            # Get provider and model
            provider_impl = ProviderFactory.get_provider(state["provider"])
            model_info = provider_impl.get_model_info(state["model"])

            # Create LLM (simplified - in production would use provider service)
            llm = await self._create_llm_for_graph(state)

            # Bind tools if available
            if state.get("tools"):
                chat_service = self._get_chat_service()
                selected_tools = [chat_service._tools[t] for t in state["tools"] if t in chat_service._tools]
                if selected_tools:
                    llm = llm.bind_tools(selected_tools)

            # Invoke LLM
            response = await llm.ainvoke(state["messages"])

            # Track tokens
            if hasattr(response, "usage_metadata"):
                usage = response.usage_metadata
                state["prompt_tokens"] += usage.get("input_tokens", 0)
                state["completion_tokens"] += usage.get("output_tokens", 0)
                state["total_tokens"] = state["prompt_tokens"] + state["completion_tokens"]

            # Add response to messages
            state["messages"].append(response)

            # Track tool calls
            if hasattr(response, "tool_calls") and response.tool_calls:
                state["tool_calls"].extend(response.tool_calls)
                state["steps"].append({
                    "step": "reason",
                    "timestamp": datetime.now(UTC).isoformat(),
                    "tool_calls": [tc["name"] for tc in response.tool_calls],
                    "action": f"LLM requested {len(response.tool_calls)} tool calls",
                })
            else:
                state["steps"].append({
                    "step": "reason",
                    "timestamp": datetime.now(UTC).isoformat(),
                    "action": "LLM generated response without tools",
                })

            state["content"] = response.content if hasattr(response, "content") else str(response)

        except Exception as e:
            state["error"] = f"Reasoning failed: {e}"
            state["retry_count"] += 1

        return state

    async def _execute_tools_node(self, state: GraphState) -> GraphState:
        """Execute tool calls."""
        try:
            state["current_step"] = "executing_tools"

            chat_service = self._get_chat_service()
            new_tool_calls = state["tool_calls"][len(state["tool_results"]):]

            for tc in new_tool_calls:
                tool_name = tc.get("name")
                tool_args = tc.get("args", {})
                tool_id = tc.get("id")

                if tool_name in chat_service._tools:
                    tool = chat_service._tools[tool_name]
                    result = await tool.ainvoke(tool_args)

                    state["tool_results"].append({
                        "tool_call_id": tool_id,
                        "name": tool_name,
                        "result": result,
                        "error": None,
                    })

                    # Add tool result to messages
                    state["messages"].append(ToolMessage(
                        content=str(result),
                        tool_call_id=tool_id,
                    ))

                    state["steps"].append({
                        "step": "execute_tool",
                        "timestamp": datetime.now(UTC).isoformat(),
                        "tool": tool_name,
                        "action": f"Executed {tool_name}",
                    })
                else:
                    state["tool_results"].append({
                        "tool_call_id": tool_id,
                        "name": tool_name,
                        "result": None,
                        "error": f"Unknown tool: {tool_name}",
                    })

        except Exception as e:
            state["error"] = f"Tool execution failed: {e}"
            state["retry_count"] += 1

        return state

    async def _synthesize_node(self, state: GraphState) -> GraphState:
        """Synthesize final answer from reasoning and tool results."""
        try:
            state["current_step"] = "synthesizing"

            # If we have tool results, do a final synthesis pass
            if state["tool_results"]:
                llm = await self._create_llm_for_graph(state)

                # Add synthesis prompt
                synthesis_prompt = (
                    "Based on the conversation history and tool results above, "
                    "provide a comprehensive final answer to the user's question."
                )
                state["messages"].append(HumanMessage(content=synthesis_prompt))

                response = await llm.ainvoke(state["messages"])
                state["messages"].append(response)

                if hasattr(response, "usage_metadata"):
                    usage = response.usage_metadata
                    state["prompt_tokens"] += usage.get("input_tokens", 0)
                    state["completion_tokens"] += usage.get("output_tokens", 0)
                    state["total_tokens"] = state["prompt_tokens"] + state["completion_tokens"]

                state["content"] = response.content if hasattr(response, "content") else str(response)
                state["steps"].append({
                    "step": "synthesize",
                    "timestamp": datetime.now(UTC).isoformat(),
                    "action": "Synthesized final answer from tool results",
                })
            else:
                state["steps"].append({
                    "step": "synthesize",
                    "timestamp": datetime.now(UTC).isoformat(),
                    "action": "No tool results to synthesize",
                })

        except Exception as e:
            state["error"] = f"Synthesis failed: {e}"
            state["retry_count"] += 1

        return state

    async def _finalize_node(self, state: GraphState) -> GraphState:
        """Finalize and calculate costs."""
        state["current_step"] = "finalized"

        # Calculate cost
        provider_impl = ProviderFactory.get_provider(state["provider"])
        state["cost_usd"] = provider_impl.calculate_cost(
            state["model"],
            state["prompt_tokens"],
            state["completion_tokens"],
        )

        state["finish_reason"] = "stop" if not state.get("error") else "error"

        state["steps"].append({
            "step": "finalize",
            "timestamp": datetime.now(UTC).isoformat(),
            "total_tokens": state["total_tokens"],
            "cost_usd": state["cost_usd"],
            "action": "Graph execution complete",
        })

        return state

    async def _error_handler_node(self, state: GraphState) -> GraphState:
        """Handle errors gracefully."""
        state["current_step"] = "error"
        state["finish_reason"] = "error"

        if state["retry_count"] < 2 and "rate limit" not in state.get("error", "").lower():
            # Could retry with different approach
            state["steps"].append({
                "step": "error_handler",
                "timestamp": datetime.now(UTC).isoformat(),
                "error": state["error"],
                "action": "Error handled, returning partial result",
            })
        else:
            state["content"] = f"I encountered an error: {state.get('error', 'Unknown error')}"
            state["steps"].append({
                "step": "error_handler",
                "timestamp": datetime.now(UTC).isoformat(),
                "error": state["error"],
                "action": "Max retries exceeded, returning error message",
            })

        return state

    # ============================================================
    # CONDITIONAL EDGES
    # ============================================================

    def _should_reason(self, state: GraphState) -> str:
        """Decide whether to proceed to reasoning."""
        if state.get("error"):
            return "error"
        return "reason"

    def _should_execute_tools(self, state: GraphState) -> str:
        """Decide whether to execute tools or synthesize."""
        if state.get("error"):
            return "error"

        # Check if there are new tool calls to execute
        if state["tool_calls"] and len(state["tool_results"]) < len(state["tool_calls"]):
            return "tools"

        return "synthesize"

    # ============================================================
    # HELPERS
    # ============================================================

    async def _create_llm_for_graph(self, state: GraphState):
        """Create LLM instance for graph execution."""
        # This would typically use the provider service
        # For now, create directly
        provider_impl = ProviderFactory.get_provider(state["provider"])

        # We need API key - in production get from provider service
        # This is a simplified version
        from langchain_openai import ChatOpenAI
        from langchain_anthropic import ChatAnthropic
        from langchain_google_genai import ChatGoogleGenerativeAI
        from langchain_groq import ChatGroq
        from langchain_mistralai import ChatMistralAI
        from langchain_cohere import ChatCohere
        from langchain_ollama import ChatOllama

        common_params = {
            "model": state["model"],
            "temperature": state["temperature"],
            "max_tokens": state["max_tokens"],
            "top_p": state["top_p"],
            "streaming": False,
        }

        if state["provider"] == AIProviderType.OPENAI:
            return ChatOpenAI(**common_params)
        elif state["provider"] == AIProviderType.ANTHROPIC:
            return ChatAnthropic(**common_params)
        elif state["provider"] == AIProviderType.GOOGLE:
            return ChatGoogleGenerativeAI(**common_params)
        elif state["provider"] == AIProviderType.GROQ:
            return ChatGroq(**common_params)
        elif state["provider"] == AIProviderType.MISTRAL:
            return ChatMistralAI(**common_params)
        elif state["provider"] == AIProviderType.COHERE:
            return ChatCohere(**common_params)
        elif state["provider"] == AIProviderType.OLLAMA:
            return ChatOllama(base_url=settings.OLLAMA_BASE_URL, **common_params)
        else:
            return ChatOpenAI(**common_params)

    def _format_citations(self, citations: list[dict]) -> str:
        """Format citations for context."""
        parts = []
        for i, cit in enumerate(citations, 1):
            parts.append(f"[{i}] {cit.get('content', '')[:500]} (Source: {cit.get('document_title', 'Unknown')})")
        return "\n\n".join(parts)

    # ============================================================
    # PUBLIC API
    # ============================================================

    async def execute(self, state: GraphState) -> GraphResult:
        """Execute the graph with given state."""
        # Initialize state fields
        state.setdefault("messages", [])
        state.setdefault("current_step", "start")
        state.setdefault("steps", [])
        state.setdefault("citations", [])
        state.setdefault("tool_calls", [])
        state.setdefault("tool_results", [])
        state.setdefault("prompt_tokens", 0)
        state.setdefault("completion_tokens", 0)
        state.setdefault("total_tokens", 0)
        state.setdefault("cost_usd", 0.0)
        state.setdefault("content", "")
        state.setdefault("finish_reason", None)
        state.setdefault("error", None)
        state.setdefault("retry_count", 0)

        # Configure graph
        config = RunnableConfig(
            configurable={"thread_id": str(state["conversation_id"])},
            recursion_limit=25,
        )

        # Execute graph
        final_state = await self.graph.ainvoke(state, config)

        return GraphResult(
            content=final_state["content"],
            citations=final_state["citations"],
            tool_calls=final_state["tool_calls"],
            prompt_tokens=final_state["prompt_tokens"],
            completion_tokens=final_state["completion_tokens"],
            total_tokens=final_state["total_tokens"],
            cost_usd=final_state["cost_usd"],
            steps=final_state["steps"],
            finish_reason=final_state["finish_reason"],
        )

    async def stream(self, state: GraphState) -> AsyncGenerator[dict, None]:
        """Stream graph execution."""
        # Initialize state
        state.setdefault("messages", [])
        state.setdefault("current_step", "start")
        state.setdefault("steps", [])
        state.setdefault("citations", [])
        state.setdefault("tool_calls", [])
        state.setdefault("tool_results", [])
        state.setdefault("prompt_tokens", 0)
        state.setdefault("completion_tokens", 0)
        state.setdefault("total_tokens", 0)
        state.setdefault("cost_usd", 0.0)
        state.setdefault("content", "")
        state.setdefault("finish_reason", None)
        state.setdefault("error", None)
        state.setdefault("retry_count", 0)

        config = RunnableConfig(
            configurable={"thread_id": str(state["conversation_id"])},
            recursion_limit=25,
        )

        # Stream graph events
        async for event in self.graph.astream_events(state, config, version="v2"):
            event_type = event["event"]

            if event_type == "on_chain_start":
                yield {
                    "type": "step_start",
                    "step": event["name"],
                    "timestamp": datetime.now(UTC).isoformat(),
                }

            elif event_type == "on_chain_end":
                yield {
                    "type": "step_end",
                    "step": event["name"],
                    "timestamp": datetime.now(UTC).isoformat(),
                }

            elif event_type == "on_tool_start":
                yield {
                    "type": "tool_start",
                    "tool": event["name"],
                    "input": event["data"].get("input"),
                }

            elif event_type == "on_tool_end":
                yield {
                    "type": "tool_end",
                    "tool": event["name"],
                    "output": event["data"].get("output"),
                }

            elif event_type == "on_chat_model_stream":
                chunk = event["data"]["chunk"]
                if chunk.content:
                    yield {
                        "type": "content",
                        "content": chunk.content,
                    }

        # Final result
        final_state = await self.graph.aget_state(config)
        yield {
            "type": "done",
            "content": final_state.values.get("content", ""),
            "citations": final_state.values.get("citations", []),
            "tool_calls": final_state.values.get("tool_calls", []),
            "steps": final_state.values.get("steps", []),
            "tokens": final_state.values.get("total_tokens", 0),
            "cost": final_state.values.get("cost_usd", 0.0),
        }


# ============================================================
# CONVERSATION MEMORY
# ============================================================

class ConversationMemory:
    """Manages conversation memory with buffer and summarization."""

    def __init__(self, max_tokens: int = 8000, summary_threshold: int = 6000):
        self.max_tokens = max_tokens
        self.summary_threshold = summary_threshold
        self._buffer: list[BaseMessage] = []
        self._summary: str | None = None

    def add_message(self, message: BaseMessage) -> None:
        """Add message to buffer."""
        self._buffer.append(message)
        self._maybe_summarize()

    def get_messages(self) -> list[BaseMessage]:
        """Get messages for context (with summary if available)."""
        if self._summary:
            return [SystemMessage(content=f"Conversation summary: {self._summary}")] + self._buffer
        return self._buffer

    def _maybe_summarize(self) -> None:
        """Summarize old messages if buffer exceeds threshold."""
        total_tokens = sum(len(m.content) // 4 for m in self._buffer)
        if total_tokens > self.summary_threshold:
            # In production, use LLM to summarize
            # For now, keep last N messages
            keep_count = max(10, len(self._buffer) // 2)
            self._buffer = self._buffer[-keep_count:]

    def clear(self) -> None:
        """Clear memory."""
        self._buffer = []
        self._summary = None