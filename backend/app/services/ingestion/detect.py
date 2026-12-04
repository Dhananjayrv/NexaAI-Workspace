"""
File type detection for NexaAI Workspace ingestion pipeline.

Detects file types using magic bytes, extensions, and content analysis.
"""
import magic
import mimetypes
from pathlib import Path
from typing import TYPE_CHECKING

from app.services.ingestion.types import FileType, IngestionConfig, DEFAULT_CONFIGS

if TYPE_CHECKING:
    from app.models.file import File


# Magic byte signatures for common file types
MAGIC_SIGNATURES: dict[bytes, FileType] = {
    b"%PDF": FileType.PDF,
    b"PK\x03\x04": FileType.DOCX,  # Also XLSX, PPTX - need further detection
    b"\xd0\xcf\x11\xe0": FileType.DOCX,  # Old Office format
    b"\xff\xd8\xff": FileType.OTHER,  # JPEG
    b"\x89PNG\r\n\x1a\n": FileType.OTHER,  # PNG
    b"GIF87a": FileType.OTHER,
    b"GIF89a": FileType.OTHER,
    b"RIFF": FileType.OTHER,  # WEBP, AVI
    b"ID3": FileType.OTHER,  # MP3
    b"\x1f\x8b": FileType.OTHER,  # GZIP
}


# Extension to FileType mapping
EXTENSION_MAP: dict[str, FileType] = {
    # Documents
    ".pdf": FileType.PDF,
    ".docx": FileType.DOCX,
    ".doc": FileType.DOCX,
    ".txt": FileType.TXT,
    ".md": FileType.MARKDOWN,
    ".markdown": FileType.MARKDOWN,
    ".html": FileType.HTML,
    ".htm": FileType.HTML,
    ".csv": FileType.CSV,
    ".xlsx": FileType.XLSX,
    ".xls": FileType.XLSX,
    ".json": FileType.JSON,
    ".pptx": FileType.PPTX,
    ".ppt": FileType.PPTX,
    # Code
    ".py": FileType.PYTHON,
    ".js": FileType.JAVASCRIPT,
    ".jsx": FileType.JAVASCRIPT,
    ".ts": FileType.TYPESCRIPT,
    ".tsx": FileType.TYPESCRIPT,
    ".java": FileType.OTHER,
    ".cpp": FileType.OTHER,
    ".c": FileType.OTHER,
    ".cs": FileType.OTHER,
    ".go": FileType.OTHER,
    ".rs": FileType.OTHER,
    ".rb": FileType.OTHER,
    ".php": FileType.OTHER,
    ".swift": FileType.OTHER,
    ".kt": FileType.OTHER,
    ".scala": FileType.OTHER,
    ".r": FileType.OTHER,
    ".sql": FileType.OTHER,
    ".sh": FileType.OTHER,
    ".yaml": FileType.OTHER,
    ".yml": FileType.OTHER,
    ".toml": FileType.OTHER,
    ".ini": FileType.OTHER,
    ".cfg": FileType.OTHER,
    ".conf": FileType.OTHER,
}


# MIME type to FileType mapping
MIME_TYPE_MAP: dict[str, FileType] = {
    "application/pdf": FileType.PDF,
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": FileType.DOCX,
    "application/msword": FileType.DOCX,
    "text/plain": FileType.TXT,
    "text/markdown": FileType.MARKDOWN,
    "text/html": FileType.HTML,
    "text/csv": FileType.CSV,
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": FileType.XLSX,
    "application/vnd.ms-excel": FileType.XLSX,
    "application/json": FileType.JSON,
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": FileType.PPTX,
    "application/vnd.ms-powerpoint": FileType.PPTX,
    "text/x-python": FileType.PYTHON,
    "application/javascript": FileType.JAVASCRIPT,
    "text/javascript": FileType.JAVASCRIPT,
    "application/typescript": FileType.TYPESCRIPT,
    "text/typescript": FileType.TYPESCRIPT,
}


