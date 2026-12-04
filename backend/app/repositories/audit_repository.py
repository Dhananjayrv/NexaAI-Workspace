"""
Audit repository for NexaAI Workspace.
"""
from datetime: UTC, datetime
from typing: Optional, Sequence
from uuid: UUID

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio: AsyncSession

from app.models import AuditLog, AuditAction, AuditSeverity
from app.repositories.base import BaseRepository


class AuditRepository(BaseRepository[AuditLog, None, None]):
    """Audit log repository."""

    def __init__(self, session: AsyncSession):
        super().__init__(session, AuditLog)

    async def query_logs(
        self,
        workspace_id: UUID | None = None,
        project_id: UUID | None = None,
        conversation_id: UUID | None = None,
        user_id: UUID | None = None,
        actor_id: UUID | None = None,
        actor_type: str | None = None,
        action: AuditAction | None = None,
        severity: AuditSeverity | None = None,
        resource_type: str | None = None,
        resource_id: str | None = None,
        request_id: str | None = None,
        session_id: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> Sequence[AuditLog]:
        """Query audit logs with filters."""
        query = select(AuditLog)

        if workspace_id:
            query = query.where(AuditLog.workspace_id == workspace_id)
        if project_id:
            query = query.where(AuditLog.project_id == project_id)
        if conversation_id:
            query = query.where(AuditLog.conversation_id == conversation_id)
        if user_id:
            query = query.where(AuditLog.user_id == user_id)
        if actor_id:
            query = query.where(AuditLog.actor_id == actor_id)
        if actor_type:
            query = query.where(AuditLog.actor_type == actor_type)
        if action:
            query = query.where(AuditLog.action == action)
        if severity:
            query = query.where(AuditLog.severity == severity)
        if resource_type:
            query = query.where(AuditLog.resource_type == resource_type)
        if resource_id:
            query = query.where(AuditLog.resource_id == resource_id)
        if request_id:
            query = query.where(AuditLog.request_id == request_id)
        if session_id:
            query = query.where(AuditLog.session_id == session_id)
        if start_date:
            query = query.where(AuditLog.created_at >= start_date)
        if end_date:
            query = query.where(AuditLog.created_at <= end_date)

        query = query.order_by(AuditLog.created_at.desc())
        query = query.offset(skip).limit(limit)

        result = await self.session.execute(query)
        return result.scalars().all()

    async def count_logs(
        self,
        workspace_id: UUID | None = None,
        project_id: UUID | None = None,
        conversation_id: UUID | None = None,
        user_id: UUID | None = None,
        actor_id: UUID | None = None,
        actor_type: str | None = None,
        action: AuditAction | None = None,
        severity: AuditSeverity | None = None,
        resource_type: str | None = None,
        resource_id: str | None = None,
        request_id: str | None = None,
        session_id: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> int:
        """Count audit logs with filters."""
        query = select(func.count(AuditLog.id))

        if workspace_id:
            query = query.where(AuditLog.workspace_id == workspace_id)
        if project_id:
            query = query.where(AuditLog.project_id == project_id)
        if conversation_id:
            query = query.where(AuditLog.conversation_id == conversation_id)
        if user_id:
            query = query.where(AuditLog.user_id == user_id)
        if actor_id:
            query = query.where(AuditLog.actor_id == actor_id)
        if actor_type:
            query = query.where(AuditLog.actor_type == actor_type)
        if action:
            query = query.where(AuditLog.action == action)
        if severity:
            query = query.where(AuditLog.severity == severity)
        if resource_type:
            query = query.where(AuditLog.resource_type == resource_type)
        if resource_id:
            query = query.where(AuditLog.resource_id == resource_id)
        if request_id:
            query = query.where(AuditLog.request_id == request_id)
        if session_id:
            query = query.where(AuditLog.session_id == session_id)
        if start_date:
            query = query.where(AuditLog.created_at >= start_date)
        if end_date:
            query = query.where(AuditLog.created_at <= end_date)

        result = await self.session.execute(query)
        return result.scalar_one()