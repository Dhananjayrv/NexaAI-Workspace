"""
Chunking strategies for NexaAI Workspace ingestion pipeline.

Implements multiple chunking strategies:
- Fixed-size character/token chunking
- Recursive character splitting (LangChain-style)
- Semantic boundary detection
- Markdown-aware chunking
- Code-aware (AST-based) chunking
- Sentence-based chunking
- Paragraph-based chunking
"""
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import tiktoken

from app.services.ingestion.types import ChunkingStrategy, DocumentChunk, IngestionConfig

if TYPE_CHECKING:
    from app.services.ingestion.types import ParsedContent


@dataclass
class ChunkingResult:
    """Result of chunking operation."""

    chunks: list[DocumentChunk]
    total_chunks: int
    total_tokens: int
    strategy_used: ChunkingStrategy
    metadata: dict[str, Any] = field(default_factory=dict)


class BaseChunker(ABC):
    """Abstract base class for chunking strategies."""

    def __init__(self, config: IngestionConfig):
        self.config = config
        self.chunk_size = config.chunk_size
        self.chunk_overlap = config.chunk_overlap
        self.min_chunk_size = config.min_chunk_size

        # Initialize tokenizer
        try:
            self.tokenizer = tiktoken.get_encoding("cl100k_base")
        except Exception:
            self.tokenizer = None

    def count_tokens(self, text: str) -> int:
        """Count tokens in text."""
        if self.tokenizer:
            return len(self.tokenizer.encode(text))
        return len(text) // 4  # Rough estimate

    @abstractmethod
    def chunk(self, text: str, metadata: dict[str, Any] | None = None) -> ChunkingResult:
        """Chunk text into pieces."""
        pass

    def _create_chunk(
        self,
        content: str,
        index: int,
        char_start: int | None = None,
        char_end: int | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> DocumentChunk:
        """Create a DocumentChunk with token count."""
        return DocumentChunk(
            content=content,
            chunk_index=index,
            token_count=self.count_tokens(content),
            char_start=char_start,
            char_end=char_end,
            metadata=metadata or {},
        )


class FixedSizeChunker(BaseChunker):
    """Fixed-size character/token chunking with overlap."""

    def chunk(self, text: str, metadata: dict[str, Any] | None = None) -> ChunkingResult:
        chunks = []
        start = 0
        index = 0

        while start < len(text):
            end = min(start + self.chunk_size, len(text))
            chunk_text = text[start:end]

            # Ensure minimum chunk size (except for last chunk)
            if len(chunk_text) < self.min_chunk_size and end < len(text):
                # Try to extend to minimum size
                end = min(start + self.min_chunk_size, len(text))
                chunk_text = text[start:end]

            chunk = self._create_chunk(
                content=chunk_text,
                index=index,
                char_start=start,
                char_end=end,
                metadata=metadata,
            )
            chunks.append(chunk)

            index += 1
            start = end - self.chunk_overlap
            if start < 0:
                start = 0

        total_tokens = sum(c.token_count for c in chunks)
        return ChunkingResult(
            chunks=chunks,
            total_chunks=len(chunks),
            total_tokens=total_tokens,
            strategy_used=ChunkingStrategy.FIXED_SIZE,
            metadata={"chunk_size": self.chunk_size, "overlap": self.chunk_overlap},
        )


class RecursiveChunker(BaseChunker):
    """Recursive character splitting (similar to LangChain's RecursiveCharacterTextSplitter)."""

    def __init__(self, config: IngestionConfig):
        super().__init__(config)
        self.separators = ["\n\n", "\n", ". ", "? ", "! ", "; ", ", ", " ", ""]

    def chunk(self, text: str, metadata: dict[str, Any] | None = None) -> ChunkingResult:
        chunks = self._split_recursive(text, self.separators, 0)
        total_tokens = sum(c.token_count for c in chunks)
        return ChunkingResult(
            chunks=chunks,
            total_chunks=len(chunks),
            total_tokens=total_tokens,
            strategy_used=ChunkingStrategy.RECURSIVE,
            metadata={"separators": self.separators},
        )

    def _split_recursive(
        self, text: str, separators: list[str], start_offset: int
    ) -> list[DocumentChunk]:
        """Recursively split text using separators."""
        if not separators:
            return self._fallback_split(text, start_offset)

        separator = separators[0]
        splits = text.split(separator)

        chunks = []
        current_chunk = ""
        current_start = start_offset
        index = 0

        for i, split in enumerate(splits):
            # Calculate position
            if i == 0:
                split_start = current_start
            else:
                split_start = current_start + len(current_chunk) + len(separator)

            # Check if adding this split would exceed chunk size
            test_chunk = current_chunk + (separator if current_chunk else "") + split

            if self.count_tokens(test_chunk) <= self.chunk_size:
                current_chunk = test_chunk
            else:
                # Current chunk is full, save it
                if current_chunk:
                    chunk = self._create_chunk(
                        content=current_chunk,
                        index=index,
                        char_start=current_start,
                        char_end=current_start + len(current_chunk),
                        metadata=metadata,
                    )
                    chunks.append(chunk)
                    index += 1

                # Start new chunk
                if self.count_tokens(split) > self.chunk_size:
                    # Split is too large, recurse with next separator
                    sub_chunks = self._split_recursive(split, separators[1:], split_start)
                    chunks.extend(sub_chunks)
                    index += len(sub_chunks)
                    current_chunk = ""
                    current_start = split_start + len(split) + len(separator)
                else:
                    current_chunk = split
                    current_start = split_start

        # Don't forget the last chunk
        if current_chunk:
            chunk = self._create_chunk(
                content=current_chunk,
                index=index,
                char_start=current_start,
                char_end=current_start + len(current_chunk),
                metadata=metadata,
            )
            chunks.append(chunk)

        return chunks

    def _fallback_split(self, text: str, start_offset: int) -> list[DocumentChunk]:
        """Fallback to fixed-size splitting."""
        chunks = []
        index = 0
        for i in range(0, len(text), self.chunk_size - self.chunk_overlap):
            chunk_text = text[i:i + self.chunk_size]
            if len(chunk_text) >= self.min_chunk_size or i + self.chunk_size >= len(text):
                chunk = self._create_chunk(
                    content=chunk_text,
                    index=index,
                    char_start=start_offset + i,
                    char_end=start_offset + i + len(chunk_text),
                    metadata=metadata,
                )
                chunks.append(chunk)
                index += 1
        return chunks


class SemanticChunker(BaseChunker):
    """Semantic boundary detection chunking using embeddings (placeholder for future)."""

    def __init__(self, config: IngestionConfig):
        super().__init__(config)
        # In production, would use sentence embeddings to detect semantic boundaries
        self.similarity_threshold = 0.7

    def chunk(self, text: str, metadata: dict[str, Any] | None = None) -> ChunkingResult:
        # For now, fall back to recursive chunking
        # TODO: Implement semantic chunking with sentence embeddings
        recursive_chunker = RecursiveChunker(self.config)
        result = recursive_chunker.chunk(text, metadata)
        result.strategy_used = ChunkingStrategy.SEMANTIC
        return result


class MarkdownChunker(BaseChunker):
    """Markdown-aware chunking that respects header structure."""

    def __init__(self, config: IngestionConfig):
        super().__init__(config)
        self.header_pattern = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)

    def chunk(self, text: str, metadata: dict[str, Any] | None = None) -> ChunkingResult:
        # Find all headers
        headers = list(self.header_pattern.finditer(text))

        if not headers:
            # No headers, fall back to recursive
            recursive_chunker = RecursiveChunker(self.config)
            return recursive_chunker.chunk(text, metadata)

        chunks = []
        index = 0

        for i, header_match in enumerate(headers):
            header_level = len(header_match.group(1))
            header_text = header_match.group(2)
            header_start = header_match.start()

            # Determine section end (next header of same or higher level, or end of text)
            section_end = len(text)
            for next_header in headers[i + 1:]:
                next_level = len(next_header.group(1))
                if next_level <= header_level:
                    section_end = next_header.start()
                    break

            section_text = text[header_start:section_end].strip()

            # If section is too large, split it recursively
            if self.count_tokens(section_text) > self.chunk_size:
                recursive_chunker = RecursiveChunker(self.config)
                sub_result = recursive_chunker.chunk(section_text)
                for sub_chunk in sub_result.chunks:
                    sub_chunk.chunk_index = index
                    sub_chunk.metadata.update({
                        "header": header_text,
                        "header_level": header_level,
                        "is_sub_chunk": True,
                    })
                    chunks.append(sub_chunk)
                    index += 1
            else:
                chunk = self._create_chunk(
                    content=section_text,
                    index=index,
                    char_start=header_start,
                    char_end=section_end,
                    metadata={
                        "header": header_text,
                        "header_level": header_level,
                    },
                )
                chunks.append(chunk)
                index += 1

        # Handle content before first header
        if headers[0].start() > 0:
            pre_text = text[:headers[0].start()].strip()
            if pre_text:
                chunk = self._create_chunk(
                    content=pre_text,
                    index=index,
                    char_start=0,
                    char_end=headers[0].start(),
                    metadata={"header": "Document Start", "header_level": 0},
                )
                chunks.insert(0, chunk)
                index += 1

        total_tokens = sum(c.token_count for c in chunks)
        return ChunkingResult(
            chunks=chunks,
            total_chunks=len(chunks),
            total_tokens=total_tokens,
            strategy_used=ChunkingStrategy.MARKDOWN,
            metadata={"header_count": len(headers)},
        )


