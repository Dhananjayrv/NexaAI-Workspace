"""
AI Provider and Model routes for NexaAI Workspace.

Handles AI provider configuration, model management, provider health checks,
and cost estimation.
"""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status, Body
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    AdminWorkspace,
    AsyncSessionDep,
    CurrentUser,
    CurrentWorkspace,
    PaginationDep,
)
from app.core.exceptions import NotFoundError, ForbiddenError, ErrorCode
from app.models import (
    AIProvider,
    AIProviderCreate,
    AIProviderUpdate,
    AIProviderPublic,
    AIProvidersPublic,
    AIModel,
    AIModelPublic,
    ProviderCapability,
)
from app.services.provider_service import ProviderService, ProviderFactory, ProviderCapability as SvcProviderCapability

router = APIRouter(prefix="/ai", tags=["ai"])


# ============================================================
# AI PROVIDER MANAGEMENT
# ============================================================

@router.post(
    "/providers",
    response_model=AIProviderPublic,
    status_code=status.HTTP_201_CREATED,
    summary="Create AI provider",
    description="Configure a new AI provider for the workspace. Requires admin/owner role.",
)
async def create_provider(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    current_user: CurrentUser,
    provider_in: AIProviderCreate,
) -> AIProviderPublic:
    """Create AI provider configuration."""
    provider_service = ProviderService(session, workspace.id)
    provider = await provider_service.create_provider(current_user, provider_in)
    return provider


@router.get(
    "/providers",
    response_model=AIProvidersPublic,
    summary="List AI providers",
    description="List all AI providers configured for the workspace.",
)
async def list_providers(
    session: AsyncSessionDep,
    workspace: CurrentWorkspace,
    pagination: PaginationDep,
    provider_type: str | None = Query(None, description="Filter by provider type"),
    status: str | None = Query(None, description="Filter by status"),
) -> AIProvidersPublic:
    """List AI providers."""
    provider_service = ProviderService(session, workspace.id)
    providers, count = await provider_service.list_providers(
        pagination, provider_type=provider_type, status=status
    )
    return AIProvidersPublic(data=providers, count=count)


@router.get(
    "/providers/default",
    response_model=AIProviderPublic,
    summary="Get default provider",
    description="Get the default AI provider for the workspace.",
)
async def get_default_provider(
    session: AsyncSessionDep,
    workspace: CurrentWorkspace,
) -> AIProviderPublic:
    """Get default AI provider."""
    provider_service = ProviderService(session, workspace.id)
    provider = await provider_service.get_default_provider()
    if not provider:
        raise NotFoundError("AIProvider", "default")
    return provider


@router.get(
    "/providers/{provider_id}",
    response_model=AIProviderPublic,
    summary="Get AI provider",
    description="Get AI provider details (without API key).",
)
async def get_provider(
    session: AsyncSessionDep,
    workspace: CurrentWorkspace,
    provider_id: UUID,
) -> AIProviderPublic:
    """Get AI provider details."""
    provider_service = ProviderService(session, workspace.id)
    provider = await provider_service.get_provider(provider_id)
    if not provider:
        raise NotFoundError("AIProvider", provider_id)
    return provider


@router.patch(
    "/providers/{provider_id}",
    response_model=AIProviderPublic,
    summary="Update AI provider",
    description="Update AI provider configuration. Requires admin/owner role.",
)
async def update_provider(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    provider_id: UUID,
    provider_in: AIProviderUpdate,
) -> AIProviderPublic:
    """Update AI provider."""
    provider_service = ProviderService(session, workspace.id)
    provider = await provider_service.update_provider(provider_id, provider_in)
    if not provider:
        raise NotFoundError("AIProvider", provider_id)
    return provider


@router.delete(
    "/providers/{provider_id}",
    summary="Delete AI provider",
    description="Delete AI provider configuration. Requires admin/owner role.",
)
async def delete_provider(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    provider_id: UUID,
) -> dict:
    """Delete AI provider."""
    provider_service = ProviderService(session, workspace.id)
    await provider_service.delete_provider(provider_id)
    return {"message": "AI Provider deleted"}


