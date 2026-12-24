"""
Unit tests for document ingestion pipeline.

Tests cover:
- Document type detection
- Text extraction from various formats
- Chunking strategies
- Metadata extraction
- Pipeline orchestration
- Error handling
"""
import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch, mock_open
from uuid import uuid4
import io

from app.services.ingestion.pipeline import IngestionPipeline
from app.services.ingestion.detect import DocumentDetector
from app.services.ingestion.chunking import TextChunker, ChunkingStrategy
from app.services.ingestion.types import (
    DocumentType,
    IngestionConfig,
    IngestionResult,
    ExtractedContent,
)
from app.models.file import Document, DocumentChunk, File
from app.services.embedding_service import EmbeddingService
from app.repositories.file_repository import FileRepository


class TestDocumentDetector:
    """Tests for document type detection."""

    @pytest.fixture
    def detector(self) -> DocumentDetector:
        return DocumentDetector()

    @pytest.mark.parametrize("filename,content_type,expected_type", [
        ("document.pdf", "application/pdf", DocumentType.PDF),
        ("report.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", DocumentType.DOCX),
        ("spreadsheet.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", DocumentType.XLSX),
        ("presentation.pptx", "application/vnd.openxmlformats-officedocument.presentationml.presentation", DocumentType.PPTX),
        ("notes.txt", "text/plain", DocumentType.TXT),
        ("page.html", "text/html", DocumentType.HTML),
        ("data.csv", "text/csv", DocumentType.CSV),
        ("document.md", "text/markdown", DocumentType.MARKDOWN),
        ("code.py", "text/x-python", DocumentType.CODE),
        ("unknown.xyz", "application/octet-stream", DocumentType.UNKNOWN),
    ])
    def test_detect_by_filename_and_content_type(
        self, detector: DocumentDetector, filename: str, content_type: str, expected_type: DocumentType
    ):
        """Test document type detection by filename and content type."""
        result = detector.detect(filename=filename, content_type=content_type)
        assert result == expected_type

    @pytest.mark.parametrize("file_bytes,expected_type", [
        (b"%PDF-1.4\n...", DocumentType.PDF),
        (b"PK\x03\x04\x14\x00\x06\x00", DocumentType.DOCX),  # ZIP-based (docx, xlsx, pptx)
        (b"<html><body>Test</body></html>", DocumentType.HTML),
        (b"<?xml version=\"1.0\"?>", DocumentType.XML),
        (b"# Header\n\nContent", DocumentType.MARKDOWN),
        (b"col1,col2\nval1,val2", DocumentType.CSV),
        (b"def hello():\n    print('world')", DocumentType.CODE),
        (b"Plain text content", DocumentType.TXT),
    ])
    def test_detect_by_magic_bytes(
        self, detector: DocumentDetector, file_bytes: bytes, expected_type: DocumentType
    ):
        """Test document type detection by magic bytes."""
        result = detector.detect(content=file_bytes)
        assert result == expected_type

    def test_detect_unknown(self, detector: DocumentDetector):
        """Test detection returns UNKNOWN for unrecognized content."""
        result = detector.detect(content=b"Random binary data \x00\x01\x02")
        assert result == DocumentType.UNKNOWN


