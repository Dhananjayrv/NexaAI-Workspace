"""
User service for NexaAI Workspace.

Handles user management operations for admin and profile management.
"""
from typing: Optional
from uuid import UUID

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, ConflictError, ErrorCode
from app.core.security import get_password_hash
from app.models import User, UserCreate, UserUpdate


class UserService:
    """User management service."""

    def __init__(self, session: AsyncSession):
        self.session = session

    # ============================================================
    # USER LOOKUP
    # ============================================================

    async def get_user_by_id(self, user_id: UUID) -> User | None:
        """Get user by ID."""
        result = await self.session.execute(
            select(User).where(User.id == user_id)
        )
        return result.scalar_one_or_none()

    async def get_user_by_email(self, email: str) -> User | None:
        """Get user by email."""
        result = await self.session.execute(
            select(User).where(User.email == email)
        )
        return result.scalar_one_or_none()

    # ============================================================
    # USER CRUD
    # ============================================================

    async def create_user(self, user_create: UserCreate) -> User:
        """Create a new user."""
        existing = await self.get_user_by_email(user_create.email)
        if existing:
            raise ConflictError(
                message="Email already registered",
                error_code=ErrorCode.DUPLICATE_EMAIL,
            )

        hashed_password = get_password_hash(user_create.password)

        user = User(
            email=user_create.email,
            hashed_password=hashed_password,
            full_name=user_create.full_name,
            is_active=True,
            is_superuser=False,
            email_verified=False,
        )

        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)

        return user

    async def update_user(self, user: User, user_in: UserUpdate) -> User:
        """Update user."""
        update_data = user_in.model_dump(exclude_unset=True)

        if "password" in update_data:
            update_data["hashed_password"] = get_password_hash(update_data.pop("password"))

        if "email" in update_data:
            new_email = update_data["email"]
            existing = await self.get_user_by_email(new_email)
            if existing and existing.id != user.id:
                raise ConflictError(
                    message="Email already in use",
                    error_code=ErrorCode.DUPLICATE_EMAIL,
                )
            update_data["email_verified"] = False

        for field, value in update_data.items():
            setattr(user, field, value)

        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)

        return user

    async def update_preferences(
        self,
        user: User,
        locale: str | None = None,
        timezone: str | None = None,
        avatar_url: str | None = None,
    ) -> User:
        """Update user preferences."""
        if locale is not None:
            user.locale = locale
        if timezone is not None:
            user.timezone = timezone
        if avatar_url is not None:
            user.avatar_url = avatar_url

        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)

        return user

    async def set_user_active(self, user_id: UUID, is_active: bool) -> User | None:
        """Set user active status."""
        user = await self.get_user_by_id(user_id)
        if not user:
            return None
        user.is_active = is_active
        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)
        return user

    async def delete_user(self, user: User) -> None:
        """Delete user."""
        await self.session.delete(user)
        await self.session.commit()

    async def delete_user_by_id(self, user_id: UUID) -> None:
        """Delete user by ID."""
        user = await self.get_user_by_id(user_id)
        if user:
            await self.delete_user(user)

    # ============================================================
    # USER LISTING
    # ============================================================

    async def list_users(
        self,
        pagination,
        sort,
        email: str | None = None,
        is_active: bool | None = None,
        is_superuser: bool | None = None,
    ) -> tuple[list[User], int]:
        """List users with pagination and filters."""
        query = select(User)

        if email:
            query = query.where(User.email.ilike(f"%{email}%"))
        if is_active is not None:
            query = query.where(User.is_active == is_active)
        if is_superuser is not None:
            query = query.where(User.is_superuser == is_superuser)

        # Count
        count_result = await self.session.execute(
            select(func.count()).select_from(query.subquery())
        )
        count = count_result.scalar_one()

        # Apply sorting
        order_by = sort.get_order_by(User)
        query = query.order_by(order_by)

        # Paginate
        query = query.offset(pagination.offset).limit(pagination.limit)
        result = await self.session.execute(query)
        users = list(result.scalars().all())

        return users, count