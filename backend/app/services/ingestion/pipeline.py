"""
Ingestion pipeline orchestration for NexaAI Workspace.

Coordinates the full document ingestion flow:
detect → parse → chunk → embed → store
"""
import asyncio
import structlog
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Awaitable
from uuid import UUID

from app.services.ingestion.detect import file_type_detector
from app.services.ingestion.parsers import get_parser_for_file
from app.services.ingestion.chunking import get_chunker, ChunkingResult
from app.services.ingestion.types import (
    FileType,
    IngestionConfig,
    IngestionStatus,
    IngestionProgress,
    IngestionResult,
    ParsedContent,
    DocumentChunk,
)
from app.services.embedding_service import embedding_service

if TYPE_CHECKING:
    from app.models.file import File
    from app.models.document import Document, DocumentChunk as DBDocumentChunk
    from sqlalchemy.ext.asyncio import AsyncSession


logger = structlog.get_logger(__name__)


class IngestionPipeline:
    """
    Orchestrates the document ingestion pipeline.

    Steps:
    1. Detect file type
    2. Parse file content
    3. Chunk text
    4. Generate embeddings
    5. Store in database
    """

    def __init__(
        self,
        session: "AsyncSession",
        workspace_id: UUID,
        config: IngestionConfig | None = None,
        progress_callback: Callable[[IngestionProgress], Awaitable[None]] | None = None,
    ):
        self.session = session
        self.workspace_id = workspace_id
        self.config = config or IngestionConfig()
        self.progress_callback = progress_callback

    async def run(self, file_obj: "File", file_path: Path) -> IngestionResult:
        """
        Run the full ingestion pipeline for a file.

        Args:
            file_obj: File model instance
            file_path: Path to the file on disk

        Returns:
            IngestionResult with outcome
        """
        start_time = time.time()
        file_id = file_obj.id

        # Initialize progress
        progress = IngestionProgress(
            file_id=file_id,
            status=IngestionStatus.PENDING,
            current_step="initializing",
            total_steps=5,
            completed_steps=0,
        )

        try:
            # Step 1: Detect
            await self._update_progress(progress, IngestionStatus.DETECTING, "detecting", 1)
            file_type = await self._detect_file_type(file_obj, file_path)

            # Get type-specific config
            type_config = file_type_detector.get_ingestion_config(file_type)
            # Merge with provided config
            config = self._merge_configs(self.config, type_config)

            # Step 2: Parse
            await self._update_progress(progress, IngestionStatus.PARSING, "parsing", 2)
            parsed_content = await self._parse_file(file_obj, file_path, file_type, config)

            # Step 3: Chunk
            await self._update_progress(progress, IngestionStatus.CHUNKING, "chunking", 3)
            chunking_result = await self._chunk_content(parsed_content, file_type, config)

            # Step 4: Embed
            await self._update_progress(progress, IngestionStatus.EMBEDDING, "embedding", 4)
            embedded_chunks = await self._embed_chunks(chunking_result.chunks, config)

            # Step 5: Store
            await self._update_progress(progress, IngestionStatus.STOREING, "storing", 5)
            document_id = await self._store_results(
                file_obj, file_type, parsed_content, embedded_chunks, config
            )

            processing_time = int((time.time() - start_time) * 1000)

            result = IngestionResult(
                file_id=file_id,
                document_id=document_id,
                status=IngestionStatus.COMPLETED,
                chunks_created=chunking_result.total_chunks,
                chunks_embedded=len(embedded_chunks),
                total_tokens=chunking_result.total_tokens,
                processing_time_ms=processing_time,
                metadata={
                    "file_type": file_type.value,
                    "chunking_strategy": config.chunking_strategy.value,
                    "embedding_provider": config.embedding_provider,
                },
            )

            await self._update_progress(
                progress, IngestionStatus.COMPLETED, "completed", 5, metadata=result.metadata
            )

            logger.info(
                "ingestion_completed",
                file_id=str(file_id),
                document_id=str(document_id) if document_id else None,
                chunks=result.chunks_created,
                tokens=result.total_tokens,
                time_ms=processing_time,
            )

            return result

        except Exception as e:
            processing_time = int((time.time() - start_time) * 1000)
            logger.error("ingestion_failed", file_id=str(file_id), error=str(e), exc_info=True)

            result = IngestionResult(
                file_id=file_id,
                status=IngestionStatus.FAILED,
                processing_time_ms=processing_time,
                error=str(e),
            )

            await self._update_progress(
                progress, IngestionStatus.FAILED, "failed", progress.completed_steps, error=str(e)
            )

            return result

    async def _detect_file_type(self, file_obj: "File", file_path: Path) -> FileType:
        """Detect file type."""
        return file_type_detector.detect_from_file(file_obj)

    async def _parse_file(
        self, file_obj: "File", file_path: Path, file_type: FileType, config: IngestionConfig
    ) -> ParsedContent:
        """Parse file using appropriate parser."""
        parser = get_parser_for_file(file_path, config)
        return await parser.parse(file_path, file_obj)

    async def _chunk_content(
        self, parsed: ParsedContent, file_type: FileType, config: IngestionConfig
    ) -> ChunkingResult:
        """Chunk parsed content."""
        # Determine language for code chunking
        language = None
        if file_type in (FileType.PYTHON, FileType.JAVASCRIPT, FileType.TYPESCRIPT):
            language = file_type.value

        chunker = get_chunker(config.chunking_strategy, config, language)
        return chunker.chunk(parsed.text, parsed.metadata)

    async def _embed_chunks(
        self, chunks: list[DocumentChunk], config: IngestionConfig
    ) -> list[DocumentChunk]:
        """Generate embeddings for chunks."""
        # Extract texts
        texts = [chunk.content for chunk in chunks]

        # Generate embeddings in batch
        try:
            embeddings = await embedding_service.embed_texts(
                texts=texts,
                provider=config.embedding_provider,
                model=config.embedding_model,
            )

            # Attach embeddings to chunks
            for chunk, embedding in zip(chunks, embeddings):
                chunk.embedding = embedding

            return chunks

        except Exception as e:
            logger.warning("embedding_failed", error=str(e))
            # Return chunks without embeddings
            return chunks

    async def _store_results(
        self,
        file_obj: "File",
        file_type: FileType,
        parsed: ParsedContent,
        chunks: list[DocumentChunk],
        config: IngestionConfig,
    ) -> UUID | None:
        """Store document and chunks in database."""
        from app.models.file import Document, DocumentChunk as DBDocumentChunk, DocumentStatus, ChunkingStrategy

        # Create Document record
        document = Document(
            file_id=file_obj.id,
            workspace_id=self.workspace_id,
            title=parsed.metadata.get("title") or file_obj.filename,
            language=parsed.metadata.get("language", "en"),
            chunking_strategy=config.chunking_strategy,
            chunk_size=config.chunk_size,
            chunk_overlap=config.chunk_overlap,
            status=DocumentStatus.INDEXED,
            page_count=len(parsed.pages) if parsed.pages else 0,
            char_count=parsed.metadata.get("char_count", len(parsed.text)),
            token_count=parsed.metadata.get("token_count", 0),
            chunk_count=len(chunks),
            embedded_chunk_count=sum(1 for c in chunks if c.embedding is not None),
            embedding_model=config.embedding_model or "auto",
            embedding_dimension=config.embedding_dimension,
            embedding_provider=config.embedding_provider,
            metadata={
                "file_type": file_type.value,
                "parser_metadata": parsed.metadata,
                "headers_count": len(parsed.headers) if parsed.headers else 0,
                "tables_count": len(parsed.tables) if parsed.tables else 0,
                "images_count": len(parsed.images) if parsed.images else 0,
                "code_blocks_count": len(parsed.code_blocks) if parsed.code_blocks else 0,
            },
        )

        self.session.add(document)
        await self.session.flush()  # Get document ID

        # Create DocumentChunk records
        for chunk in chunks:
            db_chunk = DBDocumentChunk(
                document_id=document.id,
                workspace_id=self.workspace_id,
                content=chunk.content,
                chunk_index=chunk.chunk_index,
                token_count=chunk.token_count,
                char_start=chunk.char_start,
                char_end=chunk.char_end,
                embedding=chunk.embedding,
                metadata={
                    **chunk.metadata,
                    "document_title": document.title,
                    "file_name": file_obj.filename,
                },
            )
            self.session.add(db_chunk)

        await self.session.commit()

        return document.id

    def _merge_configs(self, base: IngestionConfig, override: IngestionConfig) -> IngestionConfig:
        """Merge two configs, override takes precedence."""
        merged = IngestionConfig(
            # Parsing
            extract_images=override.extract_images or base.extract_images,
            extract_tables=override.extract_tables or base.extract_tables,
            extract_code_blocks=override.extract_code_blocks or base.extract_code_blocks,
            preserve_formatting=override.preserve_formatting or base.preserve_formatting,

            # Chunking
            chunking_strategy=override.chunking_strategy or base.chunking_strategy,
            chunk_size=override.chunk_size or base.chunk_size,
            chunk_overlap=override.chunk_overlap or base.chunk_overlap,
            min_chunk_size=override.min_chunk_size or base.min_chunk_size,

            # Embedding
            embedding_provider=override.embedding_provider or base.embedding_provider,
            embedding_model=override.embedding_model or base.embedding_model,
            embedding_dimension=override.embedding_dimension or base.embedding_dimension,

            # Storage
            store_raw_text=override.store_raw_text or base.store_raw_text,
            create_search_index=override.create_search_index or base.create_search_index,

            # Processing
            max_file_size_mb=override.max_file_size_mb or base.max_file_size_mb,
            timeout_seconds=override.timeout_seconds or base.timeout_seconds,
        )
        return merged

    async def _update_progress(
        self,
        progress: IngestionProgress,
        status: IngestionStatus,
        step: str,
        completed: int,
        error: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Update and callback progress."""
        progress.status = status
        progress.current_step = step
        progress.completed_steps = completed
        progress.updated_at = datetime.now(UTC)
        if error:
            progress.error = error
        if metadata:
            progress.metadata.update(metadata)

        if self.progress_callback:
            try:
                await self.progress_callback(progress)
            except Exception as e:
                logger.warning("progress_callback_failed", error=str(e))


# Import at bottom to avoid circular imports
from datetime import UTC, datetime