from fastapi import APIRouter
from backend.api.endpoints import video, stats

api_router = APIRouter()
api_router.include_router(video.router)
api_router.include_router(stats.router)
