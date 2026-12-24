"""
Ingestion types and data models for NexaAI Workspace.

Defines the data structures used throughout the document ingestion pipeline.
"""
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum as PyEnum
from typing import TYPE_CHECKING, Any, Optional

if TYPE_CHECKING:
    from app.models.file import File


class FileType(str, PyEnum):
    """Supported file types for ingestion."""

    PDF = "pdf"
    DOCX = "docx"
    TXT = "txt"
    MARKDOWN = "markdown"
    HTML = "html"
    CSV = "csv"
    XLSX = "xlsx"
    JSON = "json"
    PPTX = "pptx"
    PYTHON = "python"
    JAVASCRIPT = "javascript"
    TYPESCRIPT = "typescript"
    OTHER = "other"


class IngestionStatus(str, PyEnum):
    """Ingestion pipeline status."""

    PENDING = "pending"
    DETECTING = "detecting"
    PARSING = "parsing"
    CHUNKING = "chunking"
    EMBEDDING = "embedding"
    STORING = "storing"
    COMPLETED = "completed"
    FAILED = "failed"


class ChunkingStrategy(str, PyEnum):
    """Text chunking strategies."""

    FIXED_SIZE = "fixed_size"
    RECURSIVE = "recursive"
    SEMANTIC = "semantic"
    MARKDOWN = "markdown"
    CODE = "code"
    SENTENCE = "sentence"
    PARAGRAPH = "paragraph"


@dataclass
class ParsedContent:
    """Result of file parsing."""

    text: str
    metadata: dict[str, Any] = field(default_factory=dict)
    pages: list["PageContent"] | None = None
    tables: list["TableContent"] | None = None
    images: list["ImageContent"] | None = None
    code_blocks: list["CodeBlock"] | None = None
    headers: list["HeaderInfo"] | None = None


@dataclass
class PageContent:
    """Content from a single page."""

    page_number: int
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class TableContent:
    """Extracted table data."""

    data: list[list[str]]
    headers: list[str] | None = None
    page_number: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ImageContent:
    """Extracted image information."""

    description: str
    page_number: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class CodeBlock:
    """Extracted code block."""

    language: str
    code: str
    start_line: int | None = None
    end_line: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class HeaderInfo:
    """Document header/structure information."""

    level: int
    text: str
    page_number: int | None = None
    position: int = 0


@dataclass
class DocumentChunk:
    """A chunk of document text with metadata."""

    content: str
    chunk_index: int
    token_count: int
    char_start: int | None = None
    char_end: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    embedding: list[float] | None = None


@dataclass
class IngestionProgress:
    """Progress tracking for ingestion pipeline."""

    file_id: uuid.UUID
    status: IngestionStatus
    current_step: str
    total_steps: int
    completed_steps: int
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def progress_percent(self) -> float:
        if self.total_steps == 0:
            return 0.0
        return (self.completed_steps / self.total_steps) * 100


@dataclass
class IngestionResult:
    """Final result of ingestion pipeline."""

    file_id: uuid.UUID
    document_id: uuid.UUID | None = None
    status: IngestionStatus = IngestionStatus.COMPLETED
    chunks_created: int = 0
    chunks_embedded: int = 0
    total_tokens: int = 0
    processing_time_ms: int = 0
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class IngestionConfig:
    """Configuration for ingestion pipeline."""

    # Parsing
    extract_images: bool = False
    extract_tables: bool = True
    extract_code_blocks: bool = True
    preserve_formatting: bool = False

    # Chunking
    chunking_strategy: ChunkingStrategy = ChunkingStrategy.RECURSIVE
    chunk_size: int = 1000
    chunk_overlap: int = 200
    min_chunk_size: int = 100

    # Embedding
    embedding_provider: str = "auto"
    embedding_model: str | None = None
    embedding_dimension: int = 1536

    # Storage
    store_raw_text: bool = True
    create_search_index: bool = True

    # Processing
    max_file_size_mb: int = 100
    timeout_seconds: int = 300


# Default configurations for different file types
DEFAULT_CONFIGS: dict[FileType, IngestionConfig] = {
    FileType.PDF: IngestionConfig(
        extract_tables=True,
        extract_images=True,
        chunking_strategy=ChunkingStrategy.RECURSIVE,
        chunk_size=1000,
        chunk_overlap=200,
    ),
    FileType.DOCX: IngestionConfig(
        extract_tables=True,
        extract_images=True,
        chunking_strategy=ChunkingStrategy.RECURSIVE,
        chunk_size=1000,
        chunk_overlap=200,
    ),
    FileType.MARKDOWN: IngestionConfig(
        chunking_strategy=ChunkingStrategy.MARKDOWN,
        chunk_size=1500,
        chunk_overlap=100,
    ),
    FileType.HTML: IngestionConfig(
        chunking_strategy=ChunkingStrategy.RECURSIVE,
        chunk_size=1000,
        chunk_overlap=200,
    ),
    FileType.CSV: IngestionConfig(
        chunking_strategy=ChunkingStrategy.FIXED_SIZE,
        chunk_size=500,
        chunk_overlap=50,
    ),
    FileType.XLSX: IngestionConfig(
        chunking_strategy=ChunkingStrategy.FIXED_SIZE,
        chunk_size=500,
        chunk_overlap=50,
    ),
    FileType.JSON: IngestionConfig(
        chunking_strategy=ChunkingStrategy.FIXED_SIZE,
        chunk_size=1000,
        chunk_overlap=100,
    ),
    FileType.PYTHON: IngestionConfig(
        extract_code_blocks=True,
        chunking_strategy=ChunkingStrategy.CODE,
        chunk_size=1500,
        chunk_overlap=100,
    ),
    FileType.JAVASCRIPT: IngestionConfig(
        extract_code_blocks=True,
        chunking_strategy=ChunkingStrategy.CODE,
        chunk_size=1500,
        chunk_overlap=100,
    ),
    FileType.TYPESCRIPT: IngestionConfig(
        extract_code_blocks=True,
        chunking_strategy=ChunkingStrategy.CODE,
        chunk_size=1500,
        chunk_overlap=100,
    ),
}