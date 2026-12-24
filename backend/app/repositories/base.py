"""
Base repository for NexaAI Workspace.

Provides common CRUD operations for all models.
"""
from typing import Generic, TypeVar, Optional, Sequence
from uuid import UUID

from sqlalchemy import select, func, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import SQLModel

ModelType = TypeVar("ModelType", bound=SQLModel)
CreateSchemaType = TypeVar("CreateSchemaType", bound=SQLModel)
UpdateSchemaType = TypeVar("UpdateSchemaType", bound=SQLModel)


class BaseRepository(Generic[ModelType, CreateSchemaType, UpdateSchemaType]):
    """Base repository with common CRUD operations."""

    def __init__(self, session: AsyncSession, model: type[ModelType]):
        self.session = session
        self.model = model

    # ============================================================
    # CREATE
    # ============================================================

    async def create(self, obj_in: CreateSchemaType) -> ModelType:
        """Create a new record."""
        db_obj = self.model.model_validate(obj_in)
        self.session.add(db_obj)
        await self.session.commit()
        await self.session.refresh(db_obj)
        return db_obj

    async def create_with_id(self, obj_in: CreateSchemaType, **extra_fields) -> ModelType:
        """Create a new record with extra fields."""
        obj_data = obj_in.model_dump()
        obj_data.update(extra_fields)
        db_obj = self.model.model_validate(obj_data)
        self.session.add(db_obj)
        await self.session.commit()
        await self.session.refresh(db_obj)
        return db_obj

    # ============================================================
    # READ
    # ============================================================

    async def get(self, id: UUID) -> Optional[ModelType]:
        """Get record by ID."""
        result = await self.session.execute(
            select(self.model).where(self.model.id == id)
        )
        return result.scalar_one_or_none()

    async def get_by_field(self, field: str, value) -> Optional[ModelType]:
        """Get record by arbitrary field."""
        column = getattr(self.model, field)
        result = await self.session.execute(
            select(self.model).where(column == value)
        )
        return result.scalar_one_or_none()

    async def list(
        self,
        skip: int = 0,
        limit: int = 100,
        filters: dict | None = None,
        order_by: str = "created_at",
        order_desc: bool = True,
    ) -> Sequence[ModelType]:
        """List records with pagination and filters."""
        query = select(self.model)

        if filters:
            for field, value in filters.items():
                if hasattr(self.model, field):
                    column = getattr(self.model, field)
                    query = query.where(column == value)

        # Order
        order_column = getattr(self.model, order_by, self.model.created_at)
        if order_desc:
            query = query.order_by(order_column.desc())
        else:
            query = query.order_by(order_column.asc())

        # Paginate
        query = query.offset(skip).limit(limit)

        result = await self.session.execute(query)
        return result.scalars().all()

    async def count(self, filters: dict | None = None) -> int:
        """Count records with filters."""
        query = select(func.count(self.model.id))

        if filters:
            for field, value in filters.items():
                if hasattr(self.model, field):
                    column = getattr(self.model, field)
                    query = query.where(column == value)

        result = await self.session.execute(query)
        return result.scalar_one()

    # ============================================================
    # UPDATE
    # ============================================================

    async def update(self, db_obj: ModelType, obj_in: UpdateSchemaType) -> ModelType:
        """Update a record."""
        update_data = obj_in.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(db_obj, field, value)

        self.session.add(db_obj)
        await self.session.commit()
        await self.session.refresh(db_obj)
        return db_obj

    async def update_by_id(self, id: UUID, obj_in: UpdateSchemaType) -> Optional[ModelType]:
        """Update a record by ID."""
        db_obj = await self.get(id)
        if not db_obj:
            return None
        return await self.update(db_obj, obj_in)

    # ============================================================
    # DELETE
    # ============================================================

    async def delete(self, id: UUID) -> bool:
        """Delete a record by ID."""
        db_obj = await self.get(id)
        if not db_obj:
            return False

        await self.session.delete(db_obj)
        await self.session.commit()
        return True

    async def soft_delete(self, id: UUID) -> bool:
        """Soft delete a record (if model supports it)."""
        db_obj = await self.get(id)
        if not db_obj:
            return False

        if hasattr(db_obj, "is_deleted"):
            db_obj.is_deleted = True
            if hasattr(db_obj, "deleted_at"):
                from datetime import UTC, datetime
                db_obj.deleted_at = datetime.now(UTC)
            self.session.add(db_obj)
            await self.session.commit()
            return True

        return await self.delete(id)

    # ============================================================
    # BULK OPERATIONS
    # ============================================================

    async def bulk_create(self, objs_in: list[CreateSchemaType]) -> list[ModelType]:
        """Create multiple records."""
        db_objs = [self.model.model_validate(obj) for obj in objs_in]
        self.session.add_all(db_objs)
        await self.session.commit()
        for obj in db_objs:
            await self.session.refresh(obj)
        return db_objs

    async def bulk_delete(self, ids: list[UUID]) -> int:
        """Delete multiple records."""
        result = await self.session.execute(
            delete(self.model).where(self.model.id.in_(ids))
        )
        await self.session.commit()
        return result.rowcount

    # ============================================================
    # UTILITY
    # ============================================================

    async def exists(self, id: UUID) -> bool:
        """Check if record exists."""
        result = await self.session.execute(
            select(func.count(self.model.id)).where(self.model.id == id)
        )
        return result.scalar_one() > 0

    async def get_or_create(
        self,
        defaults: dict | None = None,
        **kwargs,
    ) -> tuple[ModelType, bool]:
        """Get or create a record."""
        query = select(self.model)
        for field, value in kwargs.items():
            if hasattr(self.model, field):
                column = getattr(self.model, field)
                query = query.where(column == value)

        result = await self.session.execute(query)
        obj = result.scalar_one_or_none()

        if obj:
            return obj, False

        create_data = {**kwargs}
        if defaults:
            create_data.update(defaults)

        obj = await self.create(self.model.model_validate(create_data))
        return obj, True