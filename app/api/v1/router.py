from fastapi import APIRouter
from app.api.v1.endpoints.watermark import router as watermark_router

api_router = APIRouter(prefix="/api/v1/crm")
api_router.include_router(watermark_router)
