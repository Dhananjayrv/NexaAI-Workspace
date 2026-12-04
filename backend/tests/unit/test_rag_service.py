"""
Unit tests for RAGService.

Tests cover:
- Document ingestion and chunking
- Vector similarity search
- Hybrid search (vector + keyword)
- Reranking
- Citation tracking
- Query expansion
"""
import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
import numpy as np

from app.models.file import Document, DocumentChunk, DocumentCreate, DocumentChunkCreate
from app.models.project import Project
from app.schemas.rag import (
    RAGQueryRequest,
    RAGQueryResponse,
    SearchResult,
    IngestionRequest,
    IngestionResponse,
)
from app.services.rag_service import RAGService
from app.services.embedding_service import EmbeddingService
from app.services.file_service import FileService
from app.services.ingestion.pipeline import IngestionPipeline
from app.repositories.file_repository import FileRepository


class TestRAGServiceUnit:
    """Unit tests for RAGService with mocked dependencies."""

    @pytest.fixture
    def mock_embedding_service(self) -> MagicMock:
        """Create a mock EmbeddingService."""
        service = MagicMock(spec=EmbeddingService)
        service.generate_embeddings = AsyncMock()
        service.generate_embedding = AsyncMock()
        service.similarity = AsyncMock()
        return service

    @pytest.fixture
    def mock_file_service(self) -> MagicMock:
        """Create a mock FileService."""
        service = MagicMock(spec=FileService)
        service.get_document = AsyncMock()
        service.get_document_chunks = AsyncMock()
        return service

    @pytest.fixture
    def mock_file_repository(self) -> MagicMock:
        """Create a mock FileRepository."""
        repo = MagicMock(spec=FileRepository)
        repo.vector_search = AsyncMock()
        repo.keyword_search = AsyncMock()
        repo.hybrid_search = AsyncMock()
        repo.get_chunks_by_ids = AsyncMock()
        return repo

    @pytest.fixture
    def mock_ingestion_pipeline(self) -> MagicMock:
        """Create a mock IngestionPipeline."""
        pipeline = MagicMock(spec=IngestionPipeline)
        pipeline.process_document = AsyncMock()
        return pipeline

    @pytest.fixture
    def rag_service(
        self,
        mock_embedding_service: MagicMock,
        mock_file_service: MagicMock,
        mock_file_repository: MagicMock,
        mock_ingestion_pipeline: MagicMock,
    ) -> RAGService:
        """Create RAGService with mocked dependencies."""
        return RAGService(
            embedding_service=mock_embedding_service,
            file_service=mock_file_service,
            file_repository=mock_file_repository,
            ingestion_pipeline=mock_ingestion_pipeline,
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
    def sample_document(self, sample_project: Project) -> Document:
        """Create a sample document."""
        return Document(
            id=uuid4(),
            file_id=uuid4(),
            workspace_id=sample_project.workspace_id,
            title="Test Document",
            content="This is a test document about machine learning and AI.",
            doc_metadata={"source": "test", "author": "Test Author"},
            status="completed",
        )

    @pytest.fixture
    def sample_chunks(self, sample_document: Document) -> list[DocumentChunk]:
        """Create sample document chunks with embeddings."""
        chunks = []
        for i in range(5):
            embedding = np.random.rand(384).astype(np.float32).tolist()
            chunk = DocumentChunk(
                id=uuid4(),
                document_id=sample_document.id,
                content=f"Chunk {i}: This is content about machine learning topic {i}.",
                chunk_index=i,
                embedding=embedding,
                metadata={"page": i + 1, "section": f"section_{i}"},
            )
            chunks.append(chunk)
        return chunks

    # --- Query Tests ---

    @pytest.mark.asyncio
    async def test_query_success(
        self, rag_service: RAGService, mock_embedding_service: MagicMock,
        mock_file_repository: MagicMock, sample_project: Project,
        sample_chunks: list[DocumentChunk]
    ):
        """Test successful RAG query."""
        query = "What is machine learning?"
        query_embedding = np.random.rand(384).astype(np.float32).tolist()
        
        mock_embedding_service.generate_embedding.return_value = query_embedding
        mock_file_repository.vector_search.return_value = [
            (chunk, 0.9 - i * 0.1) for i, chunk in enumerate(sample_chunks[:3])
        ]
        mock_embedding_service.similarity.side_effect = lambda q, c: 0.9 - sample_chunks.index(c) * 0.1
        
        request = RAGQueryRequest(
            query=query,
            project_id=sample_project.id,
            top_k=3,
            similarity_threshold=0.7,
            rerank=True,
        )
        
        response = await rag_service.query(request, sample_project.workspace_id)
        
        assert isinstance(response, RAGQueryResponse)
        assert len(response.results) == 3
        assert response.query == query
        assert all(r.score >= 0.7 for r in response.results)
        mock_embedding_service.generate_embedding.assert_called_once_with(query)
        mock_file_repository.vector_search.assert_called_once()

    @pytest.mark.asyncio
    async def test_query_with_filters(
        self, rag_service: RAGService, mock_embedding_service: MagicMock,
        mock_file_repository: MagicMock, sample_project: Project,
        sample_chunks: list[DocumentChunk]
    ):
        """Test RAG query with metadata filters."""
        query = "machine learning"
        query_embedding = np.random.rand(384).astype(np.float32).tolist()
        
        mock_embedding_service.generate_embedding.return_value = query_embedding
        mock_file_repository.vector_search.return_value = [
            (sample_chunks[0], 0.9),
        ]
        
        request = RAGQueryRequest(
            query=query,
            project_id=sample_project.id,
            top_k=5,
            filters={"source": "test"},
        )
        
        response = await rag_service.query(request, sample_project.workspace_id)
        
        assert len(response.results) == 1
        mock_file_repository.vector_search.assert_called_once()
        # Verify filters were passed
        call_args = mock_file_repository.vector_search.call_args
        assert call_args[1].get("filters") == {"source": "test"}

    @pytest.mark.asyncio
    async def test_query_no_results(
        self, rag_service: RAGService, mock_embedding_service: MagicMock,
        mock_file_repository: MagicMock, sample_project: Project
    ):
        """Test RAG query with no matching results."""
        query_embedding = np.random.rand(384).astype(np.float32).tolist()
        mock_embedding_service.generate_embedding.return_value = query_embedding
        mock_file_repository.vector_search.return_value = []
        
        request = RAGQueryRequest(
            query="completely unrelated query",
            project_id=sample_project.id,
            top_k=5,
            similarity_threshold=0.8,
        )
        
        response = await rag_service.query(request, sample_project.workspace_id)
        
        assert len(response.results) == 0
        assert response.query == "completely unrelated query"

    @pytest.mark.asyncio
    async def test_query_hybrid_search(
        self, rag_service: RAGService, mock_embedding_service: MagicMock,
        mock_file_repository: MagicMock, sample_project: Project,
        sample_chunks: list[DocumentChunk]
    ):
        """Test RAG query with hybrid search (vector + keyword)."""
        query = "machine learning algorithms"
        query_embedding = np.random.rand(384).astype(np.float32).tolist()
        
        mock_embedding_service.generate_embedding.return_value = query_embedding
        mock_file_repository.hybrid_search.return_value = [
            (chunk, 0.85 - i * 0.1) for i, chunk in enumerate(sample_chunks[:3])
        ]
        
        request = RAGQueryRequest(
            query=query,
            project_id=sample_project.id,
            top_k=3,
            hybrid_search=True,
        )
        
        response = await rag_service.query(request, sample_project.workspace_id)
        
        assert len(response.results) == 3
        mock_file_repository.hybrid_search.assert_called_once()

    @pytest.mark.asyncio
    async def test_query_with_reranking(
        self, rag_service: RAGService, mock_embedding_service: MagicMock,
        mock_file_repository: MagicMock, sample_project: Project,
        sample_chunks: list[DocumentChunk]
    ):
        """Test RAG query with reranking enabled."""
        query = "machine learning"
        query_embedding = np.random.rand(384).astype(np.float32).tolist()
        
        mock_embedding_service.generate_embedding.return_value = query_embedding
        # Initial search returns more results for reranking
        mock_file_repository.vector_search.return_value = [
            (chunk, 0.8) for chunk in sample_chunks
        ]
        # Reranking changes order
        mock_embedding_service.rerank = AsyncMock(return_value=[
            (sample_chunks[2], 0.95),
            (sample_chunks[0], 0.9),
            (sample_chunks[1], 0.85),
        ])
        
        request = RAGQueryRequest(
            query=query,
            project_id=sample_project.id,
            top_k=3,
            rerank=True,
        )
        
        response = await rag_service.query(request, sample_project.workspace_id)
        
        assert len(response.results) == 3
        # First result should be the reranked top result
        assert response.results[0].content == sample_chunks[2].content
        mock_embedding_service.rerank.assert_called_once()

    # --- Ingestion Tests ---

    @pytest.mark.asyncio
    async def test_ingest_document_success(
        self, rag_service: RAGService, mock_ingestion_pipeline: MagicMock,
        mock_file_service: MagicMock, sample_project: Project
    ):
        """Test successful document ingestion."""
        file_id = uuid4()
        document = Document(
            id=uuid4(),
            file_id=file_id,
            workspace_id=sample_project.workspace_id,
            title="Ingested Document",
            content="Full document content here...",
            doc_metadata={},
            status="completed",
        )
        
        mock_file_service.get_document.return_value = document
        mock_ingestion_pipeline.process_document.return_value = {
            "chunks_created": 10,
            "embeddings_generated": 10,
            "status": "completed",
        }
        
        request = IngestionRequest(
            file_id=file_id,
            project_id=sample_project.id,
            chunk_size=1000,
            chunk_overlap=200,
        )
        
        response = await rag_service.ingest_document(request, sample_project.workspace_id)
        
        assert isinstance(response, IngestionResponse)
        assert response.chunks_created == 10
        assert response.status == "completed"
        mock_ingestion_pipeline.process_document.assert_called_once()

    @pytest.mark.asyncio
    async def test_ingest_document_not_found(
        self, rag_service: RAGService, mock_file_service: MagicMock,
        sample_project: Project
    ):
        """Test ingestion fails for non-existent document."""
        mock_file_service.get_document.return_value = None
        
        request = IngestionRequest(
            file_id=uuid4(),
            project_id=sample_project.id,
        )
        
        with pytest.raises(ValueError, match="Document not found"):
            await rag_service.ingest_document(request, sample_project.workspace_id)

    @pytest.mark.asyncio
    async def test_ingest_document_already_processed(
        self, rag_service: RAGService, mock_file_service: MagicMock,
        sample_project: Project
    ):
        """Test ingestion skips already processed document."""
        document = Document(
            id=uuid4(),
            file_id=uuid4(),
            workspace_id=sample_project.workspace_id,
            title="Processed Doc",
            content="Content",
            doc_metadata={},
            status="completed",  # Already processed
        )
        mock_file_service.get_document.return_value = document
        
        request = IngestionRequest(
            file_id=document.file_id,
            project_id=sample_project.id,
        )
        
        response = await rag_service.ingest_document(request, sample_project.workspace_id)
        
        assert response.status == "skipped"
        assert response.chunks_created == 0

    # --- Search Tests ---

    @pytest.mark.asyncio
    async def test_similarity_search(
        self, rag_service: RAGService, mock_file_repository: MagicMock,
        sample_project: Project, sample_chunks: list[DocumentChunk]
    ):
        """Test pure similarity search."""
        query_embedding = np.random.rand(384).astype(np.float32).tolist()
        mock_file_repository.vector_search.return_value = [
            (sample_chunks[0], 0.95),
            (sample_chunks[1], 0.85),
        ]
        
        results = await rag_service.similarity_search(
            query_embedding=query_embedding,
            project_id=sample_project.id,
            top_k=5,
            threshold=0.7,
        )
        
        assert len(results) == 2
        assert all(isinstance(r, SearchResult) for r in results)
        assert results[0].score > results[1].score

    @pytest.mark.asyncio
    async def test_keyword_search(
        self, rag_service: RAGService, mock_file_repository: MagicMock,
        sample_project: Project, sample_chunks: list[DocumentChunk]
    ):
        """Test keyword-based search."""
        mock_file_repository.keyword_search.return_value = [
            (sample_chunks[0], 0.9),
            (sample_chunks[2], 0.7),
        ]
        
        results = await rag_service.keyword_search(
            query="machine learning",
            project_id=sample_project.id,
            top_k=5,
        )
        
        assert len(results) == 2
        mock_file_repository.keyword_search.assert_called_once()

    # --- Citation Tests ---

    @pytest.mark.asyncio
    async def test_get_citations(
        self, rag_service: RAGService, mock_file_repository: MagicMock,
        sample_chunks: list[DocumentChunk]
    ):
        """Test retrieving citations for chunk IDs."""
        chunk_ids = [chunk.id for chunk in sample_chunks[:3]]
        mock_file_repository.get_chunks_by_ids.return_value = sample_chunks[:3]
        
        citations = await rag_service.get_citations(chunk_ids)
        
        assert len(citations) == 3
        for citation in citations:
            assert "chunk_id" in citation
            assert "document_id" in citation
            assert "content" in citation
            assert "metadata" in citation

    # --- Document Management Tests ---

    @pytest.mark.asyncio
    async def test_delete_document(
        self, rag_service: RAGService, mock_file_service: MagicMock,
        mock_file_repository: MagicMock, sample_document: Document,
        sample_chunks: list[DocumentChunk]
    ):
        """Test document deletion."""
        mock_file_service.get_document.return_value = sample_document
        mock_file_service.get_document_chunks.return_value = sample_chunks
        mock_file_repository.delete_chunks = AsyncMock()
        mock_file_service.delete_document = AsyncMock()
        
        result = await rag_service.delete_document(
            sample_document.id, sample_document.workspace_id
        )
        
        assert result == {"message": "Document deleted successfully"}
        mock_file_repository.delete_chunks.assert_called_once_with(
            [chunk.id for chunk in sample_chunks]
        )
        mock_file_service.delete_document.assert_called_once_with(sample_document.id)

    @pytest.mark.asyncio
    async def test_update_document_metadata(
        self, rag_service: RAGService, mock_file_service: MagicMock,
        sample_document: Document
    ):
        """Test updating document metadata."""
        mock_file_service.get_document.return_value = sample_document
        mock_file_service.update_document = AsyncMock(return_value=Document(
            **sample_document.model_dump(),
            doc_metadata={"source": "updated", "author": "New Author"},
        ))
        
        updated = await rag_service.update_document_metadata(
            sample_document.id,
            sample_document.workspace_id,
            {"source": "updated", "author": "New Author"},
        )
        
        assert updated.doc_metadata["source"] == "updated"
        assert updated.doc_metadata["author"] == "New Author"
        mock_file_service.update_document.assert_called_once()


# Property-based tests
from hypothesis import given, strategies as st, assume

class TestRAGServicePropertyBased:
    """Property-based tests for RAGService."""

    @given(
        query=st.text(min_size=1, max_size=500),
        top_k=st.integers(min_value=1, max_value=50),
        threshold=st.floats(min_value=0.0, max_value=1.0),
    )
    @pytest.mark.asyncio
    async def test_query_valid_parameters(
        self, query: str, top_k: int, threshold: float,
        rag_service: RAGService, mock_embedding_service: MagicMock,
        mock_file_repository: MagicMock, sample_project: Project
    ):
        """Test query with various valid parameters."""
        assume(len(query.strip()) > 0)
        
        query_embedding = np.random.rand(384).astype(np.float32).tolist()
        mock_embedding_service.generate_embedding.return_value = query_embedding
        mock_file_repository.vector_search.return_value = []
        
        request = RAGQueryRequest(
            query=query,
            project_id=sample_project.id,
            top_k=top_k,
            similarity_threshold=threshold,
        )
        
        response = await rag_service.query(request, sample_project.workspace_id)
        assert response.query == query

    @given(
        chunk_size=st.integers(min_value=100, max_value=5000),
        chunk_overlap=st.integers(min_value=0, max_value=1000),
    )
    @pytest.mark.asyncio
    async def test_ingest_valid_chunk_params(
        self, chunk_size: int, chunk_overlap: int,
        rag_service: RAGService, mock_file_service: MagicMock,
        mock_ingestion_pipeline: MagicMock, sample_project: Project
    ):
        """Test ingestion with various chunk parameters."""
        assume(chunk_overlap < chunk_size)
        
        document = Document(
            id=uuid4(),
            file_id=uuid4(),
            workspace_id=sample_project.workspace_id,
            title="Doc",
            content="Content",
            doc_metadata={},
            status="pending",
        )
        mock_file_service.get_document.return_value = document
        mock_ingestion_pipeline.process_document.return_value = {
            "chunks_created": 5, "embeddings_generated": 5, "status": "completed"
        }
        
        request = IngestionRequest(
            file_id=document.file_id,
            project_id=sample_project.id,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        
        response = await rag_service.ingest_document(request, sample_project.workspace_id)
        assert response.status == "completed"