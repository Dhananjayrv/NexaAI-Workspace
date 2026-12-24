"""
Async database configuration for NexaAI Workspace.

Provides SQLAlchemy 2.0 async engine and session management
using asyncpg driver for PostgreSQL.
"""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.models import SQLModel


def create_async_engine_from_url(database_url: str) -> AsyncEngine:
    """Create async engine from database URL."""
    # Convert to asyncpg URL if needed
    async_url = database_url
    if async_url.startswith("postgresql+psycopg://"):
        async_url = async_url.replace("postgresql+psycopg://", "postgresql+asyncpg://", 1)
    elif async_url.startswith("postgresql://"):
        async_url = async_url.replace("postgresql://", "postgresql+asyncpg://", 1)

    return create_async_engine(
        async_url,
        pool_pre_ping=True,
        poolclass=NullPool,  # Use NullPool for serverless/serverless-friendly
        echo=settings.FASTAPI_ENV == "development",
    )


# Create async engine
async_engine = create_async_engine_from_url(str(settings.DATABASE_URL))

# Create async session factory
async_session_factory = async_sessionmaker(
    async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    """Dependency for FastAPI to get async database session."""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


@asynccontextmanager
async def get_async_session_context() -> AsyncGenerator[AsyncSession, None]:
    """Context manager for getting async session outside of FastAPI dependency injection."""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db_async() -> None:
    """Initialize database with async engine (creates tables if not using migrations)."""
    # Import all models to register them
    from app.models import (  # noqa: F401
        User,
        Workspace,
        WorkspaceMember,
        WorkspaceInvitation,
        Project,
        Conversation,
        ConversationShare,
        Message,
        MessageReaction,
        AIProvider,
        AIModel,
        File,
        Document,
        DocumentChunk,
        UsageRecord,
        UsageSummary,
        APIKey,
        APIKeyUsage,
        Plan,
        Subscription,
        BillingEvent,
        Invoice,
        AuditLog,
    )

    # Note: In production, use Alembic migrations instead
    # async with async_engine.begin() as conn:
    #     await conn.run_sync(SQLModel.metadata.create_all)


async def close_db_async() -> None:
    """Close async database engine."""
    await async_engine.dispose()


# Backward compatibility: sync engine for legacy code
from sqlmodel import Session, create_engine

sync_engine = create_engine(str(settings.DATABASE_URL), pool_pre_ping=True)


def get_sync_session() -> Session:
    """Get synchronous database session (for legacy code)."""
    return Session(sync_engine)


def init_db_sync(session: Session) -> None:
    """Initialize database with sync engine (legacy)."""
    from app import crud
    from app.models import User, UserCreate

    user = session.exec(
        __import__("sqlmodel").select(User).where(User.email == settings.FIRST_SUPERUSER)
    ).first()
    if not user:
        user_in = UserCreate(
            email=settings.FIRST_SUPERUSER,
            password=settings.FIRST_SUPERUSER_PASSWORD,
            is_superuser=True,
        )
        user = crud.create_user(session=session, user_create=user_in)