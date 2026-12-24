"""
Text, Markdown, and Code parsers for NexaAI Workspace ingestion pipeline.
"""
import asyncio
import json
import csv
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

import markdown_it
from markdown_it import MarkdownIt
from bs4 import BeautifulSoup

from app.services.ingestion.parsers.base import BaseParser, ParserCapabilities, TextParser
from app.services.ingestion.types import ParsedContent, PageContent, HeaderInfo, CodeBlock, TableContent

if TYPE_CHECKING:
    from app.models.file import File


class PlainTextParser(TextParser):
    """Plain text file parser."""

    supported_types = [".txt", ".text", ".log"]


class MarkdownParser(BaseParser):
    """Markdown parser with header and code block extraction."""

    supported_types = [".md", ".markdown", ".mdown", ".mkd"]
    capabilities = ParserCapabilities(
        can_extract_text=True,
        can_extract_headers=True,
        can_extract_code_blocks=True,
        can_extract_metadata=True,
    )

    def __init__(self, config: "IngestionConfig | None" = None):
        super().__init__(config)
        self.md = MarkdownIt()

    async def parse(self, file_path: Path, file_obj: "File") -> ParsedContent:
        """Parse Markdown file."""
        text = await self._read_with_encoding(file_path)

        # Parse with markdown-it for structure
        tokens = self.md.parse(text)

        headers = []
        code_blocks = []
        full_text_parts = []

        # Extract headers and code blocks from tokens
        for token in tokens:
            if token.type == "heading_open":
                level = int(token.tag[1])  # h1 -> 1, h2 -> 2, etc.
                # Next token should be inline with text
            elif token.type == "fence" and token.info:
                code_blocks.append(CodeBlock(
                    language=token.info.strip(),
                    code=token.content,
                    metadata={"line": token.map[0] if token.map else None}
                ))

        # Also use regex for headers (simpler)
        for match in re.finditer(r'^(#{1,6})\s+(.+)$', text, re.MULTILINE):
            level = len(match.group(1))
            header_text = match.group(2).strip()
            headers.append(HeaderInfo(
                level=level,
                text=header_text,
                position=match.start(),
            ))

        # Extract code blocks with regex too
        for match in re.finditer(r'```(\w+)?\n(.*?)\n```', text, re.DOTALL):
            language = match.group(1) or "text"
            code = match.group(2)
            code_blocks.append(CodeBlock(
                language=language,
                code=code,
                metadata={"position": match.start()}
            ))

        metadata = self._extract_metadata(file_path, file_obj)
        metadata["token_count"] = self._estimate_tokens(text)
        metadata["header_count"] = len(headers)
        metadata["code_block_count"] = len(code_blocks)

        # Create pages (approximate)
        pages = self._create_pages(text)

        return ParsedContent(
            text=text,
            metadata=metadata,
            pages=pages,
            headers=headers,
            code_blocks=code_blocks,
        )

    def _create_pages(self, text: str, chars_per_page: int = 3000) -> list[PageContent]:
        """Split text into approximate pages."""
        pages = []
        for i in range(0, len(text), chars_per_page):
            page_text = text[i:i + chars_per_page]
            pages.append(PageContent(
                page_number=len(pages) + 1,
                text=page_text,
                metadata={"char_start": i, "char_end": i + len(page_text)}
            ))
        return pages if pages else [PageContent(page_number=1, text=text, metadata={})]


