"""
Health check routes for NexaAI Workspace.

Provides health, readiness, and liveness endpoints for monitoring
and load balancer integration.
"""
from fastapi import APIRouter, Depends, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AsyncSessionDep
from app.core.config import settings
from app.core.db_async import async_engine

router = APIRouter()


@router.get(
    "/",
    summary="Basic health check",
    description="Simple health check for load balancers. Returns 200 if service is running.",
    response_description="Service status",
)
async def health_check():
    """Basic health check endpoint."""
    return {
        "status": "healthy",
        "service": "nexaai-workspace",
        "version": "0.1.0",
        "environment": settings.FASTAPI_ENV,
    }


@router.get(
    "/ready",
    summary="Readiness check",
    description="Checks if service is ready to handle requests (database connectivity).",
    response_description="Readiness status",
)
async def readiness_check(session: AsyncSessionDep):
    """Readiness check including database connectivity."""
    try:
        await session.execute(text("SELECT 1"))
        db_status = "connected"
    except Exception as e:
        db_status = f"disconnected: {str(e)}"

    return {
        "status": "ready" if db_status == "connected" else "not ready",
        "database": db_status,
        "environment": settings.FASTAPI_ENV,
    }


@router.get(
    "/live",
    summary="Liveness check",
    description="Kubernetes liveness probe endpoint.",
    response_description="Liveness status",
)
async def liveness_check():
    """Liveness check for Kubernetes."""
    return {"status": "alive"}


@router.get(
    "/info",
    summary="System information",
    description="Returns system information including version, environment, and feature flags.",
    response_description="System information",
)
async def system_info():
    """System information endpoint."""
    return {
        "name": settings.PROJECT_NAME,
        "version": "0.1.0",
        "environment": settings.FASTAPI_ENV,
        "api_version": "v1",
        "features": {
            "rag": settings.FEATURE_RAG,
            "file_upload": settings.FEATURE_FILE_UPLOAD,
            "billing": settings.FEATURE_BILLING,
            "api_keys": settings.FEATURE_API_KEYS,
            "workspaces": settings.FEATURE_WORKSPACES,
            "teams": settings.FEATURE_TEAMS,
            "analytics": settings.FEATURE_ANALYTICS,
            "webhooks": settings.FEATURE_WEBHOOKS,
        },
        "providers": {
            "openai": bool(settings.OPENAI_API_KEY),
            "anthropic": bool(settings.ANTHROPIC_API_KEY),
            "google": bool(settings.GOOGLE_API_KEY),
            "groq": bool(settings.GROQ_API_KEY),
            "mistral": bool(settings.MISTRAL_API_KEY),
            "cohere": bool(settings.COHERE_API_KEY),
            "ollama": bool(settings.OLLAMA_BASE_URL),
        },
        "contact": {
            "email": "kdhananjay444@gmail.com",
            "github": "https://github.com/Dhananjayrv",
            "linkedin": "https://www.linkedin.com/in/dhananjay-kumar-singh-1b2688236/",
        },
    }