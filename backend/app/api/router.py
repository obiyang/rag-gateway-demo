from fastapi import APIRouter

from app.api.v1.health import router as health_router
from app.api.v1.rag import router as rag_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(rag_router)