@router.post(
    "/providers/{provider_id}/set-default",
    response_model=AIProviderPublic,
    summary="Set default provider",
    description="Set a provider as the default for the workspace. Requires admin/owner role.",
)
async def set_default_provider(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    provider_id: UUID,
) -> AIProviderPublic:
    """Set default AI provider."""
    provider_service = ProviderService(session, workspace.id)
    provider = await provider_service.set_default_provider(provider_id)
    if not provider:
        raise NotFoundError("AIProvider", provider_id)
    return provider


# ============================================================
# PROVIDER TESTING & HEALTH
# ============================================================

@router.post(
    "/providers/{provider_id}/test",
    summary="Test AI provider",
    description="Test AI provider connection and authentication.",
)
async def test_provider(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    provider_id: UUID,
    model: str | None = None,
) -> dict:
    """Test AI provider."""
    provider_service = ProviderService(session, workspace.id)
    result = await provider_service.test_provider(provider_id, model)
    return result


@router.get(
    "/providers/{provider_id}/health",
    summary="Get provider health",
    description="Get health status and statistics for a provider.",
)
async def get_provider_health(
    session: AsyncSessionDep,
    workspace: CurrentWorkspace,
    provider_id: UUID,
) -> dict:
    """Get provider health status."""
    provider_service = ProviderService(session, workspace.id)
    health = await provider_service.get_provider_health(provider_id)
    return health


@router.get(
    "/providers/{provider_id}/usage",
    summary="Get provider usage",
    description="Get usage statistics for a provider.",
)
async def get_provider_usage(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    provider_id: UUID,
    days: int = Query(30, ge=1, le=365),
) -> dict:
    """Get provider usage statistics."""
    provider_service = ProviderService(session, workspace.id)
    usage = await provider_service.get_provider_usage(provider_id, days)
    return usage


# ============================================================
# MODEL MANAGEMENT
# ============================================================

@router.get(
    "/providers/{provider_id}/models",
    response_model=list[dict],
    summary="List provider models",
    description="List available models for a provider.",
)
async def list_provider_models(
    session: AsyncSessionDep,
    workspace: CurrentWorkspace,
    provider_id: UUID,
) -> list[dict]:
    """List available models for provider."""
    provider_service = ProviderService(session, workspace.id)
    models = await provider_service.list_models(provider_id)
    return models


@router.post(
    "/providers/{provider_id}/sync-models",
    summary="Sync provider models",
    description="Sync model list from provider API. Requires admin/owner role.",
)
async def sync_provider_models(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    provider_id: UUID,
) -> dict:
    """Sync models from provider."""
    provider_service = ProviderService(session, workspace.id)
    result = await provider_service.sync_models(provider_id)
    return result


@router.post(
    "/providers/{provider_id}/pull-model",
    summary="Pull model (Ollama)",
    description="Pull a model in Ollama. Only works for Ollama providers.",
)
async def pull_ollama_model(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    provider_id: UUID,
    model: str = Body(..., embed=True),
) -> dict:
    """Pull model in Ollama."""
    provider_service = ProviderService(session, workspace.id)
    provider = await provider_service.get_provider(provider_id)
    if not provider:
        raise NotFoundError("AIProvider", provider_id)

    if provider.provider_type.value != "ollama":
        raise ForbiddenError("Only Ollama providers support model pulling")

    from app.services.provider_service import ProviderFactory
    ollama_provider = ProviderFactory.get_provider(provider.provider_type)
    success = await ollama_provider.pull_model(provider.base_url, model)

    return {"success": success, "model": model}


# ============================================================
# GLOBAL MODEL CATALOG
# ============================================================

@router.get(
    "/models",
    response_model=list[AIModelPublic],
    summary="List all models",
    description="List all models in the global catalog.",
)
async def list_models(
    session: AsyncSessionDep,
    pagination: PaginationDep,
    provider_type: str | None = Query(None, description="Filter by provider type"),
    capability: str | None = Query(None, description="Filter by capability"),
    deprecated: bool = Query(False, description="Include deprecated models"),
) -> list[AIModelPublic]:
    """List global model catalog."""
    provider_service = ProviderService(session)
    models = await provider_service.list_catalog_models(
        pagination, provider_type, capability, deprecated
    )
    return models


@router.get(
    "/models/{model_id}",
    response_model=AIModelPublic,
    summary="Get model details",
    description="Get detailed information about a model from the catalog.",
)
async def get_model(
    session: AsyncSessionDep,
    model_id: str,
) -> AIModelPublic:
    """Get model details from catalog."""
    provider_service = ProviderService(session)
    model = await provider_service.get_catalog_model(model_id)
    if not model:
        raise NotFoundError("AIModel", model_id)
    return model


