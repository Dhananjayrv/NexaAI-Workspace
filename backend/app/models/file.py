"""
File, Document, and DocumentChunk models for NexaAI Workspace.

Provides file storage, document processing, and RAG-ready chunking
with pgvector embeddings for semantic search.
"""

import uuid
from datetime import UTC, datetime
from enum import Enum as PyEnum
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlmodel import Field, Relationship, SQLModel

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.workspace import Workspace
    from app.models.project import Project
    from app.models.conversation import Conversation
    from app.models.message import Message


class FileStatus(str, PyEnum):
    """File processing status."""

    UPLOADING = "uploading"
    UPLOADED = "uploaded"
    PROCESSING = "processing"
    PROCESSED = "processed"
    FAILED = "failed"
    DELETED = "deleted"


class FileType(str, PyEnum):
    """File type categories."""

    DOCUMENT = "document"      # PDF, DOCX, TXT, MD
    IMAGE = "image"            # PNG, JPG, GIF, WEBP
    AUDIO = "audio"            # MP3, WAV, OGG
    VIDEO = "video"            # MP4, WEBM
    ARCHIVE = "archive"        # ZIP, TAR, GZ
    CODE = "code"              # PY, JS, TS, etc.
    DATA = "data"              # CSV, JSON, XML, XLSX
    OTHER = "other"


class DocumentStatus(str, PyEnum):
    """Document processing status."""

    PENDING = "pending"
    PARSING = "parsing"
    CHUNKING = "chunking"
    EMBEDDING = "embedding"
    INDEXED = "indexed"
    FAILED = "failed"


class ChunkingStrategy(str, PyEnum):
    """Document chunking strategy."""

    FIXED_SIZE = "fixed_size"           # Fixed token/character size
    RECURSIVE = "recursive"             # Recursive character splitting
    SEMANTIC = "semantic"               # Semantic boundary detection
    MARKDOWN = "markdown"               # Markdown header-based
    CODE = "code"                       # Code-aware (AST-based)
    SENTENCE = "sentence"               # Sentence boundary
    PARAGRAPH = "paragraph"             # Paragraph boundary


# Shared properties
class FileBase(SQLModel):
    filename: str = Field(min_length=1, max_length=255, description="Original filename")
    content_type: str = Field(max_length=100, description="MIME type")
    file_type: FileType = Field(description="File category")
    size_bytes: int = Field(ge=0, description="File size in bytes")


# Properties to receive via API on creation
class FileCreate(FileBase):
    workspace_id: uuid.UUID
    project_id: uuid.UUID | None = None
    conversation_id: uuid.UUID | None = None
    message_id: uuid.UUID | None = None
    storage_path: str = Field(max_length=500, description="Storage path/key")
    storage_provider: str = Field(default="local", max_length=50, description="Storage backend")
    checksum: str | None = Field(default=None, max_length=64, description="SHA256 checksum")
    metadata: dict | None = None


# Properties to receive via API on update
class FileUpdate(SQLModel):
    filename: str | None = Field(default=None, min_length=1, max_length=255)
    status: FileStatus | None = None
    metadata: dict | None = None
    tags: list[str] | None = None