class TestTextChunker:
    """Tests for text chunking strategies."""

    @pytest.fixture
    def chunker(self) -> TextChunker:
        return TextChunker()

    def test_chunk_fixed_size(self, chunker: TextChunker):
        """Test fixed-size chunking."""
        text = "A" * 1000
        chunks = chunker.chunk(text, strategy=ChunkingStrategy.FIXED_SIZE, chunk_size=100, overlap=20)
        
        assert len(chunks) == 11  # 1000 / (100 - 20) ≈ 12.5, but last chunk smaller
        assert all(len(c) <= 100 for c in chunks)

    def test_chunk_by_sentences(self, chunker: TextChunker):
        """Test sentence-based chunking."""
        text = "Sentence one. Sentence two. Sentence three. Sentence four. Sentence five."
        chunks = chunker.chunk(text, strategy=ChunkingStrategy.SENTENCE, max_chunk_size=50)
        
        assert len(chunks) > 0
        for chunk in chunks:
            assert chunk.strip().endswith(".")

    def test_chunk_by_paragraphs(self, chunker: TextChunker):
        """Test paragraph-based chunking."""
        text = "Para 1\n\nPara 2\n\nPara 3\n\nPara 4"
        chunks = chunker.chunk(text, strategy=ChunkingStrategy.PARAGRAPH, max_chunk_size=100)
        
        assert len(chunks) == 4
        assert all("Para" in c for c in chunks)

    def test_chunk_by_tokens(self, chunker: TextChunker):
        """Test token-based chunking."""
        text = "This is a test sentence. " * 20
        chunks = chunker.chunk(text, strategy=ChunkingStrategy.TOKEN, max_tokens=50, overlap_tokens=10)
        
        assert len(chunks) > 0
        # Verify approximate token counts

    def test_chunk_recursive(self, chunker: TextChunker):
        """Test recursive chunking (hierarchical)."""
        text = "# Header\n\nParagraph 1.\n\n## Subheader\n\nParagraph 2.\n\nParagraph 3."
        chunks = chunker.chunk(text, strategy=ChunkingStrategy.RECURSIVE, max_chunk_size=200)
        
        assert len(chunks) > 0
        # Should preserve structure

    def test_chunk_markdown_headers(self, chunker: TextChunker):
        """Test markdown-aware chunking."""
        text = "# Title\n\n## Section 1\n\nContent 1.\n\n## Section 2\n\nContent 2."
        chunks = chunker.chunk(text, strategy=ChunkingStrategy.MARKDOWN, max_chunk_size=200)
        
        assert len(chunks) >= 2
        # Each chunk should have header context

    def test_chunk_code(self, chunker: TextChunker):
        """Test code-aware chunking."""
        code = "def func1():\n    pass\n\nclass MyClass:\n    def method(self):\n        pass\n\nfunc1()"
        chunks = chunker.chunk(code, strategy=ChunkingStrategy.CODE, max_chunk_size=100)
        
        assert len(chunks) > 0
        # Should try to keep functions/classes together


