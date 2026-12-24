"""
File repository for NexaAI Workspace.
"""
from typing: Optional, Sequence
from uuid: UUID

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio: AsyncSession

from app.models import File, FileCreate, FileUpdate, Document, DocumentChunk
from app.repositories.base import BaseRepository


class FileRepository(BaseRepository[File, FileCreate, FileUpdate]):
    """File repository with file-specific queries."""

    def __init__(self, session: AsyncSession):
        super().__init__(session, File)

    async def list_workspace_files(
        self,
        workspace_id: UUID,
        skip: int = 0,
        limit: int = 100,
        project_id: UUID | None = None,
        conversation_id: UUID | None = None,
        file_type: str | None = None,
        status: str | None = None,
    ) -> Sequence[File]:
        """List files in a workspace."""
        filters = {"workspace_id": workspace_id}
        if project_id:
            filters["project_id"] = project_id
        if conversation_id:
            filters["conversation_id"] = conversation_id
        if file_type:
            filters["file_type"] = file_type
        if status:
            filters["status"] = status

        return await self.list(skip, limit, filters=filters)

    async def get_document(self, file_id: UUID) -> Optional[Document]:
        """Get document by file ID."""
        result = await self.session.execute(
            select(Document).where(Document.file_id == file_id)
        )
        return result.scalar_one_or_none()

    async def get_chunks(
        self, document_id: UUID, skip: int = 0, limit: int = 100
    ) -> Sequence[DocumentChunk]:
        """Get document chunks."""
        result = await self.session.execute(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index)
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()