# Database model
class File(FileBase, Base, table=True):
    """File storage model with multi-provider support."""

    __tablename__ = "files"
    __rls_policy_name__ = "files_rls_policy"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_type: Mapped[FileType] = mapped_column(
        Enum(FileType, name="file_type_enum", create_constraint=True),
        nullable=False,
    )
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)

    # Foreign keys
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    project_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    conversation_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    message_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("messages.id", ondelete="SET NULL"),
        nullable=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Storage
    storage_path: Mapped[str] = mapped_column(String(500), nullable=False, comment="Storage key/path")
    storage_provider: Mapped[str] = mapped_column(String(50), default="local", nullable=False)
    storage_bucket: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    storage_region: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Integrity
    checksum: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, comment="SHA256 checksum")
    checksum_algorithm: Mapped[str] = mapped_column(String(20), default="sha256", nullable=False)

    # Status
    status: Mapped[FileStatus] = mapped_column(
        Enum(FileStatus, name="file_status_enum", create_constraint=True),
        default=FileStatus.UPLOADING,
        nullable=False,
    )
    processing_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Metadata
    metadata: Mapped[dict] = mapped_column(
        JSONB,
        default=dict,
        nullable=False,
        comment="File metadata: dimensions, duration, pages, EXIF, etc.",
    )
    tags: Mapped[list[str]] = mapped_column(
        JSONB,
        default=list,
        nullable=False,
        comment="User-defined tags",
    )

    # Access control
    is_public: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    download_count: Mapped[int] = mapped_column(default=0, nullable=False)
    last_accessed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    workspace: Mapped["Workspace"] = relationship(
        "Workspace",
        back_populates="files",
        lazy="selectin",
    )
    project: Mapped[Optional["Project"]] = relationship(
        "Project",
        back_populates="files",
        lazy="selectin",
    )
    conversation: Mapped[Optional["Conversation"]] = relationship(
        "Conversation",
        back_populates="files",
        lazy="selectin",
    )
    message: Mapped[Optional["Message"]] = relationship(
        "Message",
        back_populates="files",
        lazy="selectin",
    )
    user: Mapped["User"] = relationship(
        "User",
        back_populates="files",
        lazy="selectin",
    )
    documents: Mapped[list["Document"]] = relationship(
        "Document",
        back_populates="file",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    # Table constraints and indexes
    __table_args__ = (
        Index("ix_files_workspace_user", "workspace_id", "user_id"),
        Index("ix_files_workspace_type", "workspace_id", "file_type"),
        Index("ix_files_project", "project_id"),
        Index("ix_files_conversation", "conversation_id"),
        Index("ix_files_status", "status"),
        Index("ix_files_checksum", "checksum"),
        Index("ix_files_created_at", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<File(id={self.id}, filename={self.filename}, type={self.file_type})>"


# Properties to return via API
class FilePublic(FileBase):
    id: uuid.UUID
    created_at: datetime | None = None
    updated_at: datetime | None = None
    workspace_id: uuid.UUID
    project_id: uuid.UUID | None = None
    conversation_id: uuid.UUID | None = None
    message_id: uuid.UUID | None = None
    user_id: uuid.UUID
    storage_path: str
    storage_provider: str
    checksum: str | None = None
    status: FileStatus
    metadata: dict
    tags: list[str]
    is_public: bool
    download_count: int


class FilesPublic(SQLModel):
    data: list[FilePublic]
    count: int


# Document (processed file for RAG)
class DocumentBase(SQLModel):
    title: str | None = Field(default=None, max_length=500, description="Document title")
    language: str = Field(default="en", max_length=10, description="Document language (ISO 639-1)")
    chunking_strategy: ChunkingStrategy = Field(default=ChunkingStrategy.RECURSIVE, description="Chunking strategy")
    chunk_size: int = Field(default=1000, ge=100, le=10000, description="Target chunk size (tokens)")
    chunk_overlap: int = Field(default=200, ge=0, le=1000, description="Chunk overlap (tokens)")


class DocumentCreate(DocumentBase):
    file_id: uuid.UUID
    workspace_id: uuid.UUID


class DocumentUpdate(SQLModel):
    title: str | None = Field(default=None, max_length=500)
    language: str | None = Field(default=None, max_length=10)
    status: DocumentStatus | None = None
    chunking_strategy: ChunkingStrategy | None = None
    chunk_size: int | None = Field(default=None, ge=100, le=10000)
    chunk_overlap: int | None = Field(default=None, ge=0, le=1000)
    metadata: dict | None = None


class Document(DocumentBase, Base, table=True):
    """Processed document for RAG with chunking and embedding configuration."""

    __tablename__ = "documents"
    __rls_policy_name__ = "documents_rls_policy"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    title: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    chunking_strategy: Mapped[ChunkingStrategy] = mapped_column(
        Enum(ChunkingStrategy, name="chunking_strategy_enum", create_constraint=True),
        default=ChunkingStrategy.RECURSIVE,
        nullable=False,
    )
    chunk_size: Mapped[int] = mapped_column(Integer, default=1000, nullable=False)
    chunk_overlap: Mapped[int] = mapped_column(Integer, default=200, nullable=False)

    # Foreign keys
    file_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("files.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Processing status
    status: Mapped[DocumentStatus] = mapped_column(
        Enum(DocumentStatus, name="document_status_enum", create_constraint=True),
        default=DocumentStatus.PENDING,
        nullable=False,
    )
    processing_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    processing_started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    processing_completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Statistics
    page_count: Mapped[int] = mapped_column(default=0, nullable=False)
    char_count: Mapped[int] = mapped_column(default=0, nullable=False)
    token_count: Mapped[int] = mapped_column(default=0, nullable=False)
    chunk_count: Mapped[int] = mapped_column(default=0, nullable=False)
    embedded_chunk_count: Mapped[int] = mapped_column(default=0, nullable=False)

    # Metadata
    metadata: Mapped[dict] = mapped_column(
        JSONB,
        default=dict,
        nullable=False,
        comment="Document metadata: author, created_date, structure, etc.",
    )

    # Embedding configuration
    embedding_model: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    embedding_dimension: Mapped[int] = mapped_column(Integer, default=1536, nullable=False)
    embedding_provider: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Relationships
    file: Mapped["File"] = relationship(
        "File",
        back_populates="documents",
        lazy="selectin",
    )
    workspace: Mapped["Workspace"] = relationship("Workspace", lazy="selectin")
    chunks: Mapped[list["DocumentChunk"]] = relationship(
        "DocumentChunk",
        back_populates="document",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="DocumentChunk.chunk_index",
    )

    # Table constraints and indexes
    __table_args__ = (
        Index("ix_documents_workspace_status", "workspace_id", "status"),
        Index("ix_documents_file_id", "file_id", unique=True),
        Index("ix_documents_embedding_model", "embedding_model"),
    )

    def __repr__(self) -> str:
        return f"<Document(id={self.id}, file_id={self.file_id}, status={self.status}, chunks={self.chunk_count})>"


class DocumentPublic(DocumentBase):
    id: uuid.UUID
    created_at: datetime | None = None
    updated_at: datetime | None = None
    file_id: uuid.UUID
    workspace_id: uuid.UUID
    status: DocumentStatus
    page_count: int
    char_count: int
    token_count: int
    chunk_count: int
    embedded_chunk_count: int
    embedding_model: str | None = None
    embedding_dimension: int
    embedding_provider: str | None = None
    metadata: dict


class DocumentsPublic(SQLModel):
    data: list[DocumentPublic]
    count: int


# Document Chunk with pgvector embedding
class DocumentChunkBase(SQLModel):
    content: str = Field(description="Chunk text content")
    chunk_index: int = Field(ge=0, description="Sequential index within document")
    token_count: int = Field(default=0, ge=0, description="Token count for this chunk")
    char_start: int | None = Field(default=None, ge=0, description="Start character in source document")
    char_end: int | None = Field(default=None, ge=0, description="End character in source document")


class DocumentChunkCreate(DocumentChunkBase):
    document_id: uuid.UUID
    workspace_id: uuid.UUID
    embedding: list[float] | None = None
    metadata: dict | None = None


class DocumentChunkUpdate(SQLModel):
    content: str | None = None
    metadata: dict | None = None


class DocumentChunk(DocumentChunkBase, Base, table=True):
    """Document chunk with vector embedding for semantic search."""

    __tablename__ = "document_chunks"
    __rls_policy_name__ = "document_chunks_rls_policy"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    char_start: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    char_end: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Foreign keys
    document_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Vector embedding (pgvector)
    # Note: The actual vector column is added via migration with CREATE EXTENSION vector
    # and the column type is vector(EMBEDDING_DIMENSION)
    embedding: Mapped[Optional[list[float]]] = mapped_column(
        nullable=True,
        comment="Vector embedding for semantic search (pgvector)",
    )

    # Metadata
    metadata: Mapped[dict] = mapped_column(
        JSONB,
        default=dict,
        nullable=False,
        comment="Chunk metadata: headers, section, page_num, etc.",
    )

    # Search ranking
    search_rank: Mapped[float] = mapped_column(default=0.0, nullable=False, comment="BM25/search rank score")

    # Relationships
    document: Mapped["Document"] = relationship(
        "Document",
        back_populates="chunks",
        lazy="selectin",
    )
    workspace: Mapped["Workspace"] = relationship("Workspace", lazy="selectin")

    # Table constraints and indexes
    __table_args__ = (
        Index("ix_document_chunks_document_index", "document_id", "chunk_index", unique=True),
        Index("ix_document_chunks_workspace", "workspace_id"),
        # HNSW index for vector similarity search (created in migration)
        # Index("ix_document_chunks_embedding_hnsw", "embedding", postgresql_using="hnsw", postgresql_with={"m": 16, "ef_construction": 64}),
        # IVFFlat index alternative (created in migration)
        # Index("ix_document_chunks_embedding_ivfflat", "embedding", postgresql_using="ivfflat", postgresql_with={"lists": 100}),
    )

    def __repr__(self) -> str:
        return f"<DocumentChunk(id={self.id}, document_id={self.document_id}, index={self.chunk_index})>"


class DocumentChunkPublic(DocumentChunkBase):
    id: uuid.UUID
    created_at: datetime | None = None
    document_id: uuid.UUID
    workspace_id: uuid.UUID
    metadata: dict
    search_rank: float
    # embedding is intentionally excluded from public API


class DocumentChunksPublic(SQLModel):
    data: list[DocumentChunkPublic]
    count: int


# Search result for RAG queries
class DocumentChunkSearchResult(SQLModel):
    """Search result with similarity score."""

    chunk: DocumentChunkPublic
    similarity: float = Field(description="Cosine similarity score (0-1)")
    document_title: str | None = None
    file_name: str | None = None