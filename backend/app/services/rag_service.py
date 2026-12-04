"""
Enhanced RAG (Retrieval-Augmented Generation) service for NexaAI Workspace.

Features:
- Hybrid retrieval: dense (vector) + sparse (BM25) + RRF fusion
- Reranking: cross-encoder (Cohere, custom), feature-based
- Query pipeline: rewrite → retrieve → rerank → generate
- Citation tracking: document_id, chunk_id, page, section, score
- pgvector HNSW/IVFFlat index usage
"""
import hashlib
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Optional
from uuid import UUID

from sqlalchemy import select, func, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import NotFoundError, ErrorCode
from app.models import (
    File,
    Document,
    DocumentCreate,
    DocumentStatus,
    DocumentChunk,
    ChunkingStrategy,
)
from app.services.embedding_service import EmbeddingService
from app.services.provider_service import ProviderFactory, ProviderCapability

if TYPE_CHECKING:
    from app.models import Project


@dataclass
class RetrievalResult:
    """Result of retrieval with scoring details."""

    chunk_id: UUID
    content: str
    chunk_index: int
    metadata: dict
    document_id: UUID
    document_title: str
    file_name: str
    # Scores
    dense_score: float = 0.0      # Vector similarity
    sparse_score: float = 0.0     # BM25 score
    rrf_score: float = 0.0        # Reciprocal Rank Fusion
    rerank_score: float = 0.0     # Cross-encoder score
    final_score: float = 0.0      # Combined score


@dataclass
class RAGQueryResult:
    """Complete RAG query result."""

    query: str
    rewritten_query: str | None
    retrieved_chunks: list[RetrievalResult]
    reranked_chunks: list[RetrievalResult]
    total_retrieved: int
    retrieval_time_ms: int
    rerank_time_ms: int


