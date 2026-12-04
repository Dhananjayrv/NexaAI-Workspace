"""
Usage tracking service for NexaAI Workspace.

Handles usage recording, limits, API key management, and analytics.
"""
from datetime import UTC, datetime
from typing: Optional
from uuid import UUID

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import NotFoundError, ForbiddenError, ErrorCode
from app.core.security import generate_api_key, hash_api_key, verify_api_key
from app.models import (
    UsageRecord,
    UsageRecordCreate,
    UsageSummary,
    UsageAggregationPeriod,
    APIKey,
    APIKeyCreate,
    APIKeyUpdate,
    APIKeyUsage,
    User,
    Workspace,
)


class UsageService:
    """Usage tracking and API key management service."""

    def __init__(self, session: AsyncSession, workspace_id: UUID):
        self.session = session
        self.workspace_id = workspace_id

    # ============================================================
    # USAGE RECORDING
    # ============================================================

    async def record_usage(self, usage_in: UsageRecordCreate) -> UsageRecord:
        """Record a usage event."""
        usage = UsageRecord(
            workspace_id=usage_in.workspace_id,
            user_id=usage_in.user_id,
            project_id=usage_in.project_id,
            conversation_id=usage_in.conversation_id,
            ai_provider_id=usage_in.ai_provider_id,
            usage_type=usage_in.usage_type,
            quantity=usage_in.quantity,
            unit=usage_in.unit,
            cost_usd=usage_in.cost_usd,
            model_name=usage_in.model_name,
            input_tokens=usage_in.input_tokens,
            output_tokens=usage_in.output_tokens,
            total_tokens=usage_in.total_tokens,
            request_id=usage_in.request_id,
            metadata=usage_in.metadata or {},
        )

        self.session.add(usage)

        # Update summary (would be done by background job in production)
        await self._update_summary(usage)

        await self.session.commit()
        await self.session.refresh(usage)

        return usage

    async def _update_summary(self, usage: UsageRecord) -> None:
        """Update usage summary aggregates."""
        # This would be more sophisticated in production
        # For now, we'll rely on scheduled aggregation jobs
        pass

    # ============================================================
    # USAGE QUERIES
    # ============================================================

    async def list_records(
        self,
        pagination,
        user_id: UUID | None = None,
        project_id: UUID | None = None,
        conversation_id: UUID | None = None,
        ai_provider_id: UUID | None = None,
        usage_type: str | None = None,
        model_name: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> tuple[list[UsageRecord], int]:
        """List usage records with filters."""
        query = select(UsageRecord).where(UsageRecord.workspace_id == self.workspace_id)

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

        # Count
        count_result = await self.session.execute(
            select(func.count()).select_from(query.subquery())
        )
        count = count_result.scalar_one()

        # Paginate
        query = query.order_by(UsageRecord.created_at.desc())
        query = query.offset(pagination.offset).limit(pagination.limit)
        result = await self.session.execute(query)
        records = list(result.scalars().all())

        return records, count

    async def list_user_records(
        self,
        user_id: UUID,
        pagination,
        project_id: UUID | None = None,
        conversation_id: UUID | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> tuple[list[UsageRecord], int]:
        """List usage records for a specific user."""
        return await self.list_records(
            pagination,
            user_id=user_id,
            project_id=project_id,
            conversation_id=conversation_id,
            start_date=start_date,
            end_date=end_date,
        )

    async def get_summary(
        self,
        period: str,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        group_by: str | None = None,
    ) -> list[UsageSummary]:
        """Get aggregated usage summary."""
        # Map period string to enum
        period_map = {
            "minute": UsageAggregationPeriod.MINUTE,
            "hour": UsageAggregationPeriod.HOUR,
            "day": UsageAggregationPeriod.DAY,
            "week": UsageAggregationPeriod.WEEK,
            "month": UsageAggregationPeriod.MONTH,
            "year": UsageAggregationPeriod.YEAR,
        }
        period_enum = period_map.get(period, UsageAggregationPeriod.DAY)

        query = select(UsageSummary).where(
            UsageSummary.workspace_id == self.workspace_id,
            UsageSummary.period == period_enum,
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
        return list(result.scalars().all())

    async def get_user_summary(
        self,
        user_id: UUID,
        period: str,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> list[UsageSummary]:
        """Get usage summary for a specific user."""
        period_map = {
            "minute": UsageAggregationPeriod.MINUTE,
            "hour": UsageAggregationPeriod.HOUR,
            "day": UsageAggregationPeriod.DAY,
            "week": UsageAggregationPeriod.WEEK,
            "month": UsageAggregationPeriod.MONTH,
            "year": UsageAggregationPeriod.YEAR,
        }
        period_enum = period_map.get(period, UsageAggregationPeriod.DAY)

        query = select(UsageSummary).where(
            UsageSummary.workspace_id == self.workspace_id,
            UsageSummary.user_id == user_id,
            UsageSummary.period == period_enum,
        )

        if start_date:
            query = query.where(UsageSummary.period_start >= start_date)
        if end_date:
            query = query.where(UsageSummary.period_end <= end_date)

        query = query.order_by(UsageSummary.period_start.desc())
        result = await self.session.execute(query)
        return list(result.scalars().all())

    # ============================================================
    # USAGE LIMITS
    # ============================================================

    async def get_limits(self, workspace: Workspace) -> dict:
        """Get workspace usage limits."""
        # Get current month usage
        start_of_month = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        result = await self.session.execute(
            select(
                func.sum(UsageRecord.total_tokens).label("total_tokens"),
                func.sum(UsageRecord.cost_usd).label("total_cost"),
                func.count(UsageRecord.id).label("request_count"),
            )
            .where(
                UsageRecord.workspace_id == workspace.id,
                UsageRecord.created_at >= start_of_month,
            )
        )
        row = result.mappings().first()

        return {
            "members": {
                "current": 0,  # Would query workspace members
                "limit": workspace.max_members,
            },
            "projects": {
                "current": 0,  # Would query projects
                "limit": workspace.max_projects,
            },
            "storage_gb": {
                "current": 0,  # Would query files
                "limit": workspace.max_storage_gb,
            },
            "api_calls_this_month": {
                "current": row["request_count"] or 0,
                "limit": workspace.max_api_calls_per_month,
            },
            "tokens_this_month": {
                "current": row["total_tokens"] or 0,
                "limit": workspace.max_api_calls_per_month * 1000,  # Rough estimate
            },
            "cost_this_month_usd": float(row["total_cost"] or 0),
        }

    async def get_user_limits(self, user_id: UUID) -> dict:
        """Get user usage limits."""
        # User-level limits would be based on plan
        return {
            "daily_requests": {"current": 0, "limit": 1000},
            "daily_tokens": {"current": 0, "limit": 100000},
        }

    # ============================================================
    # API KEY MANAGEMENT
    # ============================================================

    async def create_api_key(self, user: User, api_key_in: APIKeyCreate) -> APIKey:
        """Create a new API key."""
        full_key, prefix, suffix = generate_api_key()

        api_key = APIKey(
            workspace_id=api_key_in.workspace_id,
            user_id=user.id,
            name=api_key_in.name,
            description=api_key_in.description,
            scopes=api_key_in.scopes or [],
            rate_limit=api_key_in.rate_limit,
            key_hash=hash_api_key(full_key),
            key_prefix=prefix,
            key_suffix=suffix,
            expires_at=api_key_in.expires_at,
        )

        self.session.add(api_key)
        await self.session.commit()
        await self.session.refresh(api_key)

        # Return the full key (only time it's shown)
        api_key._full_key = full_key  # Attach for response

        return api_key

    async def list_api_keys(
        self,
        pagination,
        user_id: UUID | None = None,
        is_active: bool | None = None,
    ) -> tuple[list[APIKey], int]:
        """List API keys."""
        query = select(APIKey).where(APIKey.workspace_id == self.workspace_id)

        if user_id:
            query = query.where(APIKey.user_id == user_id)
        if is_active is not None:
            query = query.where(APIKey.is_active == is_active)

        # Count
        count_result = await self.session.execute(
            select(func.count()).select_from(query.subquery())
        )
        count = count_result.scalar_one()

        # Paginate
        query = query.order_by(APIKey.created_at.desc())
        query = query.offset(pagination.offset).limit(pagination.limit)
        result = await self.session.execute(query)
        keys = list(result.scalars().all())

        return keys, count

    async def list_user_api_keys(self, user_id: UUID, pagination) -> tuple[list[APIKey], int]:
        """List API keys for a user."""
        return await self.list_api_keys(pagination, user_id=user_id)

    async def get_api_key(self, key_id: UUID) -> APIKey | None:
        """Get API key by ID."""
        result = await self.session.execute(
            select(APIKey).where(APIKey.id == key_id)
        )
        return result.scalar_one_or_none()

    async def verify_api_key(self, api_key: str) -> APIKey | None:
        """Verify API key and return key record."""
        prefix = api_key[:12] if len(api_key) >= 12 else api_key

        result = await self.session.execute(
            select(APIKey).where(
                APIKey.key_prefix == prefix,
                APIKey.is_active == True,
            )
        )
        candidates = result.scalars().all()

        for candidate in candidates:
            if candidate.verify_key(api_key):
                # Check expiration
                if candidate.expires_at and candidate.expires_at < datetime.now(UTC):
                    return None
                return candidate

        return None

    async def update_api_key(
        self, key_id: UUID, user_id: UUID, api_key_in: APIKeyUpdate
    ) -> APIKey | None:
        """Update API key."""
        result = await self.session.execute(
            select(APIKey).where(
                APIKey.id == key_id,
                APIKey.user_id == user_id,
            )
        )
        api_key = result.scalar_one_or_none()
        if not api_key:
            return None

        update_data = api_key_in.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(api_key, field, value)

        self.session.add(api_key)
        await self.session.commit()
        await self.session.refresh(api_key)

        return api_key

    async def revoke_api_key(self, key_id: UUID, user_id: UUID, reason: str | None = None) -> None:
        """Revoke API key."""
        result = await self.session.execute(
            select(APIKey).where(
                APIKey.id == key_id,
                APIKey.user_id == user_id,
            )
        )
        api_key = result.scalar_one_or_none()
        if not api_key:
            raise NotFoundError("APIKey", key_id)

        api_key.is_active = False
        api_key.revoked_at = datetime.now(UTC)
        api_key.revoked_reason = reason
        self.session.add(api_key)
        await self.session.commit()

    async def rotate_api_key(self, key_id: UUID, user_id: UUID) -> APIKey | None:
        """Rotate API key (generate new key value)."""
        result = await self.session.execute(
            select(APIKey).where(
                APIKey.id == key_id,
                APIKey.user_id == user_id,
            )
        )
        api_key = result.scalar_one_or_none()
        if not api_key:
            return None

        full_key, prefix, suffix = generate_api_key()
        api_key.key_hash = hash_api_key(full_key)
        api_key.key_prefix = prefix
        api_key.key_suffix = suffix
        api_key.revoked_at = None
        api_key.is_active = True

        self.session.add(api_key)
        await self.session.commit()
        await self.session.refresh(api_key)

        # Attach full key for response
        api_key._full_key = full_key

        return api_key


# Import at bottom
from app.core.security import generate_api_key, hash_api_key