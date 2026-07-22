from fastapi import APIRouter, File, Form, Header, UploadFile
from fastapi.responses import Response
from app.services.watermark_service import WatermarkService

router = APIRouter(tags=["Watermark"])

@router.post("/watermark")
async def apply_watermark(
    file: UploadFile = File(...),
    text: str = Form(...),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
):
    content, mime_type = await WatermarkService.execute(file, text, x_api_key)
    
    return Response(content, media_type=mime_type)