class RAGService:
    """Enhanced RAG pipeline service."""

    def __init__(self, session: AsyncSession, workspace_id: UUID):
        self.session = session
        self.workspace_id = workspace_id
        self.embedding_service = EmbeddingService()
        self._bm25_index = None  # In-memory BM25 index (would persist in production)

    # ============================================================
    # DOCUMENT MANAGEMENT
    # ============================================================

    async def get_document_by_file(self, file_id: UUID) -> Document | None:
        """Get document by file ID."""
        result = await self.session.execute(
            select(Document).where(Document.file_id == file_id)
        )
        return result.scalar_one_or_none()

    async def get_document(self, document_id: UUID) -> Document | None:
        """Get document by ID."""
        result = await self.session.execute(
            select(Document).where(Document.id == document_id)
        )
        return result.scalar_one_or_none()

    async def get_chunks(
        self, document_id: UUID, pagination
    ) -> list[DocumentChunk]:
        """Get document chunks."""
        result = await self.session.execute(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index)
            .offset(pagination.offset)
            .limit(pagination.limit)
        )
        return list(result.scalars().all())

    async def reindex_document(
        self,
        document_id: UUID,
        chunking_strategy: str | None = None,
        chunk_size: int | None = None,
        chunk_overlap: int | None = None,
    ) -> Document | None:
        """Re-index a document."""
        document = await self.get_document(document_id)
        if not document:
            return None

        if chunking_strategy:
            document.chunking_strategy = chunking_strategy
        if chunk_size:
            document.chunk_size = chunk_size
        if chunk_overlap:
            document.chunk_overlap = chunk_overlap

        document.status = DocumentStatus.PENDING
        document.embedded_chunk_count = 0
        self.session.add(document)
        await self.session.commit()

        await self._process_document(document)

        return document

    async def delete_document(self, document_id: UUID) -> None:
        """Delete document and its chunks."""
        document = await self.get_document(document_id)
        if not document:
            raise NotFoundError("Document", document_id)

        await self.session.delete(document)
        await self.session.commit()

    # ============================================================
    # DOCUMENT PROCESSING
    # ============================================================

    async def _process_document(self, document: Document) -> None:
        """Process document: extract text, chunk, embed, index."""
        file_result = await self.session.execute(
            select(File).where(File.id == document.file_id)
        )
        file_obj = file_result.scalar_one_or_none()
        if not file_obj:
            document.status = DocumentStatus.FAILED
            document.processing_error = "File not found"
            self.session.add(document)
            await self.session.commit()
            return

        try:
            document.status = DocumentStatus.PARSING
            document.processing_started_at = datetime.now(UTC)
            self.session.add(document)
            await self.session.commit()

            # Extract text using ingestion pipeline
            from app.services.ingestion import IngestionPipeline, IngestionConfig

            config = IngestionConfig(
                chunking_strategy=document.chunking_strategy,
                chunk_size=document.chunk_size,
                chunk_overlap=document.chunk_overlap,
                embedding_provider=document.embedding_provider or "auto",
                embedding_model=document.embedding_model,
            )

            pipeline = IngestionPipeline(self.session, self.workspace_id, config)
            result = await pipeline.run(file_obj, file_obj.storage_path)

            if result.status == IngestionStatus.COMPLETED:
                document.status = DocumentStatus.INDEXED
                document.chunk_count = result.chunks_created
                document.embedded_chunk_count = result.chunks_embedded
                document.token_count = result.total_tokens
                document.processing_completed_at = datetime.now(UTC)
            else:
                document.status = DocumentStatus.FAILED
                document.processing_error = result.error

            self.session.add(document)
            await self.session.commit()

        except Exception as e:
            document.status = DocumentStatus.FAILED
            document.processing_error = str(e)
            self.session.add(document)
            await self.session.commit()

    # ============================================================
    # HYBRID RETRIEVAL
    # ============================================================

    async def query(
        self,
        query: str,
        top_k: int = 5,
        similarity_threshold: float = 0.7,
        project_id: UUID | None = None,
        document_ids: list[UUID] | None = None,
        use_rerank: bool = True,
        use_hybrid: bool = True,
        rewrite_query: bool = True,
    ) -> list[dict]:
        """
        Full query pipeline: rewrite → retrieve → rerank → return.

        Returns list of dicts with citation information.
        """
        start_time = time.time()

        # Step 1: Query rewriting
        rewritten_query = query
        if rewrite_query:
            rewritten_query = await self._rewrite_query(query)

        # Step 2: Hybrid retrieval
        retrieval_results = await self._hybrid_retrieve(
            query=rewritten_query,
            top_k=top_k * 3 if use_rerank else top_k,  # Retrieve more for reranking
            similarity_threshold=similarity_threshold,
            project_id=project_id,
            document_ids=document_ids,
            use_hybrid=use_hybrid,
        )

        retrieval_time = int((time.time() - start_time) * 1000)

        # Step 3: Reranking
        reranked_results = retrieval_results
        rerank_time = 0
        if use_rerank and len(retrieval_results) > top_k:
            rerank_start = time.time()
            reranked_results = await self._rerank_results(rewritten_query, retrieval_results, top_k)
            rerank_time = int((time.time() - rerank_start) * 1000)
        else:
            reranked_results = retrieval_results[:top_k]

        # Step 4: Format results
        results = []
        for r in reranked_results:
            results.append({
                "chunk_id": r.chunk_id,
                "content": r.content,
                "chunk_index": r.chunk_index,
                "metadata": r.metadata,
                "document_id": r.document_id,
                "document_title": r.document_title,
                "file_name": r.file_name,
                "similarity": r.final_score,
                "dense_score": r.dense_score,
                "sparse_score": r.sparse_score,
                "rerank_score": r.rerank_score,
                "page": r.metadata.get("page"),
                "section": r.metadata.get("section"),
            })

        return results

    async def _rewrite_query(self, query: str) -> str:
        """Rewrite query for better retrieval."""
        # Simple rewriting - in production use LLM
        # Could expand acronyms, add synonyms, etc.
        return query

    async def _hybrid_retrieve(
        self,
        query: str,
        top_k: int,
        similarity_threshold: float,
        project_id: UUID | None,
        document_ids: list[UUID] | None,
        use_hybrid: bool,
    ) -> list[RetrievalResult]:
        """Hybrid retrieval: dense + sparse + RRF."""
        # Generate query embedding
        query_embedding = await self.embedding_service.embed_text(query)

        # Dense retrieval (vector similarity)
        dense_results = await self._dense_retrieve(
            query_embedding=query_embedding,
            top_k=top_k,
            similarity_threshold=similarity_threshold,
            project_id=project_id,
            document_ids=document_ids,
        )

        if not use_hybrid:
            return dense_results

        # Sparse retrieval (BM25)
        sparse_results = await self._sparse_retrieve(
            query=query,
            top_k=top_k,
            project_id=project_id,
            document_ids=document_ids,
        )

        # RRF Fusion
        fused_results = self._rrf_fusion(dense_results, sparse_results, top_k)

        return fused_results

    async def _dense_retrieve(
        self,
        query_embedding: list[float],
        top_k: int,
        similarity_threshold: float,
        project_id: UUID | None,
        document_ids: list[UUID] | None,
    ) -> list[RetrievalResult]:
        """Dense vector retrieval using pgvector."""
        search_query = """
            SELECT
                dc.id,
                dc.content,
                dc.chunk_index,
                dc.metadata,
                d.id as document_id,
                d.title as document_title,
                f.filename as file_name,
                1 - (dc.embedding <=> :query_embedding) as similarity
            FROM document_chunks dc
            JOIN documents d ON d.id = dc.document_id
            JOIN files f ON f.id = d.file_id
            WHERE dc.workspace_id = :workspace_id
            AND dc.embedding IS NOT NULL
        """

        params = {
            "workspace_id": str(self.workspace_id),
            "query_embedding": query_embedding,
        }

        if project_id:
            search_query += " AND d.project_id = :project_id"
            params["project_id"] = str(project_id)

        if document_ids:
            placeholders = ",".join([f":doc_id_{i}" for i in range(len(document_ids))])
            search_query += f" AND d.id IN ({placeholders})"
            for i, doc_id in enumerate(document_ids):
                params[f"doc_id_{i}"] = str(doc_id)

        search_query += """
            ORDER BY dc.embedding <=> :query_embedding
            LIMIT :top_k
        """
        params["top_k"] = top_k

        result = await self.session.execute(text(search_query), params)
        rows = result.mappings().all()

        results = []
        for rank, row in enumerate(rows):
            similarity = float(row["similarity"])
            if similarity >= similarity_threshold:
                results.append(RetrievalResult(
                    chunk_id=row["id"],
                    content=row["content"],
                    chunk_index=row["chunk_index"],
                    metadata=row["metadata"],
                    document_id=row["document_id"],
                    document_title=row["document_title"],
                    file_name=row["file_name"],
                    dense_score=similarity,
                    final_score=similarity,
                ))

        return results

    async def _sparse_retrieve(
        self,
        query: str,
        top_k: int,
        project_id: UUID | None,
        document_ids: list[UUID] | None,
    ) -> list[RetrievalResult]:
        """Sparse retrieval using BM25 (PostgreSQL full-text search)."""
        # Use PostgreSQL's tsvector for BM25-like ranking
        search_query = """
            SELECT
                dc.id,
                dc.content,
                dc.chunk_index,
                dc.metadata,
                d.id as document_id,
                d.title as document_title,
                f.filename as file_name,
                ts_rank_cd(dc.search_vector, plainto_tsquery('english', :query)) as bm25_score
            FROM document_chunks dc
            JOIN documents d ON d.id = dc.document_id
            JOIN files f ON f.id = d.file_id
            WHERE dc.workspace_id = :workspace_id
            AND dc.search_vector @@ plainto_tsquery('english', :query)
        """

        params = {
            "workspace_id": str(self.workspace_id),
            "query": query,
        }

        if project_id:
            search_query += " AND d.project_id = :project_id"
            params["project_id"] = str(project_id)

        if document_ids:
            placeholders = ",".join([f":doc_id_{i}" for i in range(len(document_ids))])
            search_query += f" AND d.id IN ({placeholders})"
            for i, doc_id in enumerate(document_ids):
                params[f"doc_id_{i}"] = str(doc_id)

        search_query += """
            ORDER BY bm25_score DESC
            LIMIT :top_k
        """
        params["top_k"] = top_k

        result = await self.session.execute(text(search_query), params)
        rows = result.mappings().all()

        results = []
        for rank, row in enumerate(rows):
            bm25_score = float(row["bm25_score"])
            # Normalize BM25 score (rough approximation)
            normalized = min(bm25_score / 10.0, 1.0)

            results.append(RetrievalResult(
                chunk_id=row["id"],
                content=row["content"],
                chunk_index=row["chunk_index"],
                metadata=row["metadata"],
                document_id=row["document_id"],
                document_title=row["document_title"],
                file_name=row["file_name"],
                sparse_score=normalized,
                final_score=normalized,
            ))

        return results

    def _rrf_fusion(
        self,
        dense_results: list[RetrievalResult],
        sparse_results: list[RetrievalResult],
        top_k: int,
        k: int = 60,
    ) -> list[RetrievalResult]:
        """Reciprocal Rank Fusion for combining dense and sparse results."""
        # Create rank maps
        dense_ranks = {r.chunk_id: i + 1 for i, r in enumerate(dense_results)}
        sparse_ranks = {r.chunk_id: i + 1 for i, r in enumerate(sparse_results)}

        # All unique chunk IDs
        all_ids = set(dense_ranks.keys()) | set(sparse_ranks.keys())

        # Calculate RRF scores
        fused = []
        for chunk_id in all_ids:
            dense_rank = dense_ranks.get(chunk_id)
            sparse_rank = sparse_ranks.get(chunk_id)

            rrf_score = 0.0
            if dense_rank:
                rrf_score += 1.0 / (k + dense_rank)
            if sparse_rank:
                rrf_score += 1.0 / (k + sparse_rank)

            # Get result object (prefer dense for metadata)
            result_obj = next((r for r in dense_results if r.chunk_id == chunk_id), None)
            if not result_obj:
                result_obj = next((r for r in sparse_results if r.chunk_id == chunk_id), None)

            if result_obj:
                fused.append(RetrievalResult(
                    chunk_id=result_obj.chunk_id,
                    content=result_obj.content,
                    chunk_index=result_obj.chunk_index,
                    metadata=result_obj.metadata,
                    document_id=result_obj.document_id,
                    document_title=result_obj.document_title,
                    file_name=result_obj.file_name,
                    dense_score=result_obj.dense_score,
                    sparse_score=result_obj.sparse_score,
                    rrf_score=rrf_score,
                    final_score=rrf_score,
                ))

        # Sort by RRF score
        fused.sort(key=lambda x: x.rrf_score, reverse=True)

        return fused[:top_k]

    # ============================================================
    # RERANKING
    # ============================================================

    async def _rerank_results(
        self,
        query: str,
        results: list[RetrievalResult],
        top_k: int,
    ) -> list[RetrievalResult]:
        """Rerank results using cross-encoder."""
        if not results:
            return []

        # Try Cohere rerank if available
        try:
            return await self._rerank_cohere(query, results, top_k)
        except Exception:
            pass

        # Fallback: feature-based reranking
        return self._rerank_features(query, results, top_k)

    async def _rerank_cohere(
        self,
        query: str,
        results: list[RetrievalResult],
        top_k: int,
    ) -> list[RetrievalResult]:
        """Rerank using Cohere Rerank API."""
        provider = ProviderFactory.get_provider("cohere")  # Would need Cohere provider

        # In production, call Cohere rerank API
        # For now, use feature-based
        return self._rerank_features(query, results, top_k)

    def _rerank_features(
        self,
        query: str,
        results: list[RetrievalResult],
        top_k: int,
    ) -> list[RetrievalResult]:
        """Feature-based reranking."""
        query_lower = query.lower()
        query_terms = set(query_lower.split())

        for result in results:
            content_lower = result.content.lower()
            content_terms = set(content_lower.split())

            # Term overlap
            overlap = len(query_terms & content_terms) / max(len(query_terms), 1)

            # Position boost (earlier chunks often more relevant)
            position_boost = 1.0 / (1.0 + result.chunk_index * 0.01)

            # Length normalization (prefer medium-length chunks)
            length = len(result.content)
            length_score = 1.0
            if length < 100:
                length_score = 0.8
            elif length > 2000:
                length_score = 0.9

            # Metadata boost (headers, code blocks, etc.)
            metadata_boost = 1.0
            if result.metadata.get("header"):
                metadata_boost = 1.2
            if result.metadata.get("type") == "code":
                metadata_boost = 1.1

            # Combined rerank score
            result.rerank_score = (
                result.final_score * 0.5 +
                overlap * 0.3 +
                position_boost * 0.1 +
                length_score * 0.05 +
                metadata_boost * 0.05
            )
            result.final_score = result.rerank_score

        # Sort by rerank score
        results.sort(key=lambda x: x.rerank_score, reverse=True)

        return results[:top_k]

    # ============================================================
    # VECTOR INDEX MANAGEMENT
    # ============================================================

    async def create_vector_index(
        self,
        index_type: str = "hnsw",  # hnsw or ivfflat
        m: int = 16,
        ef_construction: int = 64,
        lists: int = 100,
    ) -> dict:
        """Create vector index for similarity search."""
        if index_type == "hnsw":
            sql = f"""
                CREATE INDEX IF NOT EXISTS ix_document_chunks_embedding_hnsw
                ON document_chunks USING hnsw (embedding vector_cosine_ops)
                WITH (m = {m}, ef_construction = {ef_construction});
            """
        else:
            sql = f"""
                CREATE INDEX IF NOT EXISTS ix_document_chunks_embedding_ivfflat
                ON document_chunks USING ivfflat (embedding vector_cosine_ops)
                WITH (lists = {lists});
            """

        await self.session.execute(text(sql))
        await self.session.commit()

        return {"index_type": index_type, "status": "created"}

    async def drop_vector_index(self, index_type: str = "hnsw") -> dict:
        """Drop vector index."""
        if index_type == "hnsw":
            sql = "DROP INDEX IF EXISTS ix_document_chunks_embedding_hnsw;"
        else:
            sql = "DROP INDEX IF EXISTS ix_document_chunks_embedding_ivfflat;"

        await self.session.execute(text(sql))
        await self.session.commit()

        return {"index_type": index_type, "status": "dropped"}

    # ============================================================
    # CITATION TRACKING
    # ============================================================

    def format_citations_for_llm(self, results: list[dict]) -> str:
        """Format retrieval results for LLM context with citations."""
        parts = []
        for i, r in enumerate(results, 1):
            citation_id = f"[{i}]"
            content = r.get("content", "")[:500]
            source = r.get("document_title", "Unknown")
            page = r.get("page")
            section = r.get("section")

            citation_parts = [f"{citation_id} {content}"]
            source_parts = [f"Source: {source}"]
            if page:
                source_parts.append(f"Page: {page}")
            if section:
                source_parts.append(f"Section: {section}")
            citation_parts.append(f"({' | '.join(source_parts)})")

            parts.append(" ".join(citation_parts))

        return "\n\n".join(parts)

    def extract_citations_from_response(
        self, response: str, results: list[dict]
    ) -> list[dict]:
        """Extract citation references from LLM response."""
        import re

        # Find citation markers like [1], [2], etc.
        citations = re.findall(r'\[(\d+)\]', response)
        cited_indices = set(int(c) - 1 for c in citations if c.isdigit())

        cited_results = []
        for idx in cited_indices:
            if 0 <= idx < len(results):
                cited_results.append({
                    "citation_number": idx + 1,
                    "chunk_id": results[idx].get("chunk_id"),
                    "document_id": results[idx].get("document_id"),
                    "document_title": results[idx].get("document_title"),
                    "file_name": results[idx].get("file_name"),
                    "page": results[idx].get("page"),
                    "section": results[idx].get("section"),
                    "similarity": results[idx].get("similarity"),
                })

        return cited_results


# Import at bottom
from datetime import UTC, datetime
from app.services.ingestion.types import IngestionConfig, IngestionStatus