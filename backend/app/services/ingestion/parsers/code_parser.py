"""
Code parser for NexaAI Workspace ingestion pipeline.

Provides AST-aware parsing for multiple programming languages
with function/class extraction and intelligent chunking.
"""
import asyncio
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

from app.services.ingestion.parsers.base import BaseParser, ParserCapabilities, TextParser
from app.services.ingestion.types import ParsedContent, PageContent, CodeBlock, HeaderInfo

if TYPE_CHECKING:
    from app.models.file import File


class CodeParser(TextParser):
    """Base code parser with language-specific enhancements."""

    capabilities = ParserCapabilities(
        can_extract_text=True,
        can_extract_code_blocks=True,
        can_extract_headers=True,
        can_extract_metadata=True,
    )

    # Language-specific patterns
    FUNCTION_PATTERNS: dict[str, str] = {}
    CLASS_PATTERNS: dict[str, str] = {}
    IMPORT_PATTERNS: dict[str, str] = {}

    def __init__(self, config: "IngestionConfig | None" = None, language: str = "text"):
        super().__init__(config)
        self.language = language

    async def parse(self, file_path: Path, file_obj: "File") -> ParsedContent:
        """Parse code file with structure extraction."""
        text = await self._read_with_encoding(file_path)

        # Extract code structure
        functions = self._extract_functions(text)
        classes = self._extract_classes(text)
        imports = self._extract_imports(text)
        code_blocks = self._extract_code_blocks(text, functions, classes)

        # Extract headers (functions/classes as headers)
        headers = []
        for func in functions:
            headers.append(HeaderInfo(
                level=2,
                text=f"function {func['name']}",
                position=func["start"],
            ))
        for cls in classes:
            headers.append(HeaderInfo(
                level=2,
                text=f"class {cls['name']}",
                position=cls["start"],
            ))

        metadata = self._extract_metadata(file_path, file_obj)
        metadata["token_count"] = self._estimate_tokens(text)
        metadata["language"] = self.language
        metadata["function_count"] = len(functions)
        metadata["class_count"] = len(classes)
        metadata["import_count"] = len(imports)
        metadata["line_count"] = len(text.splitlines())

        # Create pages
        pages = self._create_pages(text)

        return ParsedContent(
            text=text,
            metadata=metadata,
            pages=pages,
            headers=headers,
            code_blocks=code_blocks,
        )

    def _extract_functions(self, text: str) -> list[dict]:
        """Extract function definitions."""
        pattern = self.FUNCTION_PATTERNS.get(self.language)
        if not pattern:
            return []

        functions = []
        for match in re.finditer(pattern, text, re.MULTILINE):
            functions.append({
                "name": match.group(1) if match.groups() else "unknown",
                "start": match.start(),
                "end": match.end(),
                "signature": match.group(0)[:200],
            })
        return functions

    def _extract_classes(self, text: str) -> list[dict]:
        """Extract class definitions."""
        pattern = self.CLASS_PATTERNS.get(self.language)
        if not pattern:
            return []

        classes = []
        for match in re.finditer(pattern, text, re.MULTILINE):
            classes.append({
                "name": match.group(1) if match.groups() else "unknown",
                "start": match.start(),
                "end": match.end(),
                "signature": match.group(0)[:200],
            })
        return classes

    def _extract_imports(self, text: str) -> list[dict]:
        """Extract import statements."""
        pattern = self.IMPORT_PATTERNS.get(self.language)
        if not pattern:
            return []

        imports = []
        for match in re.finditer(pattern, text, re.MULTILINE):
            imports.append({
                "statement": match.group(0),
                "position": match.start(),
            })
        return imports

    def _extract_code_blocks(
        self, text: str, functions: list[dict], classes: list[dict]
    ) -> list[CodeBlock]:
        """Extract significant code blocks."""
        blocks = []

        # Add functions as code blocks
        for func in functions:
            # Extract the full function body (simplified)
            body_start = func["end"]
            body_end = self._find_block_end(text, body_start)
            code = text[func["start"]:body_end]

            blocks.append(CodeBlock(
                language=self.language,
                code=code,
                start_line=text[:func["start"]].count("\n"),
                end_line=text[:body_end].count("\n"),
                metadata={"type": "function", "name": func["name"]}
            ))

        # Add classes as code blocks
        for cls in classes:
            body_start = cls["end"]
            body_end = self._find_block_end(text, body_start)
            code = text[cls["start"]:body_end]

            blocks.append(CodeBlock(
                language=self.language,
                code=code,
                start_line=text[:cls["start"]].count("\n"),
                end_line=text[:body_end].count("\n"),
                metadata={"type": "class", "name": cls["name"]}
            ))

        return blocks

    def _find_block_end(self, text: str, start: int) -> int:
        """Find end of code block (simplified - by indentation)."""
        lines = text[start:].split("\n")
        if not lines:
            return start

        # Find base indentation
        base_indent = None
        for line in lines[1:]:
            if line.strip():
                base_indent = len(line) - len(line.lstrip())
                break

        if base_indent is None:
            return start + len(lines[0])

        # Find first line with less indentation
        for i, line in enumerate(lines[1:], 1):
            if line.strip() and (len(line) - len(line.lstrip())) < base_indent:
                return start + sum(len(l) + 1 for l in lines[:i])

        return start + len("\n".join(lines))


