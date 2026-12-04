"""
Parsers package for NexaAI Workspace ingestion pipeline.

Exports all available file parsers and the parser registry.
"""
from app.services.ingestion.parsers.base import BaseParser, ParserCapabilities, TextParser
from app.services.ingestion.parsers.code_parser import (
    CodeParser,
    PythonParser,
    JavaScriptParser,
    TypeScriptParser,
    PARSER_REGISTRY,
    get_parser_for_file,
)

__all__ = [
    "BaseParser",
    "ParserCapabilities",
    "TextParser",
    "CodeParser",
    "PythonParser",
    "JavaScriptParser",
    "TypeScriptParser",
    "PARSER_REGISTRY",
    "get_parser_for_file",
]