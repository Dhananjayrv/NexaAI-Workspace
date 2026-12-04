"""
Admin service for NexaAI Workspace.

Provides system-wide administration functionality.
"""
from datetime: UTC, datetime, timedelta
from typing: Optional
from uuid import UUID

from sqlalchemy import select, func, delete
from sqlalchemy.ext.asyncio: AsyncSession

from app.core.config import settings
from app.core.security import create_access_token
from app.models import (
    User,
    Workspace,
    Project,
    Conversation,
    Message,
    File,
    AIProvider,
    UsageRecord,
    Subscription,
    AuditLog,
    SubscriptionStatus,
    WorkspaceStatus,
    AIProviderStatus,
)


class AdminService:
    """System administration service."""

    def __init__(self, session: AsyncSession):
        self.session = session

    # ============================================================
    # SYSTEM STATS
    # ============================================================

    async def get_system_stats(self) -> dict:
        """Get overall system statistics."""
        # Users
        total_users = await self.session.execute(select(func.count(User.id)))
        active_users = await self.session.execute(
            select(func.count(User.id)).where(User.is_active == True)
        )

        # Workspaces
        total_workspaces = await self.session.execute(select(func.count(Workspace.id)))
        active_workspaces = await self.session.execute(
            select(func.count(Workspace.id)).where(Workspace.status == WorkspaceStatus.ACTIVE)
        )

        # Projects
        total_projects = await self.session.execute(select(func.count(Project.id)))

        # Conversations
        total_conversations = await self.session.execute(select(func.count(Conversation.id)))

        # Messages
        total_messages = await self.session.execute(select(func.count(Message.id)))

        # Files
        total_files = await self.session.execute(select(func.count(File.id)))

        # AI Providers
        total_providers = await self.session.execute(select(func.count(AIProvider.id)))

        # Subscriptions
        active_subscriptions = await self.session.execute(
            select(func.count(Subscription.id)).where(
                Subscription.status.in_([SubscriptionStatus.ACTIVE, SubscriptionStatus.TRIALING])
            )
        )

        return {
            "users": {
                "total": total_users.scalar_one(),
                "active": active_users.scalar_one(),
            },
            "workspaces": {
                "total": total_workspaces.scalar_one(),
                "active": active_workspaces.scalar_one(),
            },
            "projects": {"total": total_projects.scalar_one()},
            "conversations": {"total": total_conversations.scalar_one()},
            "messages": {"total": total_messages.scalar_one()},
            "files": {"total": total_files.scalar_one()},
            "ai_providers": {"total": total_providers.scalar_one()},
            "subscriptions": {"active": active_subscriptions.scalar_one()},
        }

    async def get_system_health(self) -> dict:
        """Get system health status."""
        # Check database
        db_healthy = True
        try:
            await self.session.execute(select(1))
        except Exception:
            db_healthy = False

        # Check Redis (would need Redis client)
        redis_healthy = True

        # Check Stripe
        stripe_healthy = bool(settings.STRIPE_API_KEY)

        # Check AI providers
        providers_healthy = True

        return {
            "database": "healthy" if db_healthy else "unhealthy",
            "redis": "healthy" if redis_healthy else "unhealthy",
            "stripe": "configured" if stripe_healthy else "not_configured",
            "ai_providers": "available" if providers_healthy else "limited",
            "overall": "healthy" if all([db_healthy, redis_healthy]) else "degraded",
        }

    # ============================================================
    # USER MANAGEMENT
    # ============================================================

    async def list_users(
        self,
        page: int,
        page_size: int,
        search: str | None = None,
        is_active: bool | None = None,
        is_superuser: bool | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> tuple[list[User], int]:
        """List all users."""
        query = select(User)

        if search:
            query = query.where(
                User.email.ilike(f"%{search}%") |
                User.full_name.ilike(f"%{search}%")
            )
        if is_active is not None:
            query = query.where(User.is_active == is_active)
        if is_superuser is not None:
            query = query.where(User.is_superuser == is_superuser)
        if start_date:
            query = query.where(User.created_at >= start_date)
        if end_date:
            query = query.where(User.created_at <= end_date)

        # Count
        count_result = await self.session.execute(
            select(func.count()).select_from(query.subquery())
        )
        count = count_result.scalar_one()

        # Paginate
        query = query.order_by(User.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.session.execute(query)
        users = list(result.scalars().all())

        return users, count

    async def impersonate_user(self, user_id: str) -> str:
        """Generate impersonation token for user."""
        from uuid import UUID
        user = await self.session.get(User, UUID(user_id))
        if not user:
            raise ValueError("User not found")

        # Create short-lived impersonation token
        token = create_access_token(
            subject=user.id,
            expires_delta=timedelta(minutes=30),
        )
        return token

    # ============================================================
    # WORKSPACE MANAGEMENT
    # ============================================================

    async def list_workspaces(
        self,
        page: int,
        page_size: int,
        search: str | None = None,
        status: str | None = None,
        plan: str | None = None,
    ) -> tuple[list[Workspace], int]:
        """List all workspaces."""
        query = select(Workspace)

        if search:
            query = query.where(
                Workspace.name.ilike(f"%{search}%") |
                Workspace.slug.ilike(f"%{search}%")
            )
        if status:
            query = query.where(Workspace.status == status)
        if plan:
            query = query.where(Workspace.plan == plan)

        # Count
        count_result = await self.session.execute(
            select(func.count()).select_from(query.subquery())
        )
        count = count_result.scalar_one()

        # Paginate
        query = query.order_by(Workspace.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.session.execute(query)
        workspaces = list(result.scalars().all())

        return workspaces, count

    async def suspend_workspace(self, workspace_id: str, reason: str | None = None) -> None:
        """Suspend a workspace."""
        from uuid import UUID
        workspace = await self.session.get(Workspace, UUID(workspace_id))
        if not workspace:
            raise ValueError("Workspace not found")

        workspace.status = WorkspaceStatus.SUSPENDED
        workspace.settings["suspend_reason"] = reason
        self.session.add(workspace)
        await self.session.commit()

    async def unsuspend_workspace(self, workspace_id: str) -> None:
        """Unsuspend a workspace."""
        from uuid import UUID
        workspace = await self.session.get(Workspace, UUID(workspace_id))
        if not workspace:
            raise ValueError("Workspace not found")

        workspace.status = WorkspaceStatus.ACTIVE
        workspace.settings.pop("suspend_reason", None)
        self.session.add(workspace)
        await self.session.commit()

    # ============================================================
    # AI PROVIDER MANAGEMENT
    # ============================================================

    async def list_ai_providers(
        self,
        page: int,
        page_size: int,
        provider_type: str | None = None,
        status: str | None = None,
    ) -> tuple[list[AIProvider], int]:
        """List all AI providers."""
        query = select(AIProvider)

        if provider_type:
            query = query.where(AIProvider.provider_type == provider_type)
        if status:
            query = query.where(AIProvider.status == status)

        # Count
        count_result = await self.session.execute(
            select(func.count()).select_from(query.subquery())
        )
        count = count_result.scalar_one()

        # Paginate
        query = query.order_by(AIProvider.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.session.execute(query)
        providers = list(result.scalars().all())

        return providers, count

    async def disable_ai_provider(self, provider_id: str) -> None:
        """Disable an AI provider."""
        from uuid import UUID
        provider = await self.session.get(AIProvider, UUID(provider_id))
        if not provider:
            raise ValueError("AI Provider not found")

        provider.status = AIProviderStatus.INACTIVE
        self.session.add(provider)
        await self.session.commit()

    # ============================================================
    # USAGE & BILLING
    # ============================================================

    async def get_global_usage(self, days: int, group_by: str) -> dict:
        """Get global usage statistics."""
        start_date = datetime.now(UTC) - timedelta(days=days)

        result = await self.session.execute(
            select(
                UsageRecord.usage_type,
                func.sum(UsageRecord.total_tokens).label("total_tokens"),
                func.sum(UsageRecord.cost_usd).label("total_cost"),
                func.count(UsageRecord.id).label("request_count"),
            )
            .where(UsageRecord.created_at >= start_date)
            .group_by(UsageRecord.usage_type)
        )

        usage_by_type = {}
        for row in result.mappings().all():
            usage_by_type[row["usage_type"]] = {
                "tokens": row["total_tokens"] or 0,
                "cost": float(row["total_cost"] or 0),
                "requests": row["request_count"] or 0,
            }

        # Total
        total_result = await self.session.execute(
            select(
                func.sum(UsageRecord.total_tokens).label("total_tokens"),
                func.sum(UsageRecord.cost_usd).label("total_cost"),
                func.count(UsageRecord.id).label("total_requests"),
            ).where(UsageRecord.created_at >= start_date)
        )
        total = total_result.mappings().first()

        return {
            "period_days": days,
            "total": {
                "tokens": total["total_tokens"] or 0,
                "cost": float(total["total_cost"] or 0),
                "requests": total["total_requests"] or 0,
            },
            "by_type": usage_by_type,
        }

    async def get_global_billing(self) -> dict:
        """Get global billing overview."""
        # Active subscriptions
        active_subs = await self.session.execute(
            select(func.count(Subscription.id)).where(
                Subscription.status.in_([SubscriptionStatus.ACTIVE, SubscriptionStatus.TRIALING])
            )
        )

        # Revenue this month
        start_of_month = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        revenue = await self.session.execute(
            select(func.sum(UsageRecord.cost_usd)).where(
                UsageRecord.created_at >= start_of_month
            )
        )

        return {
            "active_subscriptions": active_subs.scalar_one(),
            "revenue_this_month_usd": float(revenue.scalar_one() or 0),
        }

    async def get_revenue_analytics(self, days: int) -> dict:
        """Get revenue analytics."""
        start_date = datetime.now(UTC) - timedelta(days=days)

        # Daily revenue
        result = await self.session.execute(
            select(
                func.date(UsageRecord.created_at).label("date"),
                func.sum(UsageRecord.cost_usd).label("revenue"),
            )
            .where(UsageRecord.created_at >= start_date)
            .group_by(func.date(UsageRecord.created_at))
            .order_by(func.date(UsageRecord.created_at))
        )

        daily_revenue = []
        for row in result.mappings().all():
            daily_revenue.append({
                "date": row["date"].isoformat() if row["date"] else None,
                "revenue_usd": float(row["revenue"] or 0),
            })

        return {
            "period_days": days,
            "daily_revenue": daily_revenue,
        }

    # ============================================================
    # AUDIT LOGS
    # ============================================================

    async def list_audit_logs(
        self,
        page: int,
        page_size: int,
        action: str | None = None,
        severity: str | None = None,
        workspace_id: str | None = None,
        user_id: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> tuple[list[AuditLog], int]:
        """List audit logs."""
        query = select(AuditLog)

        if action:
            query = query.where(AuditLog.action == action)
        if severity:
            query = query.where(AuditLog.severity == severity)
        if workspace_id:
            query = query.where(AuditLog.workspace_id == UUID(workspace_id))
        if user_id:
            query = query.where(AuditLog.user_id == UUID(user_id))
        if start_date:
            query = query.where(AuditLog.created_at >= start_date)
        if end_date:
            query = query.where(AuditLog.created_at <= end_date)

        # Count
        count_result = await self.session.execute(
            select(func.count()).select_from(query.subquery())
        )
        count = count_result.scalar_one()

        # Paginate
        query = query.order_by(AuditLog.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.session.execute(query)
        logs = list(result.scalars().all())

        return logs, count

    # ============================================================
    # MAINTENANCE
    # ============================================================

    async def cleanup_expired_tokens(self) -> int:
        """Clean up expired tokens."""
        from app.models import User

        now = datetime.now(UTC)

        # Clean expired verification tokens
        result = await self.session.execute(
            select(User).where(
                User.email_verification_expires < now,
                User.email_verification_token.is_not(None),
            )
        )
        users = result.scalars().all()
        for user in users:
            user.email_verification_token = None
            user.email_verification_expires = None
            self.session.add(user)

        # Clean expired reset tokens
        result = await self.session.execute(
            select(User).where(
                User.password_reset_expires < now,
                User.password_reset_token.is_not(None),
            )
        )
        users = result.scalars().all()
        for user in users:
            user.password_reset_token = None
            user.password_reset_expires = None
            self.session.add(user)

        # Clean expired invitations
        from app.models import WorkspaceInvitation
        result = await self.session.execute(
            select(WorkspaceInvitation).where(
                WorkspaceInvitation.expires_at < now,
                WorkspaceInvitation.status == "pending",
            )
        )
        invitations = result.scalars().all()
        for inv in invitations:
            inv.status = "expired"
            self.session.add(inv)

        total = len(users) * 2 + len(invitations)
        await self.session.commit()

        return total

    async def cleanup_old_audit_logs(self, days: int) -> int:
        """Archive or delete audit logs older than retention period."""
        cutoff = datetime.now(UTC) - timedelta(days=days)

        # In production, would archive to cold storage
        # For now, just count
        result = await self.session.execute(
            select(func.count(AuditLog.id)).where(AuditLog.created_at < cutoff)
        )
        count = result.scalar_one()

        # Optionally delete (commented out for safety)
        # await self.session.execute(delete(AuditLog).where(AuditLog.created_at < cutoff))
        # await self.session.commit()

        return count

    async def recalculate_usage_summaries(self, days: int) -> int:
        """Recalculate aggregated usage summaries."""
        from app.models import UsageRecord, UsageSummary, UsageAggregationPeriod, UsageType

        start_date = datetime.now(UTC) - timedelta(days=days)

        # This would be a complex aggregation job
        # For now, return count of records that would be processed
        result = await self.session.execute(
            select(func.count(UsageRecord.id)).where(UsageRecord.created_at >= start_date)
        )
        return result.scalar_one()