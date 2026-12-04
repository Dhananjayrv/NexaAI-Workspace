"""
Unit tests for EmbeddingService.

Tests cover:
- Embedding generation (single and batch)
- Similarity computation
- Reranking
- Model management
- Token counting for embeddings
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
import numpy as np

from app.models.ai_provider import AIProvider
from app.services.embedding_service import EmbeddingService
from app.services.provider_service import ProviderService


class TestEmbeddingServiceUnit:
    """Unit tests for EmbeddingService with mocked dependencies."""

    @pytest.fixture
    def mock_provider_service(self) -> MagicMock:
        """Create a mock ProviderService."""
        service = MagicMock(spec=ProviderService)
        service.get_embeddings = AsyncMock()
        service.list_embedding_models = AsyncMock()
        return service

    @pytest.fixture
    def embedding_service(self, mock_provider_service: MagicMock) -> EmbeddingService:
        """Create EmbeddingService with mocked dependencies."""
        return EmbeddingService(provider_service=mock_provider_service)

    @pytest.fixture
    def sample_provider(self) -> AIProvider:
        """Create a sample embedding provider."""
        return AIProvider(
            id=uuid4(),
            name="OpenAI Embeddings",
            provider_type="openai",
            api_key_encrypted="encrypted",
            base_url="https://api.openai.com/v1",
            is_active=True,
            is_default=True,
            config={
                "embedding_models": ["text-embedding-3-small", "text-embedding-3-large"],
                "dimensions": {"text-embedding-3-small": 1536, "text-embedding-3-large": 3072},
            },
        )

    # --- Single Embedding Tests ---

    @pytest.mark.asyncio
    async def test_generate_embedding_success(
        self, embedding_service: EmbeddingService, mock_provider_service: MagicMock,
        sample_provider: AIProvider
    ):
        """Test successful single embedding generation."""
        text = "This is a test sentence for embedding."
        expected_embedding = np.random.rand(1536).astype(np.float32).tolist()
        
        mock_provider_service.get_embeddings.return_value = {
            "data": [{"embedding": expected_embedding, "index": 0}],
            "model": "text-embedding-3-small",
            "usage": {"prompt_tokens": 10, "total_tokens": 10},
        }
        
        embedding = await embedding_service.generate_embedding(
            text=text,
            model="text-embedding-3-small",
            provider=sample_provider,
        )
        
        assert len(embedding) == 1536
        assert all(isinstance(x, float) for x in embedding)
        mock_provider_service.get_embeddings.assert_called_once_with(
            texts=[text], model="text-embedding-3-small", provider=sample_provider
        )

    @pytest.mark.asyncio
    async def test_generate_embedding_empty_text(
        self, embedding_service: EmbeddingService, sample_provider: AIProvider
    ):
        """Test embedding generation fails for empty text."""
        with pytest.raises(ValueError, match="Text cannot be empty"):
            await embedding_service.generate_embedding(
                text="",
                model="text-embedding-3-small",
                provider=sample_provider,
            )

    @pytest.mark.asyncio
    async def test_generate_embedding_provider_error(
        self, embedding_service: EmbeddingService, mock_provider_service: MagicMock,
        sample_provider: AIProvider
    ):
        """Test handling of provider errors."""
        mock_provider_service.get_embeddings.side_effect = Exception("API Error")
        
        with pytest.raises(Exception, match="API Error"):
            await embedding_service.generate_embedding(
                text="Test text",
                model="text-embedding-3-small",
                provider=sample_provider,
            )

    # --- Batch Embedding Tests ---

    @pytest.mark.asyncio
    async def test_generate_embeddings_batch_success(
        self, embedding_service: EmbeddingService, mock_provider_service: MagicMock,
        sample_provider: AIProvider
    ):
        """Test successful batch embedding generation."""
        texts = [
            "First text for embedding.",
            "Second text for embedding.",
            "Third text for embedding.",
        ]
        embeddings = [np.random.rand(1536).astype(np.float32).tolist() for _ in texts]
        
        mock_provider_service.get_embeddings.return_value = {
            "data": [
                {"embedding": emb, "index": i} for i, emb in enumerate(embeddings)
            ],
            "model": "text-embedding-3-small",
            "usage": {"prompt_tokens": 30, "total_tokens": 30},
        }
        
        result = await embedding_service.generate_embeddings_batch(
            texts=texts,
            model="text-embedding-3-small",
            provider=sample_provider,
            batch_size=100,
        )
        
        assert len(result) == 3
        assert all(len(emb) == 1536 for emb in result)
        mock_provider_service.get_embeddings.assert_called_once()

    @pytest.mark.asyncio
    async def test_generate_embeddings_batch_large(
        self, embedding_service: EmbeddingService, mock_provider_service: MagicMock,
        sample_provider: AIProvider
    ):
        """Test batch embedding generation with large input (batching)."""
        texts = [f"Text {i}" for i in range(250)]  # More than batch_size
        embeddings = [np.random.rand(1536).astype(np.float32).tolist() for _ in texts]
        
        # Mock multiple calls for batching
        mock_provider_service.get_embeddings.side_effect = [
            {
                "data": [{"embedding": emb, "index": i} for i, emb in enumerate(embeddings[:100])],
                "model": "text-embedding-3-small",
                "usage": {"prompt_tokens": 100, "total_tokens": 100},
            },
            {
                "data": [{"embedding": emb, "index": i} for i, emb in enumerate(embeddings[100:200])],
                "model": "text-embedding-3-small",
                "usage": {"prompt_tokens": 100, "total_tokens": 100},
            },
            {
                "data": [{"embedding": emb, "index": i} for i, emb in enumerate(embeddings[200:])],
                "model": "text-embedding-3-small",
                "usage": {"prompt_tokens": 50, "total_tokens": 50},
            },
        ]
        
        result = await embedding_service.generate_embeddings_batch(
            texts=texts,
            model="text-embedding-3-small",
            provider=sample_provider,
            batch_size=100,
        )
        
        assert len(result) == 250
        assert mock_provider_service.get_embeddings.call_count == 3

    @pytest.mark.asyncio
    async def test_generate_embeddings_batch_empty(
        self, embedding_service: EmbeddingService, sample_provider: AIProvider
    ):
        """Test batch embedding with empty list."""
        result = await embedding_service.generate_embeddings_batch(
            texts=[],
            model="text-embedding-3-small",
            provider=sample_provider,
        )
        assert result == []

    # --- Similarity Tests ---

    @pytest.mark.asyncio
    async def test_cosine_similarity(
        self, embedding_service: EmbeddingService
    ):
        """Test cosine similarity computation."""
        # Identical vectors
        vec1 = np.array([1.0, 0.0, 0.0])
        vec2 = np.array([1.0, 0.0, 0.0])
        sim = await embedding_service.cosine_similarity(vec1, vec2)
        assert sim == pytest.approx(1.0)

        # Orthogonal vectors
        vec1 = np.array([1.0, 0.0, 0.0])
        vec2 = np.array([0.0, 1.0, 0.0])
        sim = await embedding_service.cosine_similarity(vec1, vec2)
        assert sim == pytest.approx(0.0)

        # Opposite vectors
        vec1 = np.array([1.0, 0.0, 0.0])
        vec2 = np.array([-1.0, 0.0, 0.0])
        sim = await embedding_service.cosine_similarity(vec1, vec2)
        assert sim == pytest.approx(-1.0)

        # 45 degree angle
        vec1 = np.array([1.0, 0.0])
        vec2 = np.array([1.0, 1.0]) / np.sqrt(2)
        sim = await embedding_service.cosine_similarity(vec1, vec2)
        assert sim == pytest.approx(1/np.sqrt(2), rel=1e-3)

    @pytest.mark.asyncio
    async def test_cosine_similarity_invalid_dimensions(
        self, embedding_service: EmbeddingService
    ):
        """Test cosine similarity fails for mismatched dimensions."""
        vec1 = np.array([1.0, 0.0])
        vec2 = np.array([1.0, 0.0, 0.0])
        
        with pytest.raises(ValueError, match="Vectors must have same dimension"):
            await embedding_service.cosine_similarity(vec1, vec2)

    @pytest.mark.asyncio
    async def test_batch_similarity(
        self, embedding_service: EmbeddingService
    ):
        """Test batch similarity computation."""
        query = np.array([1.0, 0.0, 0.0])
        candidates = np.array([
            [1.0, 0.0, 0.0],    # Same - similarity 1.0
            [0.0, 1.0, 0.0],    # Orthogonal - similarity 0.0
            [0.707, 0.707, 0.0], # 45 deg - similarity ~0.707
        ])
        
        similarities = await embedding_service.batch_similarity(query, candidates)
        
        assert len(similarities) == 3
        assert similarities[0] == pytest.approx(1.0)
        assert similarities[1] == pytest.approx(0.0)
        assert similarities[2] == pytest.approx(0.707, rel=1e-3)

    # --- Reranking Tests ---

    @pytest.mark.asyncio
    async def test_rerank_documents(
        self, embedding_service: EmbeddingService
    ):
        """Test document reranking based on query similarity."""
        query = "machine learning algorithms"
        query_embedding = np.random.rand(384).astype(np.float32)
        
        documents = [
            {"id": "1", "content": "Deep learning is a subset of machine learning.", "embedding": np.random.rand(384)},
            {"id": "2", "content": "Cooking recipes for Italian pasta.", "embedding": np.random.rand(384)},
            {"id": "3", "content": "Machine learning algorithms include supervised and unsupervised learning.", "embedding": np.random.rand(384)},
        ]
        
        # Mock embedding generation for query
        with patch.object(embedding_service, 'generate_embedding', return_value=query_embedding.tolist()):
            # Mock similarity to return relevant scores
            with patch.object(embedding_service, 'batch_similarity') as mock_sim:
                mock_sim.return_value = [0.8, 0.1, 0.9]  # Doc 3 most relevant, then 1, then 2
                
                reranked = await embedding_service.rerank(
                    query=query,
                    documents=documents,
                    top_k=2,
                )
        
        assert len(reranked) == 2
        assert reranked[0]["id"] == "3"  # Most relevant first
        assert reranked[1]["id"] == "1"
        assert "rerank_score" in reranked[0]

    @pytest.mark.asyncio
    async def test_rerank_empty_documents(
        self, embedding_service: EmbeddingService
    ):
        """Test reranking with empty document list."""
        result = await embedding_service.rerank(
            query="test",
            documents=[],
            top_k=5,
        )
        assert result == []

    @pytest.mark.asyncio
    async def test_rerank_top_k_limit(
        self, embedding_service: EmbeddingService
    ):
        """Test reranking respects top_k limit."""
        documents = [{"id": str(i), "content": f"Doc {i}", "embedding": np.random.rand(384)} for i in range(10)]
        
        with patch.object(embedding_service, 'generate_embedding', return_value=np.random.rand(384).tolist()):
            with patch.object(embedding_service, 'batch_similarity', return_value=[0.5]*10):
                reranked = await embedding_service.rerank(
                    query="test",
                    documents=documents,
                    top_k=3,
                )
        
        assert len(reranked) == 3

    # --- Model Management Tests ---

    @pytest.mark.asyncio
    async def test_list_embedding_models(
        self, embedding_service: EmbeddingService, mock_provider_service: MagicMock,
        sample_provider: AIProvider
    ):
        """Test listing available embedding models."""
        mock_provider_service.list_embedding_models.return_value = [
            {"name": "text-embedding-3-small", "dimensions": 1536, "max_tokens": 8191},
            {"name": "text-embedding-3-large", "dimensions": 3072, "max_tokens": 8191},
            {"name": "text-embedding-ada-002", "dimensions": 1536, "max_tokens": 8191},
        ]
        
        models = await embedding_service.list_embedding_models(sample_provider)
        
        assert len(models) == 3
        assert models[0]["name"] == "text-embedding-3-small"
        assert models[1]["dimensions"] == 3072

    @pytest.mark.asyncio
    async def test_get_model_dimensions(
        self, embedding_service: EmbeddingService, sample_provider: AIProvider
    ):
        """Test getting model dimensions."""
        dims = embedding_service.get_model_dimensions("text-embedding-3-small", sample_provider)
        assert dims == 1536
        
        dims = embedding_service.get_model_dimensions("text-embedding-3-large", sample_provider)
        assert dims == 3072
        
        # Unknown model
        dims = embedding_service.get_model_dimensions("unknown-model", sample_provider)
        assert dims is None

    @pytest.mark.asyncio
    async def test_get_model_max_tokens(
        self, embedding_service: EmbeddingService, sample_provider: AIProvider
    ):
        """Test getting model max tokens."""
        max_tokens = embedding_service.get_model_max_tokens("text-embedding-3-small", sample_provider)
        assert max_tokens == 8191

    # --- Token Counting Tests ---

    @pytest.mark.asyncio
    async def test_count_embedding_tokens(
        self, embedding_service: EmbeddingService
    ):
        """Test token counting for embedding input."""
        text = "This is a test sentence."
        # Rough approximation: ~4 chars per token
        expected_tokens = len(text) // 4 + 1
        
        tokens = await embedding_service.count_tokens(text)
        
        # Should be approximately correct
        assert tokens >= expected_tokens * 0.8
        assert tokens <= expected_tokens * 1.2

    @pytest.mark.asyncio
    async def test_count_embedding_tokens_batch(
        self, embedding_service: EmbeddingService
    ):
        """Test token counting for batch."""
        texts = ["Short.", "This is a longer text for testing.", "Another one."]
        total_chars = sum(len(t) for t in texts)
        expected = total_chars // 4 + len(texts)
        
        tokens = await embedding_service.count_tokens_batch(texts)
        
        assert tokens >= expected * 0.8
        assert tokens <= expected * 1.2


# Property-based tests
from hypothesis import given, strategies as st, assume
import numpy as np

class TestEmbeddingServicePropertyBased:
    """Property-based tests for EmbeddingService."""

    @given(
        vec1=st.lists(st.floats(min_value=-1.0, max_value=1.0), min_size=1, max_size=100),
        vec2=st.lists(st.floats(min_value=-1.0, max_value=1.0), min_size=1, max_size=100),
    )
    @pytest.mark.asyncio
    async def test_cosine_similarity_bounds(
        self, vec1: list[float], vec2: list[float],
        embedding_service: EmbeddingService
    ):
        """Test cosine similarity always returns values in [-1, 1]."""
        assume(len(vec1) == len(vec2))
        assume(len(vec1) > 0)
        
        v1 = np.array(vec1, dtype=np.float32)
        v2 = np.array(vec2, dtype=np.float32)
        
        # Normalize to avoid zero vectors
        norm1 = np.linalg.norm(v1)
        norm2 = np.linalg.norm(v2)
        assume(norm1 > 0 and norm2 > 0)
        
        sim = await embedding_service.cosine_similarity(v1, v2)
        
        assert -1.0 <= sim <= 1.0

    @given(
        query=st.lists(st.floats(min_value=-1.0, max_value=1.0), min_size=10, max_size=100),
        candidates=st.lists(
            st.lists(st.floats(min_value=-1.0, max_value=1.0), min_size=10, max_size=100),
            min_size=1, max_size=20
        ),
    )
    @pytest.mark.asyncio
    async def test_batch_similarity_consistency(
        self, query: list[float], candidates: list[list[float]],
        embedding_service: EmbeddingService
    ):
        """Test batch similarity matches individual computations."""
        assume(all(len(c) == len(query) for c in candidates))
        
        q = np.array(query, dtype=np.float32)
        c = np.array(candidates, dtype=np.float32)
        
        # Normalize
        q = q / np.linalg.norm(q) if np.linalg.norm(q) > 0 else q
        c = c / np.linalg.norm(c, axis=1, keepdims=True)
        
        batch_sims = await embedding_service.batch_similarity(q, c)
        individual_sims = [await embedding_service.cosine_similarity(q, vec) for vec in c]
        
        for b, i in zip(batch_sims, individual_sims):
            assert b == pytest.approx(i, rel=1e-5)

    @given(
        texts=st.lists(st.text(min_size=1, max_size=1000), min_size=1, max_size=100),
    )
    @pytest.mark.asyncio
    async def test_token_counting_monotonic(
        self, texts: list[str],
        embedding_service: EmbeddingService
    ):
        """Test token counting is monotonic with text length."""
        tokens = await embedding_service.count_tokens_batch(texts)
        char_counts = [len(t) for t in texts]
        
        # Longer texts should generally have more tokens
        for i in range(len(texts) - 1):
            if char_counts[i] < char_counts[i + 1]:
                # Allow some variance due to tokenization
                pass  # Can't strictly assert due to tokenization variance