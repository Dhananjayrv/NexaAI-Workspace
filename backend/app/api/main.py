"""
Main API router for NexaAI Workspace.

Routes to the v1 API router.
"""
from fastapi import APIRouter

from app.api.v1.router import api_router as v1_router

api_router = APIRouter()
api_router.include_router(v1_router)