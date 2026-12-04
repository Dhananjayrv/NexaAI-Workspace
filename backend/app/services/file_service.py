"""
File service for NexaAI Workspace.

Handles file upload, download, processing, and management.
"""
import os
import hashlib
import aiofiles
from datetime: UTC, datetime
from typing: Optional
from uuid import UUID

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio: AsyncSession

from app.core.config import settings
from app.core.exceptions import NotFoundError, ForbiddenError, ValidationError, StorageError, ErrorCode
from app.models import (
    File,
    FileCreate,
    FileUpdate,
    FileStatus,
    FileType,
    Document,
    DocumentStatus,
    ChunkingStrategy,
    Workspace,
    User,
    Project,
    Conversation,
)
from app.services.rag_service import RAGService


class FileService:
    """File management service."""

    def __init__(self, session: AsyncSession, workspace_id: UUID, user_id: UUID):
        self.session = session
        self.workspace_id = workspace_id
        self.user_id = user_id
        self.rag_service = RAGService(session, workspace_id)

    # ============================================================
    # FILE UPLOAD
    # ============================================================

    async def upload_file(
        self,
        file: UploadFile,
        content: bytes,
        content_type: str,
        project_id: UUID | None = None,
        conversation_id: UUID | None = None,
        message_id: UUID | None = None,
        process_for_rag: bool = False,
        chunking_strategy: str = "recursive",
        chunk_size: int = 1000,
        chunk_overlap: int = 200,
    ) -> File:
        """Upload a file."""
        # Validate project/conversation access
        if project_id:
            project = await self.session.get(Project, project_id)
            if not project or project.workspace_id != self.workspace_id:
                raise ForbiddenError("Project not in this workspace")

        if conversation_id:
            conversation = await self.session.get(Conversation, conversation_id)
            if not conversation or conversation.workspace_id != self.workspace_id:
                raise ForbiddenError("Conversation not in this workspace")

        # Determine file type
        file_type = self._determine_file_type(content_type, file.filename)

        # Generate storage path
        storage_path = self._generate_storage_path(file.filename)

        # Save file to storage
        await self._save_file(storage_path, content)

        # Calculate checksum
        checksum = hashlib.sha256(content).hexdigest()

        # Create file record
        file_obj = File(
            workspace_id=self.workspace_id,
            project_id=project_id,
            conversation_id=conversation_id,
            message_id=message_id,
            user_id=self.user_id,
            filename=file.filename,
            content_type=content_type,
            file_type=file_type,
            size_bytes=len(content),
            storage_path=storage_path,
            storage_provider="local",
            checksum=checksum,
            checksum_algorithm="sha256",
            status=FileStatus.UPLOADED,
        )

        self.session.add(file_obj)
        await self.session.commit()
        await self.session.refresh(file_obj)

        # Process for RAG if requested
        if process_for_rag:
            await self.process_for_rag(
                file_obj.id,
                chunking_strategy=chunking_strategy,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
            )

        return file_obj

    def _determine_file_type(self, content_type: str, filename: str) -> FileType:
        """Determine file type from content type and filename."""
        if content_type.startswith("image/"):
            return FileType.IMAGE
        elif content_type.startswith("audio/"):
            return FileType.AUDIO
        elif content_type.startswith("video/"):
            return FileType.VIDEO
        elif content_type in [
            "application/pdf",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "text/plain",
            "text/markdown",
        ]:
            return FileType.DOCUMENT
        elif content_type in [
            "application/zip",
            "application/x-tar",
            "application/gzip",
        ]:
            return FileType.ARCHIVE
        elif content_type in [
            "text/csv",
            "application/json",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ]:
            return FileType.DATA
        elif filename.endswith((".py", ".js", ".ts", ".java", ".cpp", ".cs", ".go", ".rs")):
            return FileType.CODE
        return FileType.OTHER

    def _generate_storage_path(self, filename: str) -> str:
        """Generate storage path for file."""
        date_path = datetime.now(UTC).strftime("%Y/%m/%d")
        unique_id = uuid.uuid4().hex[:12]
        ext = os.path.splitext(filename)[1]
        return f"files/{self.workspace_id}/{date_path}/{unique_id}{ext}"

    async def _save_file(self, storage_path: str, content: bytes) -> None:
        """Save file to local storage."""
        full_path = os.path.join(settings.STORAGE_LOCAL_PATH, storage_path)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)

        async with aiofiles.open(full_path, "wb") as f:
            await f.write(content)

    # ============================================================
    # FILE MANAGEMENT
    # ============================================================

    async def list_files(
        self,
        pagination,
        project_id: UUID | None = None,
        conversation_id: UUID | None = None,
        file_type: str | None = None,
        status: str | None = None,
    ) -> list[File]:
        """List files."""
        query = select(File).where(File.workspace_id == self.workspace_id)

        if project_id:
            query = query.where(File.project_id == project_id)
        if conversation_id:
            query = query.where(File.conversation_id == conversation_id)
        if file_type:
            query = query.where(File.file_type == file_type)
        if status:
            query = query.where(File.status == status)

        query = query.order_by(File.created_at.desc())
        query = query.offset(pagination.offset).limit(pagination.limit)

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def get_file(self, file_id: UUID) -> File | None:
        """Get file by ID."""
        result = await self.session.execute(
            select(File).where(
                File.id == file_id,
                File.workspace_id == self.workspace_id,
            )
        )
        return result.scalar_one_or_none()

    async def update_file(self, file_id: UUID, file_in: FileUpdate) -> File | None:
        """Update file metadata."""
        file_obj = await self.get_file(file_id)
        if not file_obj:
            return None

        update_data = file_in.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(file_obj, field, value)

        self.session.add(file_obj)
        await self.session.commit()
        await self.session.refresh(file_obj)

        return file_obj

    async def delete_file(self, file_id: UUID) -> None:
        """Delete file."""
        file_obj = await self.get_file(file_id)
        if not file_obj:
            raise NotFoundError("File", file_id)

        # Delete from storage
        await self._delete_file_storage(file_obj.storage_path)

        # Delete record
        await self.session.delete(file_obj)
        await self.session.commit()

    async def _delete_file_storage(self, storage_path: str) -> None:
        """Delete file from storage."""
        full_path = os.path.join(settings.STORAGE_LOCAL_PATH, storage_path)
        if os.path.exists(full_path):
            os.remove(full_path)

    # ============================================================
    # FILE DOWNLOAD / PREVIEW
    # ============================================================

    async def download_file(self, file_id: UUID) -> tuple[File, bytes] | tuple[None, None]:
        """Download file content."""
        file_obj = await self.get_file(file_id)
        if not file_obj:
            return None, None

        full_path = os.path.join(settings.STORAGE_LOCAL_PATH, file_obj.storage_path)
        if not os.path.exists(full_path):
            raise StorageError("File not found in storage")

        async with aiofiles.open(full_path, "rb") as f:
            content = await f.read()

        # Update download stats
        file_obj.download_count += 1
        file_obj.last_accessed_at = datetime.now(UTC)
        self.session.add(file_obj)
        await self.session.commit()

        return file_obj, content

    async def preview_file(self, file_id: UUID) -> tuple[File, bytes] | tuple[None, None]:
        """Preview file (for images, text, PDF)."""
        return await self.download_file(file_id)

    # ============================================================
    # RAG PROCESSING
    # ============================================================

    async def process_for_rag(
        self,
        file_id: UUID,
        chunking_strategy: str = "recursive",
        chunk_size: int = 1000,
        chunk_overlap: int = 200,
        embedding_model: str | None = None,
    ) -> Document | None:
        """Process file for RAG."""
        file_obj = await self.get_file(file_id)
        if not file_obj:
            return None

        # Check if already processed
        existing = await self.rag_service.get_document_by_file(file_id)
        if existing:
            return await self.rag_service.reindex_document(
                existing.id,
                chunking_strategy=chunking_strategy,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
            )

        # Create document record
        document = Document(
            file_id=file_obj.id,
            workspace_id=self.workspace_id,
            chunking_strategy=ChunkingStrategy(chunking_strategy),
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            embedding_model=embedding_model or settings.DEFAULT_EMBEDDING_MODEL,
            embedding_dimension=settings.DEFAULT_EMBEDDING_DIMENSION,
            embedding_provider=settings.DEFAULT_EMBEDDING_PROVIDER,
            status=DocumentStatus.PENDING,
        )

        self.session.add(document)
        await self.session.commit()
        await self.session.refresh(document)

        # Process asynchronously
        await self.rag_service._process_document(document)

        return document


# Import at bottom
import uuid
from fastapi import UploadFile