class TestIngestionPipeline:
    """Tests for the ingestion pipeline orchestration."""

    @pytest.fixture
    def mock_embedding_service(self) -> MagicMock:
        service = MagicMock(spec=EmbeddingService)
        service.generate_embeddings_batch = AsyncMock()
        return service

    @pytest.fixture
    def mock_file_repo(self) -> MagicMock:
        repo = MagicMock(spec=FileRepository)
        repo.create_document = AsyncMock()
        repo.create_chunks = AsyncMock()
        repo.update_document_status = AsyncMock()
        return repo

    @pytest.fixture
    def pipeline(
        self,
        mock_embedding_service: MagicMock,
        mock_file_repo: MagicMock,
    ) -> IngestionPipeline:
        return IngestionPipeline(
            embedding_service=mock_embedding_service,
            file_repository=mock_file_repo,
        )

    @pytest.fixture
    def sample_file(self) -> File:
        return File(
            id=uuid4(),
            filename="test.pdf",
            original_filename="test.pdf",
            content_type="application/pdf",
            size=1024,
            storage_path="uploads/test.pdf",
            workspace_id=uuid4(),
            uploaded_by_id=uuid4(),
        )

    @pytest.fixture
    def sample_config(self) -> IngestionConfig:
        return IngestionConfig(
            chunk_size=500,
            chunk_overlap=100,
            chunking_strategy=ChunkingStrategy.RECURSIVE,
            generate_embeddings=True,
            extract_metadata=True,
        )

    @pytest.mark.asyncio
    async def test_process_pdf_document(
        self, pipeline: IngestionPipeline, mock_embedding_service: MagicMock,
        mock_file_repo: MagicMock, sample_file: File, sample_config: IngestionConfig
    ):
        """Test processing a PDF document."""
        # Mock text extraction
        with patch("app.services.ingestion.pipeline.extract_pdf_text") as mock_extract:
            mock_extract.return_value = ExtractedContent(
                text="This is extracted PDF text. " * 20,
                metadata={"pages": 5, "author": "Test Author"},
                doc_type=DocumentType.PDF,
            )
            
            # Mock embeddings
            mock_embedding_service.generate_embeddings_batch.return_value = [
                [0.1] * 384 for _ in range(10)
            ]
            
            # Mock repo
            created_doc = Document(
                id=uuid4(),
                file_id=sample_file.id,
                workspace_id=sample_file.workspace_id,
                title="test.pdf",
                content="This is extracted PDF text. " * 20,
                doc_metadata={"pages": 5, "author": "Test Author"},
                status="completed",
            )
            mock_file_repo.create_document.return_value = created_doc
            
            result = await pipeline.process_document(sample_file, sample_config)
            
            assert isinstance(result, IngestionResult)
            assert result.status == "completed"
            assert result.chunks_created > 0
            assert result.document_id == created_doc.id
            mock_file_repo.create_document.assert_called_once()
            mock_file_repo.create_chunks.assert_called_once()

    @pytest.mark.asyncio
    async def test_process_docx_document(
        self, pipeline: IngestionPipeline, mock_embedding_service: MagicMock,
        mock_file_repo: MagicMock, sample_file: File, sample_config: IngestionConfig
    ):
        """Test processing a DOCX document."""
        sample_file.filename = "test.docx"
        sample_file.content_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        
        with patch("app.services.ingestion.pipeline.extract_docx_text") as mock_extract:
            mock_extract.return_value = ExtractedContent(
                text="DOCX content here. " * 30,
                metadata={"paragraphs": 15, "word_count": 600},
                doc_type=DocumentType.DOCX,
            )
            
            mock_embedding_service.generate_embeddings_batch.return_value = [
                [0.1] * 384 for _ in range(10)
            ]
            
            created_doc = Document(
                id=uuid4(),
                file_id=sample_file.id,
                workspace_id=sample_file.workspace_id,
                title="test.docx",
                content="DOCX content here. " * 30,
                doc_metadata={"paragraphs": 15, "word_count": 600},
                status="completed",
            )
            mock_file_repo.create_document.return_value = created_doc
            
            result = await pipeline.process_document(sample_file, sample_config)
            
            assert result.status == "completed"
            assert result.chunks_created > 0

    @pytest.mark.asyncio
    async def test_process_text_document(
        self, pipeline: IngestionPipeline, mock_embedding_service: MagicMock,
        mock_file_repo: MagicMock, sample_file: File, sample_config: IngestionConfig
    ):
        """Test processing a plain text document."""
        sample_file.filename = "test.txt"
        sample_file.content_type = "text/plain"
        
        with patch("app.services.ingestion.pipeline.extract_text") as mock_extract:
            mock_extract.return_value = ExtractedContent(
                text="Plain text content. " * 25,
                metadata={"lines": 25, "encoding": "utf-8"},
                doc_type=DocumentType.TXT,
            )
            
            mock_embedding_service.generate_embeddings_batch.return_value = [
                [0.1] * 384 for _ in range(8)
            ]
            
            created_doc = Document(
                id=uuid4(),
                file_id=sample_file.id,
                workspace_id=sample_file.workspace_id,
                title="test.txt",
                content="Plain text content. " * 25,
                doc_metadata={"lines": 25, "encoding": "utf-8"},
                status="completed",
            )
            mock_file_repo.create_document.return_value = created_doc
            
            result = await pipeline.process_document(sample_file, sample_config)
            
            assert result.status == "completed"

    @pytest.mark.asyncio
    async def test_process_html_document(
        self, pipeline: IngestionPipeline, mock_embedding_service: MagicMock,
        mock_file_repo: MagicMock, sample_file: File, sample_config: IngestionConfig
    ):
        """Test processing an HTML document."""
        sample_file.filename = "page.html"
        sample_file.content_type = "text/html"
        
        with patch("app.services.ingestion.pipeline.extract_html_text") as mock_extract:
            mock_extract.return_value = ExtractedContent(
                text="HTML page content. " * 20,
                metadata={"title": "Test Page", "links": 10, "images": 5},
                doc_type=DocumentType.HTML,
            )
            
            mock_embedding_service.generate_embeddings_batch.return_value = [
                [0.1] * 384 for _ in range(8)
            ]
            
            created_doc = Document(
                id=uuid4(),
                file_id=sample_file.id,
                workspace_id=sample_file.workspace_id,
                title="page.html",
                content="HTML page content. " * 20,
                doc_metadata={"title": "Test Page", "links": 10, "images": 5},
                status="completed",
            )
            mock_file_repo.create_document.return_value = created_doc
            
            result = await pipeline.process_document(sample_file, sample_config)
            
            assert result.status == "completed"

    @pytest.mark.asyncio
    async def test_process_spreadsheet(
        self, pipeline: IngestionPipeline, mock_embedding_service: MagicMock,
        mock_file_repo: MagicMock, sample_file: File, sample_config: IngestionConfig
    ):
        """Test processing a spreadsheet (CSV/XLSX)."""
        sample_file.filename = "data.csv"
        sample_file.content_type = "text/csv"
        
        with patch("app.services.ingestion.pipeline.extract_spreadsheet_text") as mock_extract:
            mock_extract.return_value = ExtractedContent(
                text="col1,col2\nval1,val2\nval3,val4",
                metadata={"rows": 3, "columns": 2, "sheets": 1},
                doc_type=DocumentType.CSV,
            )
            
            mock_embedding_service.generate_embeddings_batch.return_value = [
                [0.1] * 384 for _ in range(2)
            ]
            
            created_doc = Document(
                id=uuid4(),
                file_id=sample_file.id,
                workspace_id=sample_file.workspace_id,
                title="data.csv",
                content="col1,col2\nval1,val2\nval3,val4",
                doc_metadata={"rows": 3, "columns": 2, "sheets": 1},
                status="completed",
            )
            mock_file_repo.create_document.return_value = created_doc
            
            result = await pipeline.process_document(sample_file, sample_config)
            
            assert result.status == "completed"

    @pytest.mark.asyncio
    async def test_process_document_without_embeddings(
        self, pipeline: IngestionPipeline, mock_embedding_service: MagicMock,
        mock_file_repo: MagicMock, sample_file: File
    ):
        """Test processing without embedding generation."""
        config = IngestionConfig(
            chunk_size=500,
            chunk_overlap=100,
            generate_embeddings=False,
        )
        
        with patch("app.services.ingestion.pipeline.extract_pdf_text") as mock_extract:
            mock_extract.return_value = ExtractedContent(
                text="Content without embeddings. " * 20,
                metadata={},
                doc_type=DocumentType.PDF,
            )
            
            created_doc = Document(
                id=uuid4(),
                file_id=sample_file.id,
                workspace_id=sample_file.workspace_id,
                title="test.pdf",
                content="Content without embeddings. " * 20,
                doc_metadata={},
                status="completed",
            )
            mock_file_repo.create_document.return_value = created_doc
            
            result = await pipeline.process_document(sample_file, config)
            
            assert result.status == "completed"
            mock_embedding_service.generate_embeddings_batch.assert_not_called()

    @pytest.mark.asyncio
    async def test_process_document_extraction_failure(
        self, pipeline: IngestionPipeline, mock_file_repo: MagicMock,
        sample_file: File, sample_config: IngestionConfig
    ):
        """Test handling of text extraction failure."""
        with patch("app.services.ingestion.pipeline.extract_pdf_text") as mock_extract:
            mock_extract.side_effect = Exception("Corrupted PDF")
            
            mock_file_repo.update_document_status.return_value = None
            
            result = await pipeline.process_document(sample_file, sample_config)
            
            assert result.status == "failed"
            assert "Corrupted PDF" in result.error
            mock_file_repo.update_document_status.assert_called_once_with(
                document_id=result.document_id,
                status="failed",
                error="Corrupted PDF",
            )

    @pytest.mark.asyncio
    async def test_process_document_embedding_failure(
        self, pipeline: IngestionPipeline, mock_embedding_service: MagicMock,
        mock_file_repo: MagicMock, sample_file: File, sample_config: IngestionConfig
    ):
        """Test handling of embedding generation failure."""
        with patch("app.services.ingestion.pipeline.extract_pdf_text") as mock_extract:
            mock_extract.return_value = ExtractedContent(
                text="Content for embedding failure. " * 20,
                metadata={},
                doc_type=DocumentType.PDF,
            )
            
            mock_embedding_service.generate_embeddings_batch.side_effect = Exception("Embedding API error")
            
            created_doc = Document(
                id=uuid4(),
                file_id=sample_file.id,
                workspace_id=sample_file.workspace_id,
                title="test.pdf",
                content="Content for embedding failure. " * 20,
                doc_metadata={},
                status="completed",  # Document created but embeddings failed
            )
            mock_file_repo.create_document.return_value = created_doc
            
            result = await pipeline.process_document(sample_file, sample_config)
            
            # Should still complete but with warning
            assert result.status == "completed"
            assert result.embeddings_generated == 0