class CodeChunker(BaseChunker):
    """Code-aware chunking using AST boundaries."""

    def __init__(self, config: IngestionConfig, language: str = "python"):
        super().__init__(config)
        self.language = language

    def chunk(self, text: str, metadata: dict[str, Any] | None = None) -> ChunkingResult:
        # Try AST-based chunking for supported languages
        if self.language == "python":
            return self._chunk_python(text, metadata)
        elif self.language in ("javascript", "typescript"):
            return self._chunk_js_ts(text, metadata)
        else:
            # Fall back to recursive
            recursive_chunker = RecursiveChunker(self.config)
            result = recursive_chunker.chunk(text, metadata)
            result.strategy_used = ChunkingStrategy.CODE
            return result

    def _chunk_python(self, text: str, metadata: dict[str, Any] | None = None) -> ChunkingResult:
        """Chunk Python code using AST."""
        try:
            import ast
            tree = ast.parse(text)
        except SyntaxError:
            recursive_chunker = RecursiveChunker(self.config)
            result = recursive_chunker.chunk(text, metadata)
            result.strategy_used = ChunkingStrategy.CODE
            return result

        lines = text.split("\n")
        chunks = []
        index = 0

        # Extract top-level definitions (functions, classes)
        definitions = []
        for node in ast.iter_child_nodes(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                start_line = node.lineno - 1
                end_line = (node.end_lineno or node.lineno) - 1
                definitions.append({
                    "type": "function" if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) else "class",
                    "name": node.name,
                    "start": start_line,
                    "end": end_line,
                })

        if not definitions:
            # No top-level definitions, chunk by lines
            return self._chunk_by_lines(text, metadata)

        # Create chunks from definitions
        last_end = 0
        for defn in definitions:
            # Content before this definition
            if defn["start"] > last_end:
                pre_text = "\n".join(lines[last_end:defn["start"]]).strip()
                if pre_text:
                    chunk = self._create_chunk(
                        content=pre_text,
                        index=index,
                        metadata={"type": "module_level", "language": self.language},
                    )
                    chunks.append(chunk)
                    index += 1

            # The definition itself
            def_text = "\n".join(lines[defn["start"]:defn["end"] + 1])
            if self.count_tokens(def_text) > self.chunk_size:
                # Too large, split recursively
                recursive_chunker = RecursiveChunker(self.config)
                sub_result = recursive_chunker.chunk(def_text)
                for sub_chunk in sub_result.chunks:
                    sub_chunk.chunk_index = index
                    sub_chunk.metadata.update({
                        "type": defn["type"],
                        "name": defn["name"],
                        "language": self.language,
                        "is_sub_chunk": True,
                    })
                    chunks.append(sub_chunk)
                    index += 1
            else:
                chunk = self._create_chunk(
                    content=def_text,
                    index=index,
                    metadata={
                        "type": defn["type"],
                        "name": defn["name"],
                        "language": self.language,
                    },
                )
                chunks.append(chunk)
                index += 1

            last_end = defn["end"] + 1

        # Remaining content
        if last_end < len(lines):
            remaining = "\n".join(lines[last_end:]).strip()
            if remaining:
                chunk = self._create_chunk(
                    content=remaining,
                    index=index,
                    metadata={"type": "module_level", "language": self.language},
                )
                chunks.append(chunk)

        total_tokens = sum(c.token_count for c in chunks)
        return ChunkingResult(
            chunks=chunks,
            total_chunks=len(chunks),
            total_tokens=total_tokens,
            strategy_used=ChunkingStrategy.CODE,
            metadata={"definition_count": len(definitions)},
        )

    def _chunk_js_ts(self, text: str, metadata: dict[str, Any] | None = None) -> ChunkingResult:
        """Chunk JavaScript/TypeScript using regex (simplified)."""
        # For JS/TS, we'll use a regex-based approach
        # In production, could use tree-sitter or babel parser
        patterns = [
            (r"^\s*(?:export\s+)?(?:async\s+)?function\s+\w+", "function"),
            (r"^\s*(?:export\s+)?class\s+\w+", "class"),
            (r"^\s*(?:export\s+)?const\s+\w+\s*=\s*(?:async\s+)?\(", "arrow_function"),
        ]

        lines = text.split("\n")
        definitions = []

        for i, line in enumerate(lines):
            for pattern, def_type in patterns:
                if re.match(pattern, line):
                    # Find end of function/class (simplified: by braces)
                    end = self._find_brace_end(lines, i)
                    definitions.append({
                        "type": def_type,
                        "start": i,
                        "end": end,
                        "name": self._extract_name(line),
                    })
                    break

        if not definitions:
            return self._chunk_by_lines(text, metadata)

        # Similar to Python chunking
        chunks = []
        index = 0
        last_end = 0

        for defn in definitions:
            if defn["start"] > last_end:
                pre_text = "\n".join(lines[last_end:defn["start"]]).strip()
                if pre_text:
                    chunk = self._create_chunk(
                        content=pre_text,
                        index=index,
                        metadata={"type": "module_level", "language": self.language},
                    )
                    chunks.append(chunk)
                    index += 1

            def_text = "\n".join(lines[defn["start"]:defn["end"] + 1])
            if self.count_tokens(def_text) > self.chunk_size:
                recursive_chunker = RecursiveChunker(self.config)
                sub_result = recursive_chunker.chunk(def_text)
                for sub_chunk in sub_result.chunks:
                    sub_chunk.chunk_index = index
                    sub_chunk.metadata.update({
                        "type": defn["type"],
                        "name": defn["name"],
                        "language": self.language,
                        "is_sub_chunk": True,
                    })
                    chunks.append(sub_chunk)
                    index += 1
            else:
                chunk = self._create_chunk(
                    content=def_text,
                    index=index,
                    metadata={"type": defn["type"], "name": defn["name"], "language": self.language},
                )
                chunks.append(chunk)
                index += 1

            last_end = defn["end"] + 1

        if last_end < len(lines):
            remaining = "\n".join(lines[last_end:]).strip()
            if remaining:
                chunk = self._create_chunk(
                    content=remaining,
                    index=index,
                    metadata={"type": "module_level", "language": self.language},
                )
                chunks.append(chunk)

        total_tokens = sum(c.token_count for c in chunks)
        return ChunkingResult(
            chunks=chunks,
            total_chunks=len(chunks),
            total_tokens=total_tokens,
            strategy_used=ChunkingStrategy.CODE,
            metadata={"definition_count": len(definitions)},
        )

    def _find_brace_end(self, lines: list[str], start: int) -> int:
        """Find matching closing brace."""
        brace_count = 0
        found_open = False

        for i in range(start, len(lines)):
            line = lines[i]
            for char in line:
                if char == "{":
                    brace_count += 1
                    found_open = True
                elif char == "}":
                    brace_count -= 1
                    if found_open and brace_count == 0:
                        return i
        return min(start + 50, len(lines) - 1)  # Fallback

    def _extract_name(self, line: str) -> str:
        """Extract function/class name from line."""
        # Simplified extraction
        match = re.search(r"(?:function|class|const)\s+(\w+)", line)
        return match.group(1) if match else "anonymous"

    def _chunk_by_lines(self, text: str, metadata: dict[str, Any] | None = None) -> ChunkingResult:
        """Fallback: chunk by line groups."""
        lines = text.split("\n")
        chunks = []
        index = 0

        # Group lines into chunks of ~chunk_size tokens
        current_lines = []
        current_tokens = 0

        for line in lines:
            line_tokens = self.count_tokens(line)
            if current_tokens + line_tokens > self.chunk_size and current_lines:
                chunk_text = "\n".join(current_lines)
                chunk = self._create_chunk(
                    content=chunk_text,
                    index=index,
                    metadata={"type": "lines", "language": self.language},
                )
                chunks.append(chunk)
                index += 1
                current_lines = [line]
                current_tokens = line_tokens
            else:
                current_lines.append(line)
                current_tokens += line_tokens

        if current_lines:
            chunk_text = "\n".join(current_lines)
            chunk = self._create_chunk(
                content=chunk_text,
                index=index,
                metadata={"type": "lines", "language": self.language},
            )
            chunks.append(chunk)

        total_tokens = sum(c.token_count for c in chunks)
        return ChunkingResult(
            chunks=chunks,
            total_chunks=len(chunks),
            total_tokens=total_tokens,
            strategy_used=ChunkingStrategy.CODE,
            metadata={},
        )