class HTMLParser(BaseParser):
    """HTML parser with structure extraction."""

    supported_types = [".html", ".htm", ".xhtml"]
    capabilities = ParserCapabilities(
        can_extract_text=True,
        can_extract_headers=True,
        can_extract_tables=True,
        can_extract_code_blocks=True,
        can_extract_metadata=True,
        can_extract_images=True,
    )

    async def parse(self, file_path: Path, file_obj: "File") -> ParsedContent:
        """Parse HTML file."""
        text = await self._read_with_encoding(file_path)

        soup = BeautifulSoup(text, "html.parser")

        # Remove script and style elements
        for elem in soup(["script", "style", "noscript"]):
            elem.decompose()

        # Extract text
        clean_text = soup.get_text(separator="\n", strip=True)

        # Extract headers
        headers = []
        for i, tag in enumerate(soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])):
            level = int(tag.name[1])
            headers.append(HeaderInfo(
                level=level,
                text=tag.get_text(strip=True),
                position=i,
            ))

        # Extract tables
        tables = []
        for table_idx, table in enumerate(soup.find_all("table")):
            table_data = []
            headers_row = None

            rows = table.find_all("tr")
            for row_idx, row in enumerate(rows):
                cells = row.find_all(["td", "th"])
                row_data = [cell.get_text(strip=True) for cell in cells]
                if row_idx == 0 and row.find("th"):
                    headers_row = row_data
                else:
                    table_data.append(row_data)

            if table_data or headers_row:
                tables.append(TableContent(
                    data=table_data,
                    headers=headers_row,
                    metadata={"table_index": table_idx}
                ))

        # Extract code blocks
        code_blocks = []
        for code_idx, code_tag in enumerate(soup.find_all(["code", "pre"])):
            code_text = code_tag.get_text()
            if len(code_text.strip()) > 10:  # Only substantial code blocks
                # Try to detect language from class
                language = "text"
                if code_tag.get("class"):
                    for cls in code_tag.get("class"):
                        if cls.startswith("language-"):
                            language = cls[9:]
                            break

                code_blocks.append(CodeBlock(
                    language=language,
                    code=code_text,
                    metadata={"tag": code_tag.name, "index": code_idx}
                ))

        # Extract images
        images = []
        for img_idx, img in enumerate(soup.find_all("img")):
            images.append(ImageContent(
                description=img.get("alt", f"Image {img_idx + 1}"),
                metadata={
                    "src": img.get("src", ""),
                    "title": img.get("title", ""),
                }
            ))

        metadata = self._extract_metadata(file_path, file_obj)
        metadata["token_count"] = self._estimate_tokens(clean_text)
        metadata["header_count"] = len(headers)
        metadata["table_count"] = len(tables)
        metadata["code_block_count"] = len(code_blocks)
        metadata["image_count"] = len(images)

        pages = self._create_pages(clean_text)

        return ParsedContent(
            text=clean_text,
            metadata=metadata,
            pages=pages,
            headers=headers,
            tables=tables,
            code_blocks=code_blocks,
            images=images,
        )

    def _create_pages(self, text: str, chars_per_page: int = 3000) -> list[PageContent]:
        pages = []
        for i in range(0, len(text), chars_per_page):
            page_text = text[i:i + chars_per_page]
            pages.append(PageContent(
                page_number=len(pages) + 1,
                text=page_text,
                metadata={"char_start": i, "char_end": i + len(page_text)}
            ))
        return pages if pages else [PageContent(page_number=1, text=text, metadata={})]


class CSVParser(BaseParser):
    """CSV parser with table extraction."""

    supported_types = [".csv", ".tsv"]
    capabilities = ParserCapabilities(
        can_extract_text=True,
        can_extract_tables=True,
        can_extract_metadata=True,
    )

    async def parse(self, file_path: Path, file_obj: "File") -> ParsedContent:
        """Parse CSV file."""
        text = await self._read_with_encoding(file_path)

        # Detect delimiter
        delimiter = self._detect_delimiter(text)

        # Parse CSV
        rows = list(csv.reader(text.splitlines(), delimiter=delimiter))

        if not rows:
            return ParsedContent(text="", metadata=self._extract_metadata(file_path, file_obj))

        headers = rows[0] if rows else []
        data = rows[1:] if len(rows) > 1 else []

        # Create text representation
        text_parts = [", ".join(headers)] if headers else []
        text_parts.extend([", ".join(row) for row in data])
        full_text = "\n".join(text_parts)

        tables = []
        if headers or data:
            tables.append(TableContent(
                data=data,
                headers=headers,
                metadata={"delimiter": delimiter, "row_count": len(data)}
            ))

        metadata = self._extract_metadata(file_path, file_obj)
        metadata["token_count"] = self._estimate_tokens(full_text)
        metadata["row_count"] = len(data)
        metadata["column_count"] = len(headers)
        metadata["delimiter"] = delimiter

        return ParsedContent(
            text=full_text,
            metadata=metadata,
            tables=tables,
        )

    def _detect_delimiter(self, text: str) -> str:
        """Detect CSV delimiter."""
        sample = text[:1024]
        delimiters = [",", ";", "\t", "|", ":"]

        # Use csv.Sniffer
        try:
            sniffer = csv.Sniffer()
            dialect = sniffer.sniff(sample, delimiters=delimiters)
            return dialect.delimiter
        except Exception:
            # Fallback: count delimiters in first few lines
            lines = sample.split("\n")[:5]
            best_delim = ","
            best_score = 0
            for delim in delimiters:
                counts = [line.count(delim) for line in lines if line.strip()]
                if counts and len(set(counts)) == 1 and counts[0] > best_score:
                    best_score = counts[0]
                    best_delim = delim
            return best_delim


