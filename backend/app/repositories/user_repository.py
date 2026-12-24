"""
User repository for NexaAI Workspace.
"""
from typing import Optional
from uuid import UUID

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User, UserCreate, UserUpdate
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository[User, UserCreate, UserUpdate]):
    """User repository with user-specific queries."""

    def __init__(self, session: AsyncSession):
        super().__init__(session, User)

    async def get_by_email(self, email: str) -> Optional[User]:
        """Get user by email."""
        return await self.get_by_field("email", email)

    async def get_by_verification_token(self, token: str) -> Optional[User]:
        """Get user by email verification token."""
        return await self.get_by_field("email_verification_token", token)

    async def get_by_reset_token(self, token: str) -> Optional[User]:
        """Get user by password reset token."""
        return await self.get_by_field("password_reset_token", token)

    async def list_users(
        self,
        skip: int = 0,
        limit: int = 100,
        email: str | None = None,
        is_active: bool | None = None,
        is_superuser: bool | None = None,
    ):
        """List users with filters."""
        filters = {}
        if email:
            filters["email"] = email
        if is_active is not None:
            filters["is_active"] = is_active
        if is_superuser is not None:
            filters["is_superuser"] = is_superuser

        return await self.list(skip, limit, filters=filters)