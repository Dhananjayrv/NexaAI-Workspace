"""
Base parser interface for NexaAI Workspace ingestion pipeline.

All file parsers should inherit from BaseParser.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from app.models.file import File
    from app.services.ingestion.types import ParsedContent, IngestionConfig


@dataclass
class ParserCapabilities:
    """Capabilities of a parser."""

    can_extract_text: bool = True
    can_extract_tables: bool = False
    can_extract_images: bool = False
    can_extract_code_blocks: bool = False
    can_extract_headers: bool = False
    can_extract_metadata: bool = True
    supported_encodings: list[str] = field(default_factory=lambda: ["utf-8", "latin-1"])


class BaseParser(ABC):
    """Abstract base class for file parsers."""

    # File types this parser supports
    supported_types: list[str] = []

    # Parser capabilities
    capabilities = ParserCapabilities()

    def __init__(self, config: "IngestionConfig | None" = None):
        self.config = config

    @abstractmethod
    async def parse(self, file_path: Path, file_obj: "File") -> "ParsedContent":
        """
        Parse file and extract content.

        Args:
            file_path: Path to the file
            file_obj: File model instance

        Returns:
            ParsedContent with extracted text and metadata
        """
        pass

    async def parse_bytes(self, content: bytes, file_obj: "File") -> "ParsedContent":
        """
        Parse from bytes (for files already in memory).

        Args:
            content: File content bytes
            file_obj: File model instance

        Returns:
            ParsedContent with extracted text and metadata
        """
        import tempfile

        with tempfile.NamedTemporaryFile(delete=False, suffix=Path(file_obj.filename).suffix) as tmp:
            tmp.write(content)
            tmp_path = Path(tmp.name)

        try:
            return await self.parse(tmp_path, file_obj)
        finally:
            tmp_path.unlink(missing_ok=True)

    def _extract_metadata(self, file_path: Path, file_obj: "File") -> dict[str, Any]:
        """Extract basic file metadata."""
        stat = file_path.stat()
        return {
            "filename": file_obj.filename,
            "size_bytes": stat.st_size,
            "extension": file_path.suffix.lower(),
            "content_type": file_obj.content_type,
        }

    def _estimate_tokens(self, text: str) -> int:
        """Rough token estimation (1 token ≈ 4 chars)."""
        return len(text) // 4


class TextParser(BaseParser):
    """Base parser for text-based files."""

    supported_types = [".txt", ".md", ".markdown", ".csv", ".json", ".py", ".js", ".ts", ".jsx", ".tsx"]

    async def parse(self, file_path: Path, file_obj: "File") -> "ParsedContent":
        """Parse text file with encoding detection."""
        text = await self._read_with_encoding(file_path)

        metadata = self._extract_metadata(file_path, file_obj)
        metadata["token_count"] = self._estimate_tokens(text)

        return ParsedContent(text=text, metadata=metadata)

    async def _read_with_encoding(self, file_path: Path) -> str:
        """Read file with encoding detection."""
        for encoding in self.capabilities.supported_encodings:
            try:
                return file_path.read_text(encoding=encoding)
            except UnicodeDecodeError:
                continue

        # Fallback: read with errors='replace'
        return file_path.read_text(encoding="utf-8", errors="replace")