@router.get(
    "/models/capabilities/{capability}",
    response_model=list[AIModelPublic],
    summary="List models by capability",
    description="List all models that support a specific capability.",
)
async def list_models_by_capability(
    session: AsyncSessionDep,
    capability: str,
    pagination: PaginationDep,
) -> list[AIModelPublic]:
    """List models by capability."""
    provider_service = ProviderService(session)
    models = await provider_service.list_catalog_models(
        pagination, capability=capability
    )
    return models


# ============================================================
# PROVIDER FACTORY & AUTO-SELECTION
# ============================================================

@router.get(
    "/providers/types",
    summary="List provider types",
    description="List all supported AI provider types with their capabilities.",
)
async def list_provider_types() -> dict:
    """List all supported provider types."""
    providers = ProviderFactory.get_all_providers()

    return {
        "providers": [
            {
                "type": p_type.value,
                "name": p_type.value.title(),
                "default_model": provider.default_model,
                "models": [
                    {
                        "id": m.id,
                        "name": m.name,
                        "capabilities": [c.value for c in m.capabilities],
                        "context_window": m.context_window,
                        "max_output_tokens": m.max_output_tokens,
                        "input_cost_per_million": m.input_cost_per_million,
                        "output_cost_per_million": m.output_cost_per_million,
                    }
                    for m in provider.supported_models
                ],
            }
            for p_type, provider in providers.items()
        ]
    }


@router.post(
    "/providers/auto-select",
    summary="Auto-select best provider",
    description="Automatically select the best provider based on requirements.",
)
async def auto_select_provider(
    required_capabilities: list[str] | None = Body(default=None),
    max_cost_per_million: float | None = Body(default=None),
    prefer_local: bool = Body(default=False),
) -> dict:
    """Auto-select best provider."""
    capabilities = None
    if required_capabilities:
        capabilities = [SvcProviderCapability(c) for c in required_capabilities]

    provider = await ProviderFactory.get_best_provider(
        required_capabilities=capabilities,
        max_cost_per_million=max_cost_per_million,
        prefer_local=prefer_local,
    )

    if not provider:
        return {"provider": None, "message": "No suitable provider found"}

    model_info = provider.get_model_info(provider.default_model)
    return {
        "provider": provider.provider_type.value,
        "default_model": provider.default_model,
        "model_info": {
            "id": model_info.id,
            "name": model_info.name,
            "capabilities": [c.value for c in model_info.capabilities],
            "context_window": model_info.context_window,
            "input_cost_per_million": model_info.input_cost_per_million,
            "output_cost_per_million": model_info.output_cost_per_million,
        } if model_info else None,
    }


# ============================================================
# COST ESTIMATION
# ============================================================

@router.post(
    "/cost/estimate",
    summary="Estimate cost",
    description="Estimate cost for a request based on provider, model, and token counts.",
)
async def estimate_cost(
    provider_type: str = Body(...),
    model: str = Body(...),
    prompt_tokens: int = Body(..., ge=0),
    completion_tokens: int = Body(..., ge=0),
) -> dict:
    """Estimate cost for token usage."""
    from app.services.provider_service import ProviderFactory

    try:
        provider = ProviderFactory.get_provider(provider_type)
        cost = provider.calculate_cost(model, prompt_tokens, completion_tokens)
        model_info = provider.get_model_info(model)

        return {
            "provider": provider_type,
            "model": model,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
            "estimated_cost_usd": cost,
            "input_cost_per_million": model_info.input_cost_per_million if model_info else 0,
            "output_cost_per_million": model_info.output_cost_per_million if model_info else 0,
        }
    except Exception as e:
        return {"error": str(e)}