class JSONParser(BaseParser):
    """JSON parser with structure preservation."""

    supported_types = [".json", ".jsonl", ".ndjson"]
    capabilities = ParserCapabilities(
        can_extract_text=True,
        can_extract_metadata=True,
    )

    async def parse(self, file_path: Path, file_obj: "File") -> ParsedContent:
        """Parse JSON file."""
        text = await self._read_with_encoding(file_path)

        try:
            # Try parsing as single JSON
            data = json.loads(text)
            formatted_text = json.dumps(data, indent=2, ensure_ascii=False)
        except json.JSONDecodeError:
            # Try JSONL (newline-delimited JSON)
            lines = text.strip().split("\n")
            objects = []
            for line in lines:
                line = line.strip()
                if line:
                    try:
                        objects.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass
            formatted_text = "\n".join(json.dumps(obj, indent=2, ensure_ascii=False) for obj in objects)
            data = objects

        metadata = self._extract_metadata(file_path, file_obj)
        metadata["token_count"] = self._estimate_tokens(formatted_text)
        metadata["object_count"] = len(data) if isinstance(data, list) else 1
        metadata["is_jsonl"] = isinstance(data, list) and len(data) > 1

        return ParsedContent(
            text=formatted_text,
            metadata=metadata,
        )


class XLSXParser(BaseParser):
    """Excel XLSX parser."""

    supported_types = [".xlsx", ".xls"]
    capabilities = ParserCapabilities(
        can_extract_text=True,
        can_extract_tables=True,
        can_extract_metadata=True,
    )

    async def parse(self, file_path: Path, file_obj: "File") -> ParsedContent:
        """Parse Excel file."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._parse_sync, file_path, file_obj)

    def _parse_sync(self, file_path: Path, file_obj: "File") -> ParsedContent:
        """Synchronous Excel parsing."""
        import openpyxl

        wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)

        all_text_parts = []
        tables = []
        metadata = self._extract_metadata(file_path, file_obj)
        metadata["sheet_names"] = wb.sheetnames
        metadata["sheet_count"] = len(wb.sheetnames)

        total_rows = 0

        for sheet_idx, sheet_name in enumerate(wb.sheetnames):
            ws = wb[sheet_name]

            sheet_data = []
            headers = None

            for row_idx, row in enumerate(ws.iter_rows(values_only=True)):
                # Skip empty rows
                if all(cell is None for cell in row):
                    continue

                row_data = [str(cell) if cell is not None else "" for cell in row]

                if row_idx == 0:
                    headers = row_data
                else:
                    sheet_data.append(row_data)

                total_rows += 1

            if headers or sheet_data:
                # Text representation
                if headers:
                    all_text_parts.append(f"Sheet: {sheet_name}")
                    all_text_parts.append(" | ".join(headers))
                for row in sheet_data:
                    all_text_parts.append(" | ".join(row))
                all_text_parts.append("")  # Blank line between sheets

                tables.append(TableContent(
                    data=sheet_data,
                    headers=headers,
                    metadata={"sheet_name": sheet_name, "sheet_index": sheet_idx}
                ))

        wb.close()

        full_text = "\n".join(all_text_parts)
        metadata["token_count"] = self._estimate_tokens(full_text)
        metadata["total_rows"] = total_rows

        return ParsedContent(
            text=full_text,
            metadata=metadata,
            tables=tables,
        )


class PPTXParser(BaseParser):
    """PowerPoint PPTX parser."""

    supported_types = [".pptx", ".ppt"]
    capabilities = ParserCapabilities(
        can_extract_text=True,
        can_extract_images=True,
        can_extract_metadata=True,
    )

    async def parse(self, file_path: Path, file_obj: "File") -> ParsedContent:
        """Parse PowerPoint file."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._parse_sync, file_path, file_obj)

    def _parse_sync(self, file_path: Path, file_obj: "File") -> ParsedContent:
        """Synchronous PowerPoint parsing."""
        from pptx import Presentation

        prs = Presentation(file_path)

        all_text_parts = []
        images = []
        metadata = self._extract_metadata(file_path, file_obj)
        metadata["slide_count"] = len(prs.slides)

        for slide_idx, slide in enumerate(prs.slides):
            slide_text_parts = [f"Slide {slide_idx + 1}"]

            for shape in slide.shapes:
                if shape.has_text_frame:
                    for paragraph in shape.text_frame.paragraphs:
                        text = paragraph.text.strip()
                        if text:
                            slide_text_parts.append(text)

                # Extract images
                if shape.shape_type == 13:  # Picture
                    try:
                        image = shape.image
                        images.append(ImageContent(
                            description=f"Image on slide {slide_idx + 1}",
                            metadata={
                                "content_type": image.content_type,
                                "size": len(image.blob),
                            }
                        ))
                    except Exception:
                        pass

            if len(slide_text_parts) > 1:
                all_text_parts.append("\n".join(slide_text_parts))

        full_text = "\n\n".join(all_text_parts)
        metadata["token_count"] = self._estimate_tokens(full_text)

        return ParsedContent(
            text=full_text,
            metadata=metadata,
            images=images,
        )