class PythonParser(CodeParser):
    """Python code parser with AST support."""

    supported_types = [".py", ".pyw", ".pyi"]
    FUNCTION_PATTERNS = {
        "python": r"^\s*(?:async\s+)?def\s+(\w+)\s*\(",
    }
    CLASS_PATTERNS = {
        "python": r"^\s*class\s+(\w+)\s*[\(:]",
    }
    IMPORT_PATTERNS = {
        "python": r"^\s*(?:from\s+\S+\s+)?import\s+.+$",
    }

    def __init__(self, config: "IngestionConfig | None" = None):
        super().__init__(config, language="python")

    async def parse(self, file_path: Path, file_obj: "File") -> ParsedContent:
        """Parse Python file with AST for better accuracy."""
        text = await self._read_with_encoding(file_path)

        # Try AST parsing for more accurate extraction
        functions = []
        classes = []
        imports = []

        try:
            import ast
            tree = ast.parse(text)

            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    functions.append({
                        "name": node.name,
                        "start": node.lineno,
                        "end": node.end_lineno or node.lineno,
                        "args": [arg.arg for arg in node.args.args],
                        "decorators": [self._get_decorator_name(d) for d in node.decorator_list],
                        "is_async": isinstance(node, ast.AsyncFunctionDef),
                    })
                elif isinstance(node, ast.ClassDef):
                    classes.append({
                        "name": node.name,
                        "start": node.lineno,
                        "end": node.end_lineno or node.lineno,
                        "bases": [self._get_name(base) for base in node.bases],
                        "decorators": [self._get_decorator_name(d) for d in node.decorator_list],
                    })
                elif isinstance(node, (ast.Import, ast.ImportFrom)):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            imports.append(f"import {alias.name}")
                    else:
                        module = node.module or ""
                        for alias in node.names:
                            imports.append(f"from {module} import {alias.name}")

        except SyntaxError:
            # Fall back to regex
            functions = self._extract_functions(text)
            classes = self._extract_classes(text)
            imports = self._extract_imports(text)

        # Build code blocks from AST info
        code_blocks = []
        lines = text.split("\n")

        for func in functions:
            start_idx = func["start"] - 1
            end_idx = func.get("end", start_idx)
            code = "\n".join(lines[start_idx:end_idx])
            code_blocks.append(CodeBlock(
                language="python",
                code=code,
                start_line=func["start"],
                end_line=end_idx,
                metadata={
                    "type": "function",
                    "name": func["name"],
                    "args": func.get("args", []),
                    "is_async": func.get("is_async", False),
                    "decorators": func.get("decorators", []),
                }
            ))

        for cls in classes:
            start_idx = cls["start"] - 1
            end_idx = cls.get("end", start_idx)
            code = "\n".join(lines[start_idx:end_idx])
            code_blocks.append(CodeBlock(
                language="python",
                code=code,
                start_line=cls["start"],
                end_line=end_idx,
                metadata={
                    "type": "class",
                    "name": cls["name"],
                    "bases": cls.get("bases", []),
                    "decorators": cls.get("decorators", []),
                }
            ))

        # Headers from AST
        headers = []
        for func in functions:
            headers.append(HeaderInfo(
                level=3,
                text=f"def {func['name']}({', '.join(func.get('args', []))})",
                position=func["start"],
            ))
        for cls in classes:
            headers.append(HeaderInfo(
                level=2,
                text=f"class {cls['name']}",
                position=cls["start"],
            ))

        metadata = self._extract_metadata(file_path, file_obj)
        metadata["token_count"] = self._estimate_tokens(text)
        metadata["language"] = "python"
        metadata["function_count"] = len(functions)
        metadata["class_count"] = len(classes)
        metadata["import_count"] = len(imports)
        metadata["line_count"] = len(lines)

        pages = self._create_pages(text)

        return ParsedContent(
            text=text,
            metadata=metadata,
            pages=pages,
            headers=headers,
            code_blocks=code_blocks,
        )

    def _get_decorator_name(self, node: ast.AST) -> str:
        """Get decorator name from AST node."""
        if isinstance(node, ast.Name):
            return node.id
        elif isinstance(node, ast.Call):
            return self._get_decorator_name(node.func)
        elif isinstance(node, ast.Attribute):
            return node.attr
        return "unknown"

    def _get_name(self, node: ast.AST) -> str:
        """Get name from AST node."""
        if isinstance(node, ast.Name):
            return node.id
        elif isinstance(node, ast.Attribute):
            return f"{self._get_name(node.value)}.{node.attr}"
        return "unknown"