@router.post(
    "/cost/estimate-chat",
    summary="Estimate chat cost",
    description="Estimate cost for a chat conversation based on message history.",
)
async def estimate_chat_cost(
    provider_type: str = Body(...),
    model: str = Body(...),
    messages: list[dict] = Body(...),  # [{"role": "user", "content": "..."}, ...]
    max_completion_tokens: int = Body(default=1000),
) -> dict:
    """Estimate cost for a chat conversation."""
    from app.services.provider_service import ProviderFactory
    import tiktoken

    try:
        provider = ProviderFactory.get_provider(provider_type)
        model_info = provider.get_model_info(model)

        # Estimate tokens using tiktoken
        try:
            encoding = tiktoken.encoding_for_model(model)
        except Exception:
            encoding = tiktoken.get_encoding("cl100k_base")

        prompt_tokens = 0
        for msg in messages:
            prompt_tokens += len(encoding.encode(msg.get("content", "")))

        completion_tokens = max_completion_tokens
        cost = provider.calculate_cost(model, prompt_tokens, completion_tokens)

        return {
            "provider": provider_type,
            "model": model,
            "estimated_prompt_tokens": prompt_tokens,
            "estimated_completion_tokens": completion_tokens,
            "estimated_total_tokens": prompt_tokens + completion_tokens,
            "estimated_cost_usd": cost,
            "context_window": model_info.context_window if model_info else 4096,
            "within_context_window": (prompt_tokens + completion_tokens) <= (model_info.context_window if model_info else 4096),
        }
    except Exception as e:
        return {"error": str(e)}


# ============================================================
# OLLAMA SPECIFIC ENDPOINTS
# ============================================================

@router.get(
    "/ollama/status",
    summary="Get Ollama status",
    description="Check Ollama service status and list available models.",
)
async def ollama_status(
    session: AsyncSessionDep,
    workspace: CurrentWorkspace,
) -> dict:
    """Get Ollama status."""
    provider_service = ProviderService(session, workspace.id)

    # Find Ollama provider
    providers, _ = await provider_service.list_providers(
        pagination=None, provider_type="ollama"
    )

    if not providers:
        return {"connected": False, "message": "No Ollama provider configured"}

    provider = providers[0]
    from app.services.provider_service import ProviderFactory
    ollama_provider = ProviderFactory.get_provider(provider.provider_type)

    # Test connection
    api_key = ""  # Ollama doesn't need API key
    connected = await ollama_provider.health_check(api_key, provider.base_url, provider.default_model)

    # List models
    models = []
    if connected:
        models = await ollama_provider.list_models(api_key, provider.base_url)

    return {
        "connected": connected,
        "provider_id": str(provider.id),
        "base_url": provider.base_url,
        "default_model": provider.default_model,
        "models": [{"id": m.id, "name": m.name} for m in models],
    }


@router.post(
    "/ollama/pull",
    summary="Pull Ollama model",
    description="Pull a model in the configured Ollama instance.",
)
async def ollama_pull_model(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    model: str = Body(..., embed=True),
    provider_id: UUID | None = Body(default=None),
) -> dict:
    """Pull model in Ollama."""
    provider_service = ProviderService(session, workspace.id)

    if provider_id:
        provider = await provider_service.get_provider(provider_id)
    else:
        providers, _ = await provider_service.list_providers(
            pagination=None, provider_type="ollama"
        )
        provider = providers[0] if providers else None

    if not provider:
        raise NotFoundError("AIProvider", "No Ollama provider configured")

    if provider.provider_type.value != "ollama":
        raise ForbiddenError("Provider is not an Ollama instance")

    from app.services.provider_service import ProviderFactory
    ollama_provider = ProviderFactory.get_provider(provider.provider_type)
    success = await ollama_provider.pull_model(provider.base_url, model)

    return {"success": success, "model": model, "provider_id": str(provider.id)}


# ============================================================
# MODERATION ENDPOINTS
# ============================================================

@router.post(
    "/moderate",
    summary="Moderate content",
    description="Check content against moderation policies.",
)
async def moderate_content(
    text: str = Body(..., embed=True),
    provider: str = Body(default="openai"),
) -> dict:
    """Moderate text content."""
    from app.services.moderation_service import moderation_service, ModerationProvider

    mod_provider = ModerationProvider.OPENAI if provider == "openai" else ModerationProvider.CUSTOM
    result = await moderation_service.moderate(text, mod_provider)
    return result.to_dict()


@router.post(
    "/moderate/batch",
    summary="Moderate content batch",
    description="Check multiple texts against moderation policies.",
)
async def moderate_batch(
    texts: list[str] = Body(..., embed=True),
    provider: str = Body(default="openai"),
) -> list[dict]:
    """Moderate batch of texts."""
    from app.services.moderation_service import moderation_service, ModerationProvider

    mod_provider = ModerationProvider.OPENAI if provider == "openai" else ModerationProvider.CUSTOM
    results = await moderation_service.moderate_batch(texts, mod_provider)
    return [r.to_dict() for r in results]