class FileTypeDetector:
    """
    Detects file types using multiple methods:
    1. Magic bytes (most reliable)
    2. File extension
    3. MIME type
    4. Content analysis (for ambiguous cases)
    """

    def __init__(self):
        self._magic = magic.Magic(mime=True)
        self._magic_desc = magic.Magic()

    def detect_from_bytes(self, content: bytes) -> FileType:
        """
        Detect file type from raw bytes using magic signatures.

        Args:
            content: File content bytes (at least first 8KB)

        Returns:
            Detected FileType
        """
        # Check magic signatures
        for signature, file_type in MAGIC_SIGNATURES.items():
            if content.startswith(signature):
                # Special handling for ZIP-based formats
                if file_type == FileType.DOCX and content.startswith(b"PK\x03\x04"):
                    return self._detect_office_format(content)

                return file_type

        # Try python-magic for MIME detection
        try:
            mime_type = self._magic.from_buffer(content[:8192])
            if mime_type in MIME_TYPE_MAP:
                return MIME_TYPE_MAP[mime_type]
        except Exception:
            pass

        # Try content-based detection for text files
        return self._detect_text_content(content)

    def _detect_office_format(self, content: bytes) -> FileType:
        """Detect specific Office format from ZIP content."""
        # Check for specific files in the ZIP
        content_str = content[:8192].decode("latin-1", errors="ignore")

        if "[Content_Types].xml" in content_str:
            if "word/" in content_str:
                return FileType.DOCX
            elif "xl/" in content_str:
                return FileType.XLSX
            elif "ppt/" in content_str:
                return FileType.PPTX

        return FileType.DOCX  # Default

    def _detect_text_content(self, content: bytes) -> FileType:
        """Detect text-based file types from content."""
        try:
            text = content[:8192].decode("utf-8", errors="ignore")

            # Check for code patterns
            if self._is_python(text):
                return FileType.PYTHON
            elif self._is_javascript(text):
                return FileType.JAVASCRIPT
            elif self._is_typescript(text):
                return FileType.TYPESCRIPT
            elif self._is_json(text):
                return FileType.JSON
            elif self._is_csv(text):
                return FileType.CSV
            elif self._is_markdown(text):
                return FileType.MARKDOWN
            elif self._is_html(text):
                return FileType.HTML
            else:
                return FileType.TXT
        except Exception:
            return FileType.OTHER

    def _is_python(self, text: str) -> bool:
        """Check if content appears to be Python code."""
        python_indicators = [
            "import ",
            "from ",
            "def ",
            "class ",
            "if __name__ == ",
            "#!/usr/bin/env python",
            "print(",
            "async def",
            "await ",
        ]
        return any(indicator in text for indicator in python_indicators)

    def _is_javascript(self, text: str) -> bool:
        """Check if content appears to be JavaScript code."""
        js_indicators = [
            "function ",
            "const ",
            "let ",
            "var ",
            "=>",
            "console.log",
            "require(",
            "import ",
            "export ",
            "async function",
            "await ",
        ]
        return any(indicator in text for indicator in js_indicators)

    def _is_typescript(self, text: str) -> bool:
        """Check if content appears to be TypeScript code."""
        ts_indicators = [
            "interface ",
            "type ",
            ": string",
            ": number",
            ": boolean",
            "export interface",
            "export type",
            "namespace ",
            "declare ",
        ]
        return any(indicator in text for indicator in ts_indicators) or self._is_javascript(text)

    def _is_json(self, text: str) -> bool:
        """Check if content appears to be JSON."""
        text = text.strip()
        return (text.startswith("{") and text.endswith("}")) or (
            text.startswith("[") and text.endswith("]")
        )

    def _is_csv(self, text: str) -> bool:
        """Check if content appears to be CSV."""
        lines = text.split("\n")[:5]
        if len(lines) < 2:
            return False

        # Check for consistent delimiters
        delimiters = [",", ";", "\t", "|"]
        for delim in delimiters:
            counts = [line.count(delim) for line in lines if line.strip()]
            if counts and len(set(counts)) == 1 and counts[0] > 0:
                return True
        return False

    def _is_markdown(self, text: str) -> bool:
        """Check if content appears to be Markdown."""
        md_indicators = [
            "# ",
            "## ",
            "### ",
            "- ",
            "* ",
            "1. ",
            "[",
            "](",
            "```",
            "**",
            "__",
        ]
        return sum(1 for indicator in md_indicators if indicator in text) >= 3

    def _is_html(self, text: str) -> bool:
        """Check if content appears to be HTML."""
        html_indicators = [
            "<html",
            "<body",
            "<div",
            "<p>",
            "<h1>",
            "<!DOCTYPE",
            "<head>",
            "<title>",
        ]
        return any(indicator in text.lower() for indicator in html_indicators)

    def detect_from_path(self, path: str | Path) -> FileType:
        """
        Detect file type from file path/extension.

        Args:
            path: File path

        Returns:
            Detected FileType
        """
        path = Path(path)
        suffix = path.suffix.lower()

        if suffix in EXTENSION_MAP:
            return EXTENSION_MAP[suffix]

        # Try MIME type from extension
        mime_type, _ = mimetypes.guess_type(str(path))
        if mime_type and mime_type in MIME_TYPE_MAP:
            return MIME_TYPE_MAP[mime_type]

        return FileType.OTHER

    def detect_from_file(self, file_obj: "File") -> FileType:
        """
        Detect file type from File model.

        Args:
            file_obj: File model instance

        Returns:
            Detected FileType
        """
        # Use stored file_type if available and not OTHER
        if file_obj.file_type != FileType.OTHER:
            return file_obj.file_type

        # Fallback to extension
        return self.detect_from_path(file_obj.filename)

    def get_ingestion_config(self, file_type: FileType) -> IngestionConfig:
        """Get default ingestion config for file type."""
        return DEFAULT_CONFIGS.get(file_type, IngestionConfig())


# Global detector instance
file_type_detector = FileTypeDetector()