"""
Enhanced Embedding service for NexaAI Workspace.

Features:
- Multi-provider embedding generation (OpenAI, Cohere, Local, etc.)
- Batch processing for efficiency
- Dimension handling (auto-detect or configure)
- Caching for repeated texts
- Local embedding fallback (sentence-transformers)
- Cost tracking per provider
"""
import hashlib
import asyncio
from dataclasses import dataclass, field
from functools import lru_cache
from typing import TYPE_CHECKING, Optional

from app.core.config import settings

if TYPE_CHECKING:
    from openai import AsyncOpenAI
    from sentence_transformers import SentenceTransformer
    import cohere


@dataclass
class EmbeddingModelInfo:
    """Information about an embedding model."""

    id: str
    name: str
    provider: str
    dimensions: int
    max_input_tokens: int
    cost_per_million_tokens: float = 0.0
    description: str = ""


@dataclass
class EmbeddingResult:
    """Result of embedding generation."""

    embeddings: list[list[float]]
    model: str
    provider: str
    total_tokens: int = 0
    cost_usd: float = 0.0
    cached: bool = False


class EmbeddingService:
    """Multi-provider embedding generation service."""

    # Known embedding models
    EMBEDDING_MODELS: dict[str, EmbeddingModelInfo] = {
        # OpenAI
        "text-embedding-3-small": EmbeddingModelInfo(
            id="text-embedding-3-small",
            name="OpenAI text-embedding-3-small",
            provider="openai",
            dimensions=1536,
            max_input_tokens=8191,
            cost_per_million_tokens=0.02,
        ),
        "text-embedding-3-large": EmbeddingModelInfo(
            id="text-embedding-3-large",
            name="OpenAI text-embedding-3-large",
            provider="openai",
            dimensions=3072,
            max_input_tokens=8191,
            cost_per_million_tokens=0.13,
        ),
        "text-embedding-ada-002": EmbeddingModelInfo(
            id="text-embedding-ada-002",
            name="OpenAI text-embedding-ada-002",
            provider="openai",
            dimensions=1536,
            max_input_tokens=8191,
            cost_per_million_tokens=0.10,
        ),
        # Cohere
        "embed-english-v3.0": EmbeddingModelInfo(
            id="embed-english-v3.0",
            name="Cohere Embed English v3",
            provider="cohere",
            dimensions=1024,
            max_input_tokens=512,
            cost_per_million_tokens=0.10,
        ),
        "embed-multilingual-v3.0": EmbeddingModelInfo(
            id="embed-multilingual-v3.0",
            name="Cohere Embed Multilingual v3",
            provider="cohere",
            dimensions=1024,
            max_input_tokens=512,
            cost_per_million_tokens=0.10,
        ),
        # Local (sentence-transformers)
        "all-MiniLM-L6-v2": EmbeddingModelInfo(
            id="all-MiniLM-L6-v2",
            name="sentence-transformers/all-MiniLM-L6-v2",
            provider="local",
            dimensions=384,
            max_input_tokens=256,
            cost_per_million_tokens=0.0,
        ),
        "all-mpnet-base-v2": EmbeddingModelInfo(
            id="all-mpnet-base-v2",
            name="sentence-transformers/all-mpnet-base-v2",
            provider="local",
            dimensions=768,
            max_input_tokens=384,
            cost_per_million_tokens=0.0,
        ),
        "BAAI/bge-small-en-v1.5": EmbeddingModelInfo(
            id="BAAI/bge-small-en-v1.5",
            name="BGE Small English v1.5",
            provider="local",
            dimensions=384,
            max_input_tokens=512,
            cost_per_million_tokens=0.0,
        ),
        "BAAI/bge-base-en-v1.5": EmbeddingModelInfo(
            id="BAAI/bge-base-en-v1.5",
            name="BGE Base English v1.5",
            provider="local",
            dimensions=768,
            max_input_tokens=512,
            cost_per_million_tokens=0.0,
        ),
        "BAAI/bge-large-en-v1.5": EmbeddingModelInfo(
            id="BAAI/bge-large-en-v1.5",
            name="BGE Large English v1.5",
            provider="local",
            dimensions=1024,
            max_input_tokens=512,
            cost_per_million_tokens=0.0,
        ),
    }

    def __init__(self):
        self._openai_client = None
        self._cohere_client = None
        self._local_model = None
        self._local_model_name = None
        self._cache: dict[str, list[float]] = {}
        self._cache_stats = {"hits": 0, "misses": 0}
        self._max_cache_size = 10000

    # ============================================================
    # CLIENT INITIALIZATION
    # ============================================================

    def _get_openai_client(self) -> "AsyncOpenAI | None":
        """Get or create OpenAI client."""
        if self._openai_client is None and settings.OPENAI_API_KEY:
            from openai import AsyncOpenAI
            self._openai_client = AsyncOpenAI(
                api_key=settings.OPENAI_API_KEY,
                organization=settings.OPENAI_ORG_ID,
                base_url=settings.OPENAI_BASE_URL,
            )
        return self._openai_client

    def _get_cohere_client(self) -> "cohere.AsyncClient | None":
        """Get or create Cohere client."""
        if self._cohere_client is None and settings.COHERE_API_KEY:
            import cohere
            self._cohere_client = cohere.AsyncClient(
                api_key=settings.COHERE_API_KEY,
            )
        return self._cohere_client

    def _get_local_model(self, model_name: str | None = None) -> "SentenceTransformer | None":
        """Get or create local embedding model."""
        model_name = model_name or settings.LOCAL_EMBEDDING_MODEL

        if self._local_model is None or self._local_model_name != model_name:
            try:
                from sentence_transformers import SentenceTransformer
                self._local_model = SentenceTransformer(
                    model_name,
                    device="cpu",  # Use "cuda" if available
                )
                self._local_model_name = model_name
            except ImportError:
                return None
            except Exception as e:
                import structlog
                logger = structlog.get_logger(__name__)
                logger.warning("local_model_load_failed", model=model_name, error=str(e))
                return None

        return self._local_model

    # ============================================================
    # PUBLIC API
    # ============================================================

    async def embed_text(
        self,
        text: str,
        provider: str | None = None,
        model: str | None = None,
    ) -> list[float]:
        """
        Generate embedding for a single text.

        Args:
            text: Text to embed
            provider: Provider to use (openai, cohere, local, auto)
            model: Specific model to use

        Returns:
            List of floats representing the embedding
        """
        result = await self.embed_texts([text], provider, model)
        return result.embeddings[0]

    async def embed_texts(
        self,
        texts: list[str],
        provider: str | None = None,
        model: str | None = None,
    ) -> EmbeddingResult:
        """
        Generate embeddings for multiple texts (batch).

        Args:
            texts: List of texts to embed
            provider: Provider to use (openai, cohere, local, auto)
            model: Specific model to use

        Returns:
            EmbeddingResult with embeddings and metadata
        """
        if not texts:
            return EmbeddingResult(embeddings=[], model="", provider="", total_tokens=0, cost_usd=0.0)

        provider = provider or settings.DEFAULT_EMBEDDING_PROVIDER
        model = model or self._get_default_model(provider)

        # Validate model
        model_info = self.EMBEDDING_MODELS.get(model)
        if not model_info:
            raise ValueError(f"Unknown embedding model: {model}")

        # Check cache
        cached_embeddings = []
        uncached_texts = []
        uncached_indices = []

        for i, text in enumerate(texts):
            cache_key = self._get_cache_key(text, provider, model)
            if cache_key in self._cache:
                cached_embeddings.append((i, self._cache[cache_key]))
                self._cache_stats["hits"] += 1
            else:
                uncached_texts.append(text)
                uncached_indices.append(i)
                self._cache_stats["misses"] += 1

        # Generate embeddings for uncached texts
        new_embeddings = []
        total_tokens = 0

        if uncached_texts:
            if provider == "openai":
                new_embeddings, total_tokens = await self._embed_openai_batch(uncached_texts, model)
            elif provider == "cohere":
                new_embeddings, total_tokens = await self._embed_cohere_batch(uncached_texts, model)
            elif provider == "local":
                new_embeddings = await self._embed_local_batch(uncached_texts, model)
                total_tokens = sum(len(t) // 4 for t in uncached_texts)  # Estimate
            else:
                # Auto: try OpenAI first, fallback to local
                try:
                    new_embeddings, total_tokens = await self._embed_openai_batch(uncached_texts, model)
                    provider = "openai"
                except Exception:
                    new_embeddings = await self._embed_local_batch(uncached_texts, model)
                    provider = "local"
                    total_tokens = sum(len(t) // 4 for t in uncached_texts)

            # Cache new embeddings
            for text, embedding in zip(uncached_texts, new_embeddings):
                cache_key = self._get_cache_key(text, provider, model)
                self._cache[cache_key] = embedding

        # Combine cached and new embeddings in original order
        all_embeddings = [None] * len(texts)
        for i, emb in cached_embeddings:
            all_embeddings[i] = emb
        for idx, emb in zip(uncached_indices, new_embeddings):
            all_embeddings[idx] = emb

        # Calculate cost
        cost_usd = 0.0
        if model_info.cost_per_million_tokens > 0 and total_tokens > 0:
            cost_usd = (total_tokens / 1_000_000) * model_info.cost_per_million_tokens

        # Manage cache size
        self._manage_cache()

        return EmbeddingResult(
            embeddings=all_embeddings,
            model=model,
            provider=provider,
            total_tokens=total_tokens,
            cost_usd=round(cost_usd, 6),
            cached=len(cached_embeddings) > 0,
        )

    def _get_default_model(self, provider: str) -> str:
        """Get default model for provider."""
        if provider == "openai":
            return settings.DEFAULT_EMBEDDING_MODEL or "text-embedding-3-small"
        elif provider == "cohere":
            return "embed-english-v3.0"
        elif provider == "local":
            return settings.LOCAL_EMBEDDING_MODEL or "all-MiniLM-L6-v2"
        else:
            # Auto: prefer OpenAI if configured, else local
            if settings.OPENAI_API_KEY:
                return settings.DEFAULT_EMBEDDING_MODEL or "text-embedding-3-small"
            return settings.LOCAL_EMBEDDING_MODEL or "all-MiniLM-L6-v2"

    def _get_cache_key(self, text: str, provider: str, model: str) -> str:
        """Generate cache key for embedding."""
        content = f"{provider}:{model}:{text}"
        return hashlib.sha256(content.encode()).hexdigest()

    def _manage_cache(self) -> None:
        """Limit cache size by removing oldest entries."""
        if len(self._cache) > self._max_cache_size:
            # Remove oldest 50%
            keys_to_remove = list(self._cache.keys())[:self._max_cache_size // 2]
            for key in keys_to_remove:
                del self._cache[key]

    # ============================================================
    # PROVIDER IMPLEMENTATIONS
    # ============================================================

    async def _embed_openai_batch(
        self, texts: list[str], model: str
    ) -> tuple[list[list[float]], int]:
        """Generate embeddings using OpenAI API."""
        client = self._get_openai_client()
        if not client:
            raise ValueError("OpenAI client not configured")

        # Handle token limits - split if needed
        model_info = self.EMBEDDING_MODELS.get(model)
        max_tokens = model_info.max_input_tokens if model_info else 8191

        all_embeddings = []
        total_tokens = 0

        # Process in batches (OpenAI allows up to 2048 texts per request)
        batch_size = 100
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]

            response = await client.embeddings.create(
                model=model,
                input=batch,
                encoding_format="float",
            )

            batch_embeddings = [data.embedding for data in response.data]
            all_embeddings.extend(batch_embeddings)

            if hasattr(response, "usage"):
                total_tokens += response.usage.total_tokens

        return all_embeddings, total_tokens

    async def _embed_cohere_batch(
        self, texts: list[str], model: str
    ) -> tuple[list[list[float]], int]:
        """Generate embeddings using Cohere API."""
        client = self._get_cohere_client()
        if not client:
            raise ValueError("Cohere client not configured")

        # Cohere embed-english-v3.0 has 96 texts per request limit
        batch_size = 96
        all_embeddings = []
        total_tokens = 0

        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]

            response = await client.embed(
                texts=batch,
                model=model,
                input_type="search_document",
                embedding_types=["float"],
            )

            batch_embeddings = response.embeddings.float_
            all_embeddings.extend(batch_embeddings)

            # Estimate tokens (Cohere doesn't always return usage)
            total_tokens += sum(len(t.split()) * 1.3 for t in batch)

        return all_embeddings, int(total_tokens)

    async def _embed_local_batch(
        self, texts: list[str], model: str
    ) -> list[list[float]]:
        """Generate embeddings using local model."""
        local_model = self._get_local_model(model)
        if not local_model:
            raise ValueError("Local embedding model not available")

        # Run in thread pool to avoid blocking
        loop = asyncio.get_event_loop()
        embeddings = await loop.run_in_executor(
            None, lambda: local_model.encode(texts, convert_to_numpy=True, normalize_embeddings=True)
        )

        return embeddings.tolist()

    # ============================================================
    # SIMILARITY UTILITIES
    # ============================================================

    @staticmethod
    def cosine_similarity(vec1: list[float], vec2: list[float]) -> float:
        """Calculate cosine similarity between two vectors."""
        import numpy as np

        v1 = np.array(vec1)
        v2 = np.array(vec2)

        dot_product = np.dot(v1, v2)
        norm1 = np.linalg.norm(v1)
        norm2 = np.linalg.norm(v2)

        if norm1 == 0 or norm2 == 0:
            return 0.0

        return float(dot_product / (norm1 * norm2))

    @staticmethod
    def dot_product(vec1: list[float], vec2: list[float]) -> float:
        """Calculate dot product (for normalized vectors, equals cosine similarity)."""
        import numpy as np
        return float(np.dot(np.array(vec1), np.array(vec2)))

    @staticmethod
    def euclidean_distance(vec1: list[float], vec2: list[float]) -> float:
        """Calculate Euclidean distance between two vectors."""
        import numpy as np
        v1 = np.array(vec1)
        v2 = np.array(vec2)
        return float(np.linalg.norm(v1 - v2))

    # ============================================================
    # DIMENSION HANDLING
    # ============================================================

    def get_model_dimensions(self, model: str) -> int:
        """Get embedding dimensions for a model."""
        model_info = self.EMBEDDING_MODELS.get(model)
        if model_info:
            return model_info.dimensions
        # Try to infer from model name
        if "large" in model.lower():
            return 3072 if "openai" in model.lower() or "3-large" in model else 1024
        elif "base" in model.lower() or "mpnet" in model.lower():
            return 768
        else:
            return 384  # Default for small models

    def validate_dimensions(self, embeddings: list[list[float]], expected_dim: int) -> bool:
        """Validate embedding dimensions."""
        if not embeddings:
            return True
        return all(len(e) == expected_dim for e in embeddings)

    def truncate_or_pad(self, embedding: list[float], target_dim: int) -> list[float]:
        """Truncate or pad embedding to target dimension."""
        if len(embedding) == target_dim:
            return embedding
        elif len(embedding) > target_dim:
            return embedding[:target_dim]
        else:
            # Pad with zeros
            return embedding + [0.0] * (target_dim - len(embedding))

    # ============================================================
    # CACHE MANAGEMENT
    # ============================================================

    def clear_cache(self) -> None:
        """Clear embedding cache."""
        self._cache.clear()
        self._cache_stats = {"hits": 0, "misses": 0}

    def get_cache_stats(self) -> dict:
        """Get cache statistics."""
        total = self._cache_stats["hits"] + self._cache_stats["misses"]
        hit_rate = self._cache_stats["hits"] / total if total > 0 else 0.0

        return {
            "size": len(self._cache),
            "max_size": self._max_cache_size,
            "hits": self._cache_stats["hits"],
            "misses": self._cache_stats["misses"],
            "hit_rate": hit_rate,
        }

    def set_cache_size(self, max_size: int) -> None:
        """Set maximum cache size."""
        self._max_cache_size = max_size
        self._manage_cache()

    # ============================================================
    # MODEL MANAGEMENT
    # ============================================================

    def list_models(self, provider: str | None = None) -> list[EmbeddingModelInfo]:
        """List available embedding models."""
        models = list(self.EMBEDDING_MODELS.values())
        if provider:
            models = [m for m in models if m.provider == provider]
        return models

    def get_model_info(self, model: str) -> EmbeddingModelInfo | None:
        """Get model information."""
        return self.EMBEDDING_MODELS.get(model)

    async def warmup_model(self, model: str) -> bool:
        """Warm up a model by generating a test embedding."""
        try:
            await self.embed_text("warmup test", model=model)
            return True
        except Exception:
            return False


# Global instance
embedding_service = EmbeddingService()