class TestExtractedContent:
    """Tests for extracted content structure."""

    def test_extracted_content_creation(self):
        """Test ExtractedContent creation."""
        content = ExtractedContent(
            text="Extracted text",
            metadata={"pages": 10, "author": "Author"},
            doc_type=DocumentType.PDF,
        )
        
        assert content.text == "Extracted text"
        assert content.metadata["pages"] == 10
        assert content.doc_type == DocumentType.PDF

    def test_extracted_content_empty(self):
        """Test empty ExtractedContent."""
        content = ExtractedContent(text="", metadata={}, doc_type=DocumentType.TXT)
        assert content.text == ""
        assert content.metadata == {}


# Property-based tests
from hypothesis import given, strategies as st, assume

class TestIngestionPropertyBased:
    """Property-based tests for ingestion pipeline."""

    @given(
        text=st.text(min_size=100, max_size=10000),
        chunk_size=st.integers(min_value=50, max_value=500),
        overlap=st.integers(min_value=0, max_value=100),
    )
    def test_chunking_preserves_content(self, text: str, chunk_size: int, overlap: int):
        """Test chunking preserves original content."""
        assume(overlap < chunk_size)
        
        chunker = TextChunker()
        chunks = chunker.chunk(text, strategy=ChunkingStrategy.FIXED_SIZE, chunk_size=chunk_size, overlap=overlap)
        
        if not chunks:
            return
        
        # Reconstruct from chunks (accounting for overlap)
        reconstructed = chunks[0]
        for chunk in chunks[1:]:
            # Find maximum overlap
            max_ov = min(len(chunk), overlap, len(reconstructed))
            for i in range(max_ov, 0, -1):
                if reconstructed.endswith(chunk[:i]):
                    reconstructed += chunk[i:]
                    break
            else:
                reconstructed += chunk
        
        # Original text should be a substring of reconstructed (allowing for overlap duplication)
        assert text in reconstructed

    @given(
        filename=st.text(alphabet=string.ascii_letters + string.digits + ".-_", min_size=1, max_size=50),
    )
    def test_detector_never_crashes(self, filename: str):
        """Test detector handles any filename without crashing."""
        detector = DocumentDetector()
        result = detector.detect(filename=filename)
        assert isinstance(result, DocumentType)

    @given(
        content=st.binary(min_size=0, max_size=1000),
    )
    def test_detector_handles_binary(self, content: bytes):
        """Test detector handles any binary content."""
        detector = DocumentDetector()
        result = detector.detect(content=content)
        assert isinstance(result, DocumentType)