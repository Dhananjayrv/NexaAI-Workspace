"""
Integration tests for RAG flows.

Tests cover:
- File upload and ingestion
- Document processing and chunking
- Vector search and retrieval
- RAG query with citations
- Reranking
- Multi-document queries
"""
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import uuid4
from unittest.mock import AsyncMock, patch, MagicMock
import io

from app.core.security import get_password_hash
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember
from app.models.project import Project
from app.models.file import File, Document, DocumentChunk
from app.models.ai_provider import AIProvider


class TestRAGFlowIntegration:
    """Integration tests for RAG flows with real database and mocked AI services."""

    @pytest.fixture
    async def rag_setup(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str]
    ):
        """Set up test workspace, project, and AI provider for RAG."""
        # Create workspace
        ws_response = await client.post(
            "/api/v1/workspaces",
            json={"name": "RAG Test Workspace"},
            headers=normal_user_token_headers
        )
        workspace_id = ws_response.json()["id"]
        
        # Create project
        proj_response = await client.post(
            f"/api/v1/workspaces/{workspace_id}/projects",
            json={"name": "RAG Test Project", "description": "For RAG testing"},
            headers=normal_user_token_headers
        )
        project_id = proj_response.json()["id"]
        
        # Create embedding provider
        provider = AIProvider(
            name="Test Embeddings",
            provider_type="openai",
            api_key_encrypted="encrypted_test",
            base_url="https://api.openai.com/v1",
            is_active=True,
            is_default=True,
            config={"embedding_models": ["text-embedding-3-small"]},
        )
        db_session.add(provider)
        await db_session.commit()
        
        return {
            "workspace_id": workspace_id,
            "project_id": project_id,
            "provider_id": provider.id,
        }

    @pytest.mark.asyncio
    async def test_file_upload_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str], rag_setup: dict
    ):
        """Test file upload flow."""
        workspace_id = rag_setup["workspace_id"]
        
        # Create a test file
        file_content = b"This is a test document content for RAG testing. " * 50
        files = {"file": ("test_document.txt", io.BytesIO(file_content), "text/plain")}
        
        response = await client.post(
            f"/api/v1/workspaces/{workspace_id}/files",
            files=files,
            headers=normal_user_token_headers
        )
        
        assert response.status_code == 201
        data = response.json()
        assert data["filename"] == "test_document.txt"
        assert data["content_type"] == "text/plain"
        assert data["size"] == len(file_content)
        assert "id" in data

    @pytest.mark.asyncio
    async def test_document_ingestion_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str], rag_setup: dict
    ):
        """Test document ingestion after upload."""
        workspace_id = rag_setup["workspace_id"]
        project_id = rag_setup["project_id"]
        
        # Upload file first
        file_content = b"Machine learning is a subset of artificial intelligence. " * 100
        files = {"file": ("ml_guide.txt", io.BytesIO(file_content), "text/plain")}
        upload_response = await client.post(
            f"/api/v1/workspaces/{workspace_id}/files",
            files=files,
            headers=normal_user_token_headers
        )
        file_id = upload_response.json()["id"]
        
        # Trigger ingestion
        with patch("app.services.ingestion.pipeline.IngestionPipeline.process_document") as mock_ingest:
            mock_ingest.return_value = {
                "chunks_created": 10,
                "embeddings_generated": 10,
                "status": "completed",
            }
            
            ingest_request = {
                "file_id": file_id,
                "project_id": project_id,
                "chunk_size": 500,
                "chunk_overlap": 100,
            }
            response = await client.post(
                f"/api/v1/projects/{project_id}/ingest",
                json=ingest_request,
                headers=normal_user_token_headers
            )
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "completed"
        assert data["chunks_created"] == 10

    @pytest.mark.asyncio
    async def test_rag_query_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str], rag_setup: dict
    ):
        """Test RAG query with retrieval and citations."""
        project_id = rag_setup["project_id"]
        
        # Create test document and chunks with embeddings
        import numpy as np
        
        document = Document(
            id=uuid4(),
            file_id=uuid4(),
            workspace_id=rag_setup["workspace_id"],
            title="ML Guide",
            content="Machine learning is a subset of AI. Deep learning uses neural networks. Supervised learning uses labeled data.",
            doc_metadata={"source": "test"},
            status="completed",
        )
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)
        
        # Create chunks with embeddings
        chunks = []
        for i, text in enumerate([
            "Machine learning is a subset of AI.",
            "Deep learning uses neural networks.",
            "Supervised learning uses labeled data.",
            "Unsupervised learning finds patterns.",
            "Reinforcement learning uses rewards.",
        ]):
            chunk = DocumentChunk(
                id=uuid4(),
                document_id=document.id,
                content=text,
                chunk_index=i,
                embedding=np.random.rand(384).astype(np.float32).tolist(),
                metadata={"section": i},
            )
            chunks.append(chunk)
        
        for chunk in chunks:
            db_session.add(chunk)
        await db_session.commit()
        
        # Mock embedding generation and search
        with patch("app.services.embedding_service.EmbeddingService.generate_embedding") as mock_embed:
            mock_embed.return_value = np.random.rand(384).astype(np.float32).tolist()
            
            with patch("app.repositories.file_repository.FileRepository.vector_search") as mock_search:
                mock_search.return_value = [
                    (chunks[0], 0.95),
                    (chunks[1], 0.88),
                    (chunks[2], 0.82),
                ]
                
                query_request = {
                    "query": "What is machine learning?",
                    "project_id": project_id,
                    "top_k": 5,
                    "similarity_threshold": 0.7,
                    "rerank": True,
                }
                
                response = await client.post(
                    "/api/v1/rag/query",
                    json=query_request,
                    headers=normal_user_token_headers
                )
        
        assert response.status_code == 200
        data = response.json()
        assert "results" in data
        assert len(data["results"]) == 3
        assert data["query"] == "What is machine learning?"
        
        # Check citations
        for result in data["results"]:
            assert "content" in result
            assert "score" in result
            assert "metadata" in result
            assert "document_id" in result
            assert result["score"] >= 0.7

    @pytest.mark.asyncio
    async def test_rag_query_with_filters(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str], rag_setup: dict
    ):
        """Test RAG query with metadata filters."""
        project_id = rag_setup["project_id"]
        
        import numpy as np
        from app.models.file import Document, DocumentChunk
        
        # Create documents with different sources
        doc1 = Document(
            id=uuid4(), file_id=uuid4(), workspace_id=rag_setup["workspace_id"],
            title="Doc 1", content="Content 1", doc_metadata={"source": "wiki", "topic": "ML"},
            status="completed",
        )
        doc2 = Document(
            id=uuid4(), file_id=uuid4(), workspace_id=rag_setup["workspace_id"],
            title="Doc 2", content="Content 2", doc_metadata={"source": "blog", "topic": "DL"},
            status="completed",
        )
        db_session.add_all([doc1, doc2])
        await db_session.commit()
        
        chunks = [
            DocumentChunk(id=uuid4(), document_id=doc1.id, content="ML from wiki", chunk_index=0,
                         embedding=np.random.rand(384).tolist(), metadata={"source": "wiki"}),
            DocumentChunk(id=uuid4(), document_id=doc2.id, content="DL from blog", chunk_index=0,
                         embedding=np.random.rand(384).tolist(), metadata={"source": "blog"}),
        ]
        for chunk in chunks:
            db_session.add(chunk)
        await db_session.commit()
        
        with patch("app.services.embedding_service.EmbeddingService.generate_embedding") as mock_embed:
            mock_embed.return_value = np.random.rand(384).tolist()
            
            with patch("app.repositories.file_repository.FileRepository.vector_search") as mock_search:
                mock_search.return_value = [(chunks[0], 0.9)]
                
                query_request = {
                    "query": "machine learning",
                    "project_id": project_id,
                    "top_k": 5,
                    "filters": {"source": "wiki"},
                }
                
                response = await client.post(
                    "/api/v1/rag/query",
                    json=query_request,
                    headers=normal_user_token_headers
                )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data["results"]) == 1
        assert data["results"][0]["metadata"]["source"] == "wiki"

    @pytest.mark.asyncio
    async def test_rag_hybrid_search_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str], rag_setup: dict
    ):
        """Test RAG query with hybrid search (vector + keyword)."""
        project_id = rag_setup["project_id"]
        
        import numpy as np
        
        document = Document(
            id=uuid4(), file_id=uuid4(), workspace_id=rag_setup["workspace_id"],
            title="Hybrid Doc", content="Content", doc_metadata={}, status="completed",
        )
        db_session.add(document)
        await db_session.commit()
        
        chunks = [
            DocumentChunk(id=uuid4(), document_id=document.id, content="Machine learning algorithms",
                         chunk_index=0, embedding=np.random.rand(384).tolist(), metadata={}),
        ]
        db_session.add(chunks[0])
        await db_session.commit()
        
        with patch("app.services.embedding_service.EmbeddingService.generate_embedding") as mock_embed:
            mock_embed.return_value = np.random.rand(384).tolist()
            
            with patch("app.repositories.file_repository.FileRepository.hybrid_search") as mock_search:
                mock_search.return_value = [(chunks[0], 0.92)]
                
                query_request = {
                    "query": "machine learning",
                    "project_id": project_id,
                    "top_k": 5,
                    "hybrid_search": True,
                }
                
                response = await client.post(
                    "/api/v1/rag/query",
                    json=query_request,
                    headers=normal_user_token_headers
                )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data["results"]) == 1

    @pytest.mark.asyncio
    async def test_rag_reranking_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str], rag_setup: dict
    ):
        """Test RAG query with reranking."""
        project_id = rag_setup["project_id"]
        
        import numpy as np
        
        document = Document(
            id=uuid4(), file_id=uuid4(), workspace_id=rag_setup["workspace_id"],
            title="Rerank Doc", content="Content", doc_metadata={}, status="completed",
        )
        db_session.add(document)
        await db_session.commit()
        
        # Create multiple chunks
        chunks = [
            DocumentChunk(id=uuid4(), document_id=document.id, content=f"Chunk {i} about machine learning",
                         chunk_index=i, embedding=np.random.rand(384).tolist(), metadata={})
            for i in range(10)
        ]
        for chunk in chunks:
            db_session.add(chunk)
        await db_session.commit()
        
        with patch("app.services.embedding_service.EmbeddingService.generate_embedding") as mock_embed:
            mock_embed.return_value = np.random.rand(384).tolist()
            
            with patch("app.repositories.file_repository.FileRepository.vector_search") as mock_search:
                # Return more results for reranking
                mock_search.return_value = [(c, 0.8) for c in chunks]
                
                with patch("app.services.embedding_service.EmbeddingService.rerank") as mock_rerank:
                    # Rerank changes order - chunk 5 becomes most relevant
                    mock_rerank.return_value = [
                        (chunks[5], 0.98),
                        (chunks[2], 0.95),
                        (chunks[8], 0.90),
                    ]
                    
                    query_request = {
                        "query": "machine learning",
                        "project_id": project_id,
                        "top_k": 3,
                        "rerank": True,
                    }
                    
                    response = await client.post(
                        "/api/v1/rag/query",
                        json=query_request,
                        headers=normal_user_token_headers
                    )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data["results"]) == 3
        # First result should be the reranked top result (chunk 5)
        assert "Chunk 5" in data["results"][0]["content"]

    @pytest.mark.asyncio
    async def test_citation_retrieval_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str], rag_setup: dict
    ):
        """Test retrieving citations for specific chunk IDs."""
        project_id = rag_setup["project_id"]
        
        import numpy as np
        
        document = Document(
            id=uuid4(), file_id=uuid4(), workspace_id=rag_setup["workspace_id"],
            title="Citation Doc", content="Full content", doc_metadata={"author": "Test"},
            status="completed",
        )
        db_session.add(document)
        await db_session.commit()
        
        chunk = DocumentChunk(
            id=uuid4(), document_id=document.id, content="Citable content here",
            chunk_index=0, embedding=np.random.rand(384).tolist(), metadata={"page": 1},
        )
        db_session.add(chunk)
        await db_session.commit()
        
        with patch("app.repositories.file_repository.FileRepository.get_chunks_by_ids") as mock_get:
            mock_get.return_value = [chunk]
            
            response = await client.post(
                f"/api/v1/projects/{project_id}/citations",
                json={"chunk_ids": [str(chunk.id)]},
                headers=normal_user_token_headers
            )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        citation = data[0]
        assert citation["chunk_id"] == str(chunk.id)
        assert citation["document_id"] == str(document.id)
        assert citation["content"] == "Citable content here"
        assert citation["metadata"]["page"] == 1

    @pytest.mark.asyncio
    async def test_multi_document_query(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str], rag_setup: dict
    ):
        """Test RAG query across multiple documents."""
        project_id = rag_setup["project_id"]
        
        import numpy as np
        
        # Create multiple documents
        docs = []
        all_chunks = []
        for i in range(3):
            doc = Document(
                id=uuid4(), file_id=uuid4(), workspace_id=rag_setup["workspace_id"],
                title=f"Document {i}", content=f"Content {i}", doc_metadata={"doc_num": i},
                status="completed",
            )
            docs.append(doc)
            db_session.add(doc)
        
        await db_session.commit()
        
        for i, doc in enumerate(docs):
            for j in range(2):
                chunk = DocumentChunk(
                    id=uuid4(), document_id=doc.id, content=f"Doc {i} chunk {j} about topic",
                    chunk_index=j, embedding=np.random.rand(384).tolist(), metadata={"doc": i, "chunk": j},
                )
                all_chunks.append(chunk)
                db_session.add(chunk)
        
        await db_session.commit()
        
        with patch("app.services.embedding_service.EmbeddingService.generate_embedding") as mock_embed:
            mock_embed.return_value = np.random.rand(384).tolist()
            
            with patch("app.repositories.file_repository.FileRepository.vector_search") as mock_search:
                # Return chunks from all documents
                mock_search.return_value = [(c, 0.85) for c in all_chunks[:4]]
                
                query_request = {
                    "query": "topic across documents",
                    "project_id": project_id,
                    "top_k": 5,
                }
                
                response = await client.post(
                    "/api/v1/rag/query",
                    json=query_request,
                    headers=normal_user_token_headers
                )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data["results"]) == 4
        # Should have chunks from multiple documents
        doc_ids = set(r["document_id"] for r in data["results"])
        assert len(doc_ids) > 1

    @pytest.mark.asyncio
    async def test_document_deletion_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str], rag_setup: dict
    ):
        """Test document deletion removes chunks and embeddings."""
        workspace_id = rag_setup["workspace_id"]
        
        import numpy as np
        
        document = Document(
            id=uuid4(), file_id=uuid4(), workspace_id=workspace_id,
            title="To Delete", content="Content", doc_metadata={}, status="completed",
        )
        db_session.add(document)
        await db_session.commit()
        
        chunks = [
            DocumentChunk(id=uuid4(), document_id=document.id, content=f"Chunk {i}",
                         chunk_index=i, embedding=np.random.rand(384).tolist(), metadata={})
            for i in range(5)
        ]
        for chunk in chunks:
            db_session.add(chunk)
        await db_session.commit()
        
        chunk_ids = [str(c.id) for c in chunks]
        
        with patch("app.repositories.file_repository.FileRepository.delete_chunks") as mock_delete_chunks:
            with patch("app.services.file_service.FileService.delete_document") as mock_delete_doc:
                mock_delete_chunks.return_value = None
                mock_delete_doc.return_value = None
                
                response = await client.delete(
                    f"/api/v1/documents/{document.id}",
                    headers=normal_user_token_headers
                )
        
        assert response.status_code == 200
        assert "deleted" in response.json()["message"].lower()
        mock_delete_chunks.assert_called_once_with(chunk_ids)


class TestRAGPropertyBased:
    """Property-based tests for RAG flows."""

    from hypothesis import given, strategies as st, assume
    
    @given(
        query=st.text(min_size=1, max_size=500),
        top_k=st.integers(min_value=1, max_value=50),
        threshold=st.floats(min_value=0.0, max_value=1.0),
    )
    @pytest.mark.asyncio
    async def test_rag_query_valid_params(
        self, query: str, top_k: int, threshold: float,
        client: AsyncClient, normal_user_token_headers: dict[str, str], rag_setup: dict
    ):
        """Test RAG query with various valid parameters."""
        assume(len(query.strip()) > 0)
        
        with patch("app.services.embedding_service.EmbeddingService.generate_embedding") as mock_embed:
            mock_embed.return_value = [0.1] * 384
            with patch("app.repositories.file_repository.FileRepository.vector_search") as mock_search:
                mock_search.return_value = []
                
                response = await client.post(
                    "/api/v1/rag/query",
                    json={
                        "query": query,
                        "project_id": rag_setup["project_id"],
                        "top_k": top_k,
                        "similarity_threshold": threshold,
                    },
                    headers=normal_user_token_headers
                )
        
        assert response.status_code == 200