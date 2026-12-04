"""
File management routes for NexaAI Workspace.

Handles file upload, document ingestion, RAG processing, and file management.
"""
import os
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    AsyncSessionDep,
    CurrentUser,
    CurrentWorkspace,
    PaginationDep,
    get_current_project,
)
from app.core.config import settings
from app.core.exceptions import (
    NotFoundError,
    ForbiddenError,
    ValidationError,
    StorageError,
    ErrorCode,
)
from app.models import (
    File,
    FilePublic,
    FileUpdate,
    FileCreate,
    Document,
    DocumentCreate,
    DocumentPublic,
    DocumentStatus,
    DocumentChunk,
    DocumentChunkPublic,
)
from app.services.file_service import FileService
from app.services.rag_service import RAGService

router = APIRouter(prefix="/files", tags=["files"])


# ============================================================
# FILE UPLOAD
# ============================================================

@router.post(
    "/upload",
    response_model=FilePublic,
    status_code=status.HTTP_201_CREATED,
    summary="Upload file",
    description="Upload a file to workspace/project/conversation.",
)
async def upload_file(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    file: UploadFile = File(...),
    project_id: UUID | None = Form(None),
    conversation_id: UUID | None = Form(None),
    message_id: UUID | None = Form(None),
    process_for_rag: bool = Form(False),
    chunking_strategy: str = Form("recursive"),
    chunk_size: int = Form(1000),
    chunk_overlap: int = Form(200),
) -> FilePublic:
    """Upload a file."""
    # Validate file
    if not file.filename:
        raise ValidationError("Filename is required")

    # Check file size
    content = await file.read()
    if len(content) > settings.STORAGE_MAX_FILE_SIZE:
        raise ValidationError(
            f"File too large. Max size: {settings.STORAGE_MAX_FILE_SIZE / 1024 / 1024}MB"
        )

    # Check file type
    content_type = file.content_type or "application/octet-stream"
    if content_type not in settings.STORAGE_ALLOWED_TYPES:
        raise ValidationError(f"File type not allowed: {content_type}")

    # Reset file position
    await file.seek(0)

    # Upload
    file_service = FileService(session, workspace.id, current_user.id)
    file_obj = await file_service.upload_file(
        file=file,
        content=content,
        content_type=content_type,
        project_id=project_id,
        conversation_id=conversation_id,
        message_id=message_id,
        process_for_rag=process_for_rag,
        chunking_strategy=chunking_strategy,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )

    return file_obj


@router.post(
    "/upload/multiple",
    response_model=list[FilePublic],
    status_code=status.HTTP_201_CREATED,
    summary="Upload multiple files",
    description="Upload multiple files at once.",
)
async def upload_multiple_files(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    files: list[UploadFile] = File(...),
    project_id: UUID | None = Form(None),
    conversation_id: UUID | None = Form(None),
    process_for_rag: bool = Form(False),
) -> list[FilePublic]:
    """Upload multiple files."""
    file_service = FileService(session, workspace.id, current_user.id)
    file_objects = []

    for file in files:
        if not file.filename:
            continue

        content = await file.read()
        if len(content) > settings.STORAGE_MAX_FILE_SIZE:
            continue

        content_type = file.content_type or "application/octet-stream"
        if content_type not in settings.STORAGE_ALLOWED_TYPES:
            continue

        await file.seek(0)

        file_obj = await file_service.upload_file(
            file=file,
            content=content,
            content_type=content_type,
            project_id=project_id,
            conversation_id=conversation_id,
            process_for_rag=process_for_rag,
        )
        file_objects.append(file_obj)

    return file_objects


# ============================================================
# FILE MANAGEMENT
# ============================================================

@router.get(
    "/",
    response_model=list[FilePublic],
    summary="List files",
    description="List files in workspace with pagination and filters.",
)
async def list_files(
    session: AsyncSessionDep,
    workspace: CurrentWorkspace,
    pagination: PaginationDep,
    project_id: UUID | None = Query(None),
    conversation_id: UUID | None = Query(None),
    file_type: str | None = Query(None),
    status: str | None = Query(None),
) -> list[FilePublic]:
    """List files."""
    file_service = FileService(session, workspace.id)
    files = await file_service.list_files(
        pagination, project_id, conversation_id, file_type, status
    )
    return files


@router.get(
    "/{file_id}",
    response_model=FilePublic,
    summary="Get file",
    description="Get file details.",
)
async def get_file(
    session: AsyncSessionDep,
    workspace: CurrentWorkspace,
    file_id: UUID,
) -> FilePublic:
    """Get file details."""
    file_service = FileService(session, workspace.id)
    file_obj = await file_service.get_file(file_id)
    if not file_obj:
        raise NotFoundError("File", file_id)
    return file_obj


@router.patch(
    "/{file_id}",
    response_model=FilePublic,
    summary="Update file",
    description="Update file metadata.",
)
async def update_file(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    file_id: UUID,
    file_in: FileUpdate,
) -> FilePublic:
    """Update file metadata."""
    file_service = FileService(session, workspace.id, current_user.id)
    file_obj = await file_service.update_file(file_id, file_in)
    if not file_obj:
        raise NotFoundError("File", file_id)
    return file_obj


