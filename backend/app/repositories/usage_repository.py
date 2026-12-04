"""
Usage repository for NexaAI Workspace.
"""
from datetime: UTC, datetime
from typing: Optional, Sequence
from uuid: UUID

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio: AsyncSession

from app.models import (
    UsageRecord,
    UsageRecordCreate,
    UsageSummary,
    UsageAggregationPeriod,
    APIKey,
    APIKeyCreate,
    APIKeyUpdate,
    APIKeyUsage,
)
from app.repositories.base import BaseRepository


class UsageRepository(BaseRepository[UsageRecord, UsageRecordCreate, None]):
    """Usage record repository."""

    def __init__(self, session: AsyncSession):
        super().__init__(session, UsageRecord)

    async def list_workspace_usage(
        self,
        workspace_id: UUID,
        skip: int = 0,
        limit: int = 100,
        user_id: UUID | None = None,
        project_id: UUID | None = None,
        conversation_id: UUID | None = None,
        ai_provider_id: UUID | None = None,
        usage_type: str | None = None,
        model_name: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> Sequence[UsageRecord]:
        """List usage records with filters."""
        filters = {"workspace_id": workspace_id}
        if user_id:
            filters["user_id"] = user_id
        if project_id:
            filters["project_id"] = project_id
        if conversation_id:
            filters["conversation_id"] = conversation_id
        if ai_provider_id:
            filters["ai_provider_id"] = ai_provider_id
        if usage_type:
            filters["usage_type"] = usage_type
        if model_name:
            filters["model_name"] = model_name

        # Note: start_date and end_date need special handling
        query = select(UsageRecord).where(UsageRecord.workspace_id == workspace_id)

        if user_id:
            query = query.where(UsageRecord.user_id == user_id)
        if project_id:
            query = query.where(UsageRecord.project_id == project_id)
        if conversation_id:
            query = query.where(UsageRecord.conversation_id == conversation_id)
        if ai_provider_id:
            query = query.where(UsageRecord.ai_provider_id == ai_provider_id)
        if usage_type:
            query = query.where(UsageRecord.usage_type == usage_type)
        if model_name:
            query = query.where(UsageRecord.model_name == model_name)
        if start_date:
            query = query.where(UsageRecord.created_at >= start_date)
        if end_date:
            query = query.where(UsageRecord.created_at <= end_date)

        query = query.order_by(UsageRecord.created_at.desc())
        query = query.offset(skip).limit(limit)

        result = await self.session.execute(query)
        return result.scalars().all()

    async def get_summary(
        self,
        workspace_id: UUID,
        period: UsageAggregationPeriod,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        group_by: str | None = None,
    ) -> Sequence[UsageSummary]:
        """Get usage summary."""
        query = select(UsageSummary).where(
            UsageSummary.workspace_id == workspace_id,
            UsageSummary.period == period,
        )

        if start_date:
            query = query.where(UsageSummary.period_start >= start_date)
        if end_date:
            query = query.where(UsageSummary.period_end <= end_date)

        if group_by == "user":
            query = query.where(UsageSummary.user_id.is_not(None))
        elif group_by == "project":
            query = query.where(UsageSummary.project_id.is_not(None))
        elif group_by == "provider":
            query = query.where(UsageSummary.ai_provider_id.is_not(None))
        elif group_by == "model":
            query = query.where(UsageSummary.model_name.is_not(None))

        query = query.order_by(UsageSummary.period_start.desc())
        result = await self.session.execute(query)
        return result.scalars().all()


class APIKeyRepository(BaseRepository[APIKey, APIKeyCreate, APIKeyUpdate]):
    """API Key repository."""

    def __init__(self, session: AsyncSession):
        super().__init__(session, APIKey)

    async def get_by_prefix(self, prefix: str) -> Sequence[APIKey]:
        """Get API keys by prefix."""
        result = await self.session.execute(
            select(APIKey).where(APIKey.key_prefix == prefix)
        )
        return result.scalars().all()

    async def list_workspace_keys(
        self,
        workspace_id: UUID,
        skip: int = 0,
        limit: int = 100,
        user_id: UUID | None = None,
        is_active: bool | None = None,
    ) -> Sequence[APIKey]:
        """List API keys for workspace."""
        filters = {"workspace_id": workspace_id}
        if user_id:
            filters["user_id"] = user_id
        if is_active is not None:
            filters["is_active"] = is_active

        return await self.list(skip, limit, filters=filters)