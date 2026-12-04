"""
AI Provider repository for NexaAI Workspace.
"""
from typing: Optional, Sequence
from uuid: UUID

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio: AsyncSession

from app.models import AIProvider, AIProviderCreate, AIProviderUpdate, AIModel
from app.repositories.base import BaseRepository


class AIProviderRepository(BaseRepository[AIProvider, AIProviderCreate, AIProviderUpdate]):
    """AI Provider repository with provider-specific queries."""

    def __init__(self, session: AsyncSession):
        super().__init__(session, AIProvider)

    async def get_default(self, workspace_id: UUID) -> Optional[AIProvider]:
        """Get default provider for workspace."""
        result = await self.session.execute(
            select(AIProvider).where(
                AIProvider.workspace_id == workspace_id,
                AIProvider.is_default == True,
                AIProvider.status == "active",
            )
        )
        return result.scalar_one_or_none()

    async def list_workspace_providers(
        self,
        workspace_id: UUID,
        skip: int = 0,
        limit: int = 100,
        provider_type: str | None = None,
        status: str | None = None,
    ) -> Sequence[AIProvider]:
        """List providers in a workspace."""
        filters = {"workspace_id": workspace_id}
        if provider_type:
            filters["provider_type"] = provider_type
        if status:
            filters["status"] = status

        return await self.list(skip, limit, filters=filters)

    # Global model catalog
    async def get_catalog_model(self, model_id: str) -> Optional[AIModel]:
        """Get model from global catalog."""
        result = await self.session.execute(
            select(AIModel).where(AIModel.model_id == model_id)
        )
        return result.scalar_one_or_none()

    async def list_catalog_models(
        self,
        skip: int = 0,
        limit: int = 100,
        provider_type: str | None = None,
        capability: str | None = None,
        deprecated: bool = False,
    ) -> Sequence[AIModel]:
        """List models from global catalog."""
        query = select(AIModel)

        if not deprecated:
            query = query.where(AIModel.is_deprecated == False)

        if provider_type:
            query = query.where(AIModel.provider_type == provider_type)

        if capability:
            query = query.where(AIModel.capabilities.contains([capability]))

        query = query.offset(skip).limit(limit)
        result = await self.session.execute(query)
        return result.scalars().all()