@router.delete(
    "/{file_id}",
    summary="Delete file",
    description="Delete a file.",
)
async def delete_file(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    file_id: UUID,
) -> dict:
    """Delete file."""
    file_service = FileService(session, workspace.id, current_user.id)
    await file_service.delete_file(file_id)
    return {"message": "File deleted"}


# ============================================================
# FILE DOWNLOAD
# ============================================================

@router.get(
    "/{file_id}/download",
    summary="Download file",
    description="Download file content.",
)
async def download_file(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    file_id: UUID,
):
    """Download file."""
    file_service = FileService(session, workspace.id, current_user.id)
    file_obj, content = await file_service.download_file(file_id)

    if not file_obj:
        raise NotFoundError("File", file_id)

    return StreamingResponse(
        iter([content]),
        media_type=file_obj.content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{file_obj.filename}"',
            "Content-Length": str(file_obj.size_bytes),
        },
    )


@router.get(
    "/{file_id}/preview",
    summary="Preview file",
    description="Get file preview (for images, text, PDF).",
)
async def preview_file(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    file_id: UUID,
):
    """Preview file."""
    file_service = FileService(session, workspace.id, current_user.id)
    file_obj, content = await file_service.preview_file(file_id)

    if not file_obj:
        raise NotFoundError("File", file_id)

    return StreamingResponse(
        iter([content]),
        media_type=file_obj.content_type,
    )


# ============================================================
# DOCUMENT PROCESSING (RAG)
# ============================================================

@router.post(
    "/{file_id}/process",
    response_model=DocumentPublic,
    summary="Process file for RAG",
    description="Process an uploaded file for RAG (chunking, embedding, indexing).",
)
async def process_file_for_rag(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    file_id: UUID,
    chunking_strategy: str = "recursive",
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
    embedding_model: str | None = None,
) -> DocumentPublic:
    """Process file for RAG."""
    file_service = FileService(session, workspace.id, current_user.id)
    document = await file_service.process_for_rag(
        file_id,
        chunking_strategy=chunking_strategy,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        embedding_model=embedding_model,
    )
    if not document:
        raise NotFoundError("File", file_id)
    return document


@router.get(
    "/{file_id}/document",
    response_model=DocumentPublic,
    summary="Get document",
    description="Get processed document details.",
)
async def get_document(
    session: AsyncSessionDep,
    workspace: CurrentWorkspace,
    file_id: UUID,
) -> DocumentPublic:
    """Get document details."""
    rag_service = RAGService(session, workspace.id)
    document = await rag_service.get_document_by_file(file_id)
    if not document:
        raise NotFoundError("Document", file_id)
    return document


@router.get(
    "/documents/{document_id}/chunks",
    response_model=list[DocumentChunkPublic],
    summary="Get document chunks",
    description="Get document chunks with pagination.",
)
async def get_document_chunks(
    session: AsyncSessionDep,
    workspace: CurrentWorkspace,
    document_id: UUID,
    pagination: PaginationDep,
) -> list[DocumentChunkPublic]:
    """Get document chunks."""
    rag_service = RAGService(session, workspace.id)
    chunks = await rag_service.get_chunks(document_id, pagination)
    return chunks


@router.post(
    "/documents/{document_id}/reindex",
    response_model=DocumentPublic,
    summary="Reindex document",
    description="Re-process and re-index a document.",
)
async def reindex_document(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    document_id: UUID,
    chunking_strategy: str | None = None,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> DocumentPublic:
    """Reindex document."""
    rag_service = RAGService(session, workspace.id)
    document = await rag_service.reindex_document(
        document_id,
        chunking_strategy=chunking_strategy,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    if not document:
        raise NotFoundError("Document", document_id)
    return document


@router.delete(
    "/documents/{document_id}",
    summary="Delete document",
    description="Delete a processed document and its chunks.",
)
async def delete_document(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    document_id: UUID,
) -> dict:
    """Delete document."""
    rag_service = RAGService(session, workspace.id)
    await rag_service.delete_document(document_id)
    return {"message": "Document deleted"}


# ============================================================
# RAG QUERY
# ============================================================

@router.post(
    "/rag/query",
    summary="Query RAG",
    description="Query the RAG system for relevant document chunks.",
)
async def query_rag(
    session: AsyncSessionDep,
    current_user: CurrentUser,
    workspace: CurrentWorkspace,
    query: str,
    top_k: int = 5,
    similarity_threshold: float = 0.7,
    project_id: UUID | None = None,
    document_ids: list[UUID] | None = None,
    use_rerank: bool = True,
) -> dict:
    """Query RAG for relevant chunks."""
    rag_service = RAGService(session, workspace.id)
    results = await rag_service.query(
        query=query,
        top_k=top_k,
        similarity_threshold=similarity_threshold,
        project_id=project_id,
        document_ids=document_ids,
        use_rerank=use_rerank,
    )
    return {
        "query": query,
        "results": results,
        "count": len(results),
    }