class JavaScriptParser(CodeParser):
    """JavaScript/TypeScript code parser."""

    supported_types = [".js", ".jsx", ".mjs", ".cjs"]
    FUNCTION_PATTERNS = {
        "javascript": r"^\s*(?:export\s+)?(?:async\s+)?function\s+(\w+)\s*\(",
    }
    CLASS_PATTERNS = {
        "javascript": r"^\s*(?:export\s+)?class\s+(\w+)",
    }
    IMPORT_PATTERNS = {
        "javascript": r"^\s*import\s+.+\s+from\s+['\"].+['\"]",
    }

    def __init__(self, config: "IngestionConfig | None" = None):
        super().__init__(config, language="javascript")


class TypeScriptParser(CodeParser):
    """TypeScript code parser."""

    supported_types = [".ts", ".tsx"]
    FUNCTION_PATTERNS = {
        "typescript": r"^\s*(?:export\s+)?(?:async\s+)?function\s+(\w+)\s*\(",
    }
    CLASS_PATTERNS = {
        "typescript": r"^\s*(?:export\s+)?class\s+(\w+)",
    }
    IMPORT_PATTERNS = {
        "typescript": r"^\s*import\s+.+\s+from\s+['\"].+['\"]",
    }

    def __init__(self, config: "IngestionConfig | None" = None):
        super().__init__(config, language="typescript")


# Language parser registry
PARSER_REGISTRY: dict[str, type[BaseParser]] = {
    ".pdf": "pdf_parser.PDFParser",
    ".docx": "docx_parser.DOCXParser",
    ".doc": "docx_parser.DOCXParser",
    ".txt": "text_parser.PlainTextParser",
    ".md": "text_parser.MarkdownParser",
    ".markdown": "text_parser.MarkdownParser",
    ".html": "text_parser.HTMLParser",
    ".htm": "text_parser.HTMLParser",
    ".csv": "text_parser.CSVParser",
    ".tsv": "text_parser.CSVParser",
    ".json": "text_parser.JSONParser",
    ".jsonl": "text_parser.JSONParser",
    ".ndjson": "text_parser.JSONParser",
    ".xlsx": "text_parser.XLSXParser",
    ".xls": "text_parser.XLSXParser",
    ".pptx": "text_parser.PPTXParser",
    ".ppt": "text_parser.PPTXParser",
    ".py": "code_parser.PythonParser",
    ".pyw": "code_parser.PythonParser",
    ".pyi": "code_parser.PythonParser",
    ".js": "code_parser.JavaScriptParser",
    ".jsx": "code_parser.JavaScriptParser",
    ".mjs": "code_parser.JavaScriptParser",
    ".cjs": "code_parser.JavaScriptParser",
    ".ts": "code_parser.TypeScriptParser",
    ".tsx": "code_parser.TypeScriptParser",
}


def get_parser_for_file(file_path: Path | str, config: "IngestionConfig | None" = None) -> BaseParser:
    """Get appropriate parser for file based on extension."""
    from importlib import import_module

    path = Path(file_path)
    suffix = path.suffix.lower()

    parser_spec = PARSER_REGISTRY.get(suffix)
    if not parser_spec:
        return PlainTextParser(config)

    module_name, class_name = parser_spec.rsplit(".", 1)
    module = import_module(f"app.services.ingestion.parsers.{module_name}")
    parser_class = getattr(module, class_name)
    return parser_class(config)