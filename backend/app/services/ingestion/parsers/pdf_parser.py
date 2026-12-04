"""
PDF parser for NexaAI Workspace ingestion pipeline.

Uses PyMuPDF (fitz) for high-quality PDF text extraction,
table detection, and image extraction.
"""
import asyncio
from pathlib import Path
from typing import TYPE_CHECKING, Any

import fitz  # PyMuPDF

from app.services.ingestion.parsers.base import BaseParser, ParserCapabilities
from app.services.ingestion.types import ParsedContent, PageContent, TableContent, ImageContent, HeaderInfo

if TYPE_CHECKING:
    from app.models.file import File


class PDFParser(BaseParser):
    """PDF parser using PyMuPDF."""

    supported_types = [".pdf"]
    capabilities = ParserCapabilities(
        can_extract_text=True,
        can_extract_tables=True,
        can_extract_images=True,
        can_extract_headers=True,
        can_extract_metadata=True,
    )

    async def parse(self, file_path: Path, file_obj: "File") -> ParsedContent:
        """Parse PDF file."""
        # Run in thread pool to avoid blocking
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._parse_sync, file_path, file_obj)

    def _parse_sync(self, file_path: Path, file_obj: "File") -> ParsedContent:
        """Synchronous PDF parsing."""
        doc = fitz.open(file_path)
        try:
            pages = []
            tables = []
            images = []
            headers = []
            full_text_parts = []

            metadata = self._extract_metadata(file_path, file_obj)
            metadata["page_count"] = doc.page_count
            metadata["is_encrypted"] = doc.is_encrypted
            metadata["pdf_metadata"] = doc.metadata or {}

            for page_num in range(doc.page_count):
                page = doc[page_num]

                # Extract text with structure
                text = page.get_text("text")
                full_text_parts.append(text)

                # Page content
                pages.append(PageContent(
                    page_number=page_num + 1,
                    text=text,
                    metadata={
                        "rotation": page.rotation,
                        "mediabox": list(page.mediabox),
                    }
                ))

                # Extract tables
                if self.config and self.config.extract_tables:
                    page_tables = self._extract_tables(page, page_num + 1)
                    tables.extend(page_tables)

                # Extract images
                if self.config and self.config.extract_images:
                    page_images = self._extract_images(page, doc, page_num + 1)
                    images.extend(page_images)

                # Extract headers/structure
                if self.capabilities.can_extract_headers:
                    page_headers = self._extract_headers(page, page_num + 1)
                    headers.extend(page_headers)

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
            )
        finally:
            doc.close()

    def _extract_tables(self, page: fitz.Page, page_num: int) -> list[TableContent]:
        """Extract tables from PDF page."""
        tables = []
        try:
            # PyMuPDF v1.23+ has find_tables()
            if hasattr(page, "find_tables"):
                found_tables = page.find_tables()
                for table in found_tables:
                    table_data = table.extract()
                    if table_data and len(table_data) > 1:
                        headers = table_data[0] if table_data else None
                        data = table_data[1:] if len(table_data) > 1 else []
                        tables.append(TableContent(
                            data=data,
                            headers=headers,
                            page_number=page_num,
                            metadata={
                                "bbox": list(table.bbox),
                                "rows": len(table_data),
                                "cols": len(table_data[0]) if table_data else 0,
                            }
                        ))
        except Exception:
            pass  # Table extraction is best-effort
        return tables

    def _extract_images(self, page: fitz.Page, doc: fitz.Document, page_num: int) -> list[ImageContent]:
        """Extract image information from PDF page."""
        images = []
        try:
            image_list = page.get_images(full=True)
            for img_index, img in enumerate(image_list):
                xref = img[0]
                try:
                    pix = fitz.Pixmap(doc, xref)
                    if pix.n < 5:  # GRAY or RGB
                        images.append(ImageContent(
                            description=f"Image {img_index + 1} on page {page_num}",
                            page_number=page_num,
                            metadata={
                                "xref": xref,
                                "width": pix.width,
                                "height": pix.height,
                                "colorspace": str(pix.colorspace) if pix.colorspace else "unknown",
                            }
                        ))
                except Exception:
                    pass
        except Exception:
            pass
        return images

    def _extract_headers(self, page: fitz.Page, page_num: int) -> list[HeaderInfo]:
        """Extract header/structure information from PDF page."""
        headers = []
        try:
            # Get text with font info
            blocks = page.get_text("dict")["blocks"]
            for block in blocks:
                if "lines" in block:
                    for line in block["lines"]:
                        for span in line["spans"]:
                            text = span["text"].strip()
                            if text and span["size"] > 12:  # Likely a header
                                # Determine header level from font size
                                size = span["size"]
                                if size > 20:
                                    level = 1
                                elif size > 16:
                                    level = 2
                                elif size > 13:
                                    level = 3
                                else:
                                    level = 4

                                headers.append(HeaderInfo(
                                    level=level,
                                    text=text,
                                    page_number=page_num,
                                    position=int(span["bbox"][1]),  # y position
                                ))
        except Exception:
            pass
        return headers


# Alternative parser using pdfplumber for better table extraction
class PDFPlumberParser(BaseParser):
    """Alternative PDF parser using pdfplumber (better tables)."""

    supported_types = [".pdf"]
    capabilities = ParserCapabilities(
        can_extract_text=True,
        can_extract_tables=True,
        can_extract_images=False,
        can_extract_headers=True,
        can_extract_metadata=True,
    )

    async def parse(self, file_path: Path, file_obj: "File") -> ParsedContent:
        """Parse PDF using pdfplumber."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._parse_sync, file_path, file_obj)

    def _parse_sync(self, file_path: Path, file_obj: "File") -> ParsedContent:
        """Synchronous parsing with pdfplumber."""
        import pdfplumber

        pages = []
        tables = []
        full_text_parts = []

        metadata = self._extract_metadata(file_path, file_obj)

        with pdfplumber.open(file_path) as pdf:
            metadata["page_count"] = len(pdf.pages)
            metadata["pdf_metadata"] = pdf.metadata or {}

            for page_num, page in enumerate(pdf.pages):
                # Extract text
                text = page.extract_text() or ""
                full_text_parts.append(text)

                pages.append(PageContent(
                    page_number=page_num + 1,
                    text=text,
                    metadata={"rotation": page.rotation}
                ))

                # Extract tables (pdfplumber is excellent at this)
                if self.config and self.config.extract_tables:
                    page_tables = page.extract_tables()
                    for table_idx, table_data in enumerate(page_tables):
                        if table_data and len(table_data) > 1:
                            headers = table_data[0]
                            data = table_data[1:]
                            tables.append(TableContent(
                                data=data,
                                headers=headers,
                                page_number=page_num + 1,
                                metadata={"table_index": table_idx}
                            ))

        full_text = "\n\n".join(full_text_parts)
        metadata["token_count"] = self._estimate_tokens(full_text)

        return ParsedContent(
            text=full_text,
            metadata=metadata,
            pages=pages,
            tables=tables,
        )