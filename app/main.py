from fastapi import FastAPI
from app.api.watermark.watermark import router as watermark_router
from app.core.config import settings


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
)


@app.get("/")
async def root():
    return {
        "service": settings.app_name,
        "status": "running",
    }


@app.get("/health")
async def health():
    return {
        "status": "ok",
    }


app.include_router(watermark_router)