# ============================================================
# EMBEDDING ENDPOINTS
# ============================================================

@router.post(
    "/embeddings",
    summary="Generate embeddings",
    description="Generate embeddings for text(s).",
)
async def generate_embeddings(
    texts: list[str] = Body(..., embed=True),
    provider: str | None = Body(default=None),
    model: str | None = Body(default=None),
) -> dict:
    """Generate embeddings for texts."""
    from app.services.embedding_service import embedding_service

    result = await embedding_service.embed_texts(texts, provider, model)

    return {
        "embeddings": result.embeddings,
        "model": result.model,
        "provider": result.provider,
        "dimensions": len(result.embeddings[0]) if result.embeddings else 0,
        "total_tokens": result.total_tokens,
        "cost_usd": result.cost_usd,
        "cached": result.cached,
    }


@router.get(
    "/embeddings/models",
    summary="List embedding models",
    description="List available embedding models.",
)
async def list_embedding_models(
    provider: str | None = Query(None),
) -> dict:
    """List available embedding models."""
    from app.services.embedding_service import embedding_service

    models = embedding_service.list_models(provider)
    return {
        "models": [
            {
                "id": m.id,
                "name": m.name,
                "provider": m.provider,
                "dimensions": m.dimensions,
                "max_input_tokens": m.max_input_tokens,
                "cost_per_million_tokens": m.cost_per_million_tokens,
            }
            for m in models
        ]
    }


@router.get(
    "/embeddings/cache/stats",
    summary="Get embedding cache stats",
    description="Get embedding cache statistics.",
)
async def embedding_cache_stats() -> dict:
    """Get embedding cache statistics."""
    from app.services.embedding_service import embedding_service

    return embedding_service.get_cache_stats()


@router.post(
    "/embeddings/cache/clear",
    summary="Clear embedding cache",
    description="Clear the embedding cache.",
)
async def clear_embedding_cache() -> dict:
    """Clear embedding cache."""
    from app.services.embedding_service import embedding_service

    embedding_service.clear_cache()
    return {"message": "Cache cleared"}


# ============================================================
# RAG ENDPOINTS
# ============================================================

@router.post(
    "/rag/query",
    summary="Query RAG system",
    description="Query the RAG system for relevant documents.",
)
async def rag_query(
    session: AsyncSessionDep,
    workspace: CurrentWorkspace,
    query: str = Body(..., embed=True),
    top_k: int = Body(default=5),
    similarity_threshold: float = Body(default=0.7),
    project_id: UUID | None = Body(default=None),
    document_ids: list[UUID] | None = Body(default=None),
    use_rerank: bool = Body(default=True),
    use_hybrid: bool = Body(default=True),
    rewrite_query: bool = Body(default=True),
) -> dict:
    """Query RAG system."""
    from app.services.rag_service import RAGService

    rag_service = RAGService(session, workspace.id)
    results = await rag_service.query(
        query=query,
        top_k=top_k,
        similarity_threshold=similarity_threshold,
        project_id=project_id,
        document_ids=document_ids,
        use_rerank=use_rerank,
        use_hybrid=use_hybrid,
        rewrite_query=rewrite_query,
    )

    return {
        "query": query,
        "results": results,
        "count": len(results),
    }


@router.post(
    "/rag/index/create",
    summary="Create vector index",
    description="Create vector index for similarity search (HNSW or IVFFlat).",
)
async def create_vector_index(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    index_type: str = Body(default="hnsw"),
    m: int = Body(default=16),
    ef_construction: int = Body(default=64),
    lists: int = Body(default=100),
) -> dict:
    """Create vector index."""
    from app.services.rag_service import RAGService

    rag_service = RAGService(session, workspace.id)
    return await rag_service.create_vector_index(index_type, m, ef_construction, lists)


@router.post(
    "/rag/index/drop",
    summary="Drop vector index",
    description="Drop vector index.",
)
async def drop_vector_index(
    session: AsyncSessionDep,
    workspace: AdminWorkspace,
    index_type: str = Body(default="hnsw"),
) -> dict:
    """Drop vector index."""
    from app.services.rag_service import RAGService

    rag_service = RAGService(session, workspace.id)
    return await rag_service.drop_vector_index(index_type)