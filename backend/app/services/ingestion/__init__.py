"""
Ingestion package for NexaAI Workspace.

Provides document ingestion pipeline with:
- File type detection
- Multi-format parsing (PDF, DOCX, HTML, Markdown, Code, etc.)
- Multiple chunking strategies
- Embedding generation
- Vector storage
"""
from app.services.ingestion.detect import file_type_detector, FileTypeDetector
from app.services.ingestion.parsers import get_parser_for_file, BaseParser, PARSER_REGISTRY
from app.services.ingestion.chunking import get_chunker, BaseChunker, ChunkingResult
from app.services.ingestion.pipeline import IngestionPipeline
from app.services.ingestion.types import (
    FileType,
    IngestionStatus,
    ChunkingStrategy,
    ParsedContent,
    DocumentChunk,
    IngestionConfig,
    IngestionProgress,
    IngestionResult,
    PageContent,
    TableContent,
    ImageContent,
    CodeBlock,
    HeaderInfo,
    DEFAULT_CONFIGS,
)

__all__ = [
    # Detection
    "file_type_detector",
    "FileTypeDetector",
    # Parsers
    "get_parser_for_file",
    "BaseParser",
    "PARSER_REGISTRY",
    # Chunking
    "get_chunker",
    "BaseChunker",
    "ChunkingResult",
    # Pipeline
    "IngestionPipeline",
    # Types
    "FileType",
    "IngestionStatus",
    "ChunkingStrategy",
    "ParsedContent",
    "DocumentChunk",
    "IngestionConfig",
    "IngestionProgress",
    "IngestionResult",
    "PageContent",
    "TableContent",
    "ImageContent",
    "CodeBlock",
    "HeaderInfo",
    "DEFAULT_CONFIGS",
]