"""
DOCX parser for NexaAI Workspace ingestion pipeline.

Uses python-docx for Word document parsing with table and image support.
"""
import asyncio
from pathlib import Path
from typing import TYPE_CHECKING, Any

from docx import Document as DocxDocument
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.services.ingestion.parsers.base import BaseParser, ParserCapabilities
from app.services.ingestion.types import ParsedContent, PageContent, TableContent, ImageContent, HeaderInfo, CodeBlock

if TYPE_CHECKING:
    from app.models.file import File


class DOCXParser(BaseParser):
    """DOCX parser using python-docx."""

    supported_types = [".docx", ".doc"]
    capabilities = ParserCapabilities(
        can_extract_text=True,
        can_extract_tables=True,
        can_extract_images=True,
        can_extract_headers=True,
        can_extract_metadata=True,
        can_extract_code_blocks=True,
    )

    async def parse(self, file_path: Path, file_obj: "File") -> ParsedContent:
        """Parse DOCX file."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._parse_sync, file_path, file_obj)

    def _parse_sync(self, file_path: Path, file_obj: "File") -> ParsedContent:
        """Synchronous DOCX parsing."""
        doc = DocxDocument(file_path)

        pages = []
        tables = []
        images = []
        headers = []
        code_blocks = []
        full_text_parts = []

        metadata = self._extract_metadata(file_path, file_obj)
        metadata["paragraph_count"] = len(doc.paragraphs)
        metadata["table_count"] = len(doc.tables)

        # Core properties
        core_props = doc.core_properties
        metadata["docx_metadata"] = {
            "title": core_props.title,
            "author": core_props.author,
            "created": core_props.created.isoformat() if core_props.created else None,
            "modified": core_props.modified.isoformat() if core_props.modified else None,
            "subject": core_props.subject,
            "keywords": core_props.keywords,
            "category": core_props.category,
        }

        current_page = 1
        chars_per_page = 3000  # Approximate
        current_page_text = ""
        current_page_chars = 0

        for para_idx, para in enumerate(doc.paragraphs):
            text = para.text
            if not text.strip():
                continue

            # Detect headers
            if para.style.name.startswith("Heading"):
                level = int(para.style.name.replace("Heading", "")) if para.style.name[7:].isdigit() else 1
                headers.append(HeaderInfo(
                    level=min(level, 6),
                    text=text,
                    page_number=current_page,
                    position=para_idx,
                ))

            # Detect code blocks (monospace font or specific style)
            if self._is_code_block(para):
                code_blocks.append(CodeBlock(
                    language=self._detect_code_language(text),
                    code=text,
                    start_line=para_idx,
                    end_line=para_idx,
                ))

            current_page_text += text + "\n"
            current_page_chars += len(text)
            full_text_parts.append(text)

            # Page break approximation
            if current_page_chars >= chars_per_page:
                pages.append(PageContent(
                    page_number=current_page,
                    text=current_page_text.strip(),
                    metadata={"paragraph_count": 1}
                ))
                current_page += 1
                current_page_text = ""
                current_page_chars = 0

        # Add remaining text as last page
        if current_page_text.strip():
            pages.append(PageContent(
                page_number=current_page,
                text=current_page_text.strip(),
                metadata={"paragraph_count": 1}
            ))

        # Extract tables
        if self.config and self.config.extract_tables:
            for table_idx, table in enumerate(doc.tables):
                table_data = self._extract_table(table)
                if table_data:
                    headers_row = table_data[0] if table_data else None
                    data_rows = table_data[1:] if len(table_data) > 1 else []
                    tables.append(TableContent(
                        data=data_rows,
                        headers=headers_row,
                        page_number=None,
                        metadata={"table_index": table_idx}
                    ))

        # Extract images
        if self.config and self.config.extract_images:
            for rel_idx, rel in enumerate(doc.part.rels.values()):
                if "image" in rel.target_ref:
                    images.append(ImageContent(
                        description=f"Image {rel_idx + 1}",
                        page_number=None,
                        metadata={
                            "content_type": rel.target_ref.content_type,
                            "partname": str(rel.target_ref.partname),
                        }
                    ))

        full_text = "\n\n".join(full_text_parts)
        metadata["token_count"] = self._estimate_tokens(full_text)
        metadata["char_count"] = len(full_text)

        return ParsedContent(
            text=full_text,
            metadata=metadata,
            pages=pages,
            tables=tables,
            images=images,
            headers=headers,
            code_blocks=code_blocks,
        )

    def _extract_table(self, table: Table) -> list[list[str]]:
        """Extract table data as list of rows."""
        data = []
        for row in table.rows:
            row_data = []
            for cell in row.cells:
                cell_text = cell.text.strip()
                row_data.append(cell_text)
            data.append(row_data)
        return data

    def _is_code_block(self, para: Paragraph) -> bool:
        """Check if paragraph is a code block."""
        # Check for monospace font
        for run in para.runs:
            if run.font and run.font.name:
                font_name = run.font.name.lower()
                if any(mono in font_name for mono in ["consolas", "courier", "monospace", "code"]):
                    return True

        # Check style name
        style_name = para.style.name.lower()
        if "code" in style_name or "monospace" in style_name:
            return True

        return False

    def _detect_code_language(self, text: str) -> str:
        """Detect programming language from code text."""
        text_lower = text.lower()

        # Python indicators
        if any(kw in text_lower for kw in ["def ", "import ", "from ", "class ", "async def", "await ", "print("]):
            return "python"

        # JavaScript/TypeScript
        if any(kw in text_lower for kw in ["function ", "const ", "let ", "var ", "=>", "console.log", "import ", "export "]):
            if any(ts in text_lower for ts in [": string", ": number", ": boolean", "interface ", "type "]):
                return "typescript"
            return "javascript"

        # SQL
        if any(kw in text_lower for kw in ["select ", "from ", "where ", "join ", "insert ", "update ", "delete "]):
            return "sql"

        # JSON
        if text.strip().startswith("{") and text.strip().endswith("}"):
            return "json"

        # YAML
        if ": " in text and not any(kw in text_lower for kw in ["def ", "function ", "const "]):
            return "yaml"

        return "text"