class SentenceChunker(BaseChunker):
    """Sentence-boundary chunking."""

    def __init__(self, config: IngestionConfig):
        super().__init__(config)
        # Simple sentence splitter
        self.sentence_endings = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")

    def chunk(self, text: str, metadata: dict[str, Any] | None = None) -> ChunkingResult:
        sentences = self.sentence_endings.split(text)

        chunks = []
        current_chunk = ""
        current_tokens = 0
        index = 0
        char_pos = 0

        for sentence in sentences:
            sentence = sentence.strip()
            if not sentence:
                continue

            sent_tokens = self.count_tokens(sentence)

            if current_tokens + sent_tokens > self.chunk_size and current_chunk:
                chunk = self._create_chunk(
                    content=current_chunk,
                    index=index,
                    char_start=char_pos - len(current_chunk),
                    char_end=char_pos,
                    metadata=metadata,
                )
                chunks.append(chunk)
                index += 1
                current_chunk = sentence
                current_tokens = sent_tokens
            else:
                if current_chunk:
                    current_chunk += " " + sentence
                else:
                    current_chunk = sentence
                current_tokens += sent_tokens

            char_pos += len(sentence) + 1

        if current_chunk:
            chunk = self._create_chunk(
                content=current_chunk,
                index=index,
                char_start=char_pos - len(current_chunk),
                char_end=char_pos,
                metadata=metadata,
            )
            chunks.append(chunk)

        total_tokens = sum(c.token_count for c in chunks)
        return ChunkingResult(
            chunks=chunks,
            total_chunks=len(chunks),
            total_tokens=total_tokens,
            strategy_used=ChunkingStrategy.SENTENCE,
            metadata={"sentence_count": len(sentences)},
        )


class ParagraphChunker(BaseChunker):
    """Paragraph-boundary chunking."""

    def chunk(self, text: str, metadata: dict[str, Any] | None = None) -> ChunkingResult:
        paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]

        chunks = []
        current_chunk = ""
        current_tokens = 0
        index = 0
        char_pos = 0

        for para in paragraphs:
            para_tokens = self.count_tokens(para)

            if current_tokens + para_tokens > self.chunk_size and current_chunk:
                chunk = self._create_chunk(
                    content=current_chunk,
                    index=index,
                    char_start=char_pos - len(current_chunk),
                    char_end=char_pos,
                    metadata=metadata,
                )
                chunks.append(chunk)
                index += 1
                current_chunk = para
                current_tokens = para_tokens
            else:
                if current_chunk:
                    current_chunk += "\n\n" + para
                else:
                    current_chunk = para
                current_tokens += para_tokens

            char_pos += len(para) + 2

        if current_chunk:
            chunk = self._create_chunk(
                content=current_chunk,
                index=index,
                char_start=char_pos - len(current_chunk),
                char_end=char_pos,
                metadata=metadata,
            )
            chunks.append(chunk)

        total_tokens = sum(c.token_count for c in chunks)
        return ChunkingResult(
            chunks=chunks,
            total_chunks=len(chunks),
            total_tokens=total_tokens,
            strategy_used=ChunkingStrategy.PARAGRAPH,
            metadata={"paragraph_count": len(paragraphs)},
        )


# Chunker factory
def get_chunker(strategy: ChunkingStrategy, config: IngestionConfig, language: str | None = None) -> BaseChunker:
    """Get chunker instance for strategy."""
    chunkers = {
        ChunkingStrategy.FIXED_SIZE: FixedSizeChunker,
        ChunkingStrategy.RECURSIVE: RecursiveChunker,
        ChunkingStrategy.SEMANTIC: SemanticChunker,
        ChunkingStrategy.MARKDOWN: MarkdownChunker,
        ChunkingStrategy.CODE: lambda c: CodeChunker(c, language or "python"),
        ChunkingStrategy.SENTENCE: SentenceChunker,
        ChunkingStrategy.PARAGRAPH: ParagraphChunker,
    }

    chunker_class = chunkers.get(strategy, RecursiveChunker)
    return chunker_class(config)