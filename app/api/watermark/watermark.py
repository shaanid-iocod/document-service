from fastapi import APIRouter, File, Form, Header, UploadFile
from fastapi.responses import Response
from app.services.watermark.watermark_service import WatermarkService

router = APIRouter(prefix="/api/v1/crm", tags=["Watermark"])

@router.post("/watermark")
async def apply_watermark(
    pdf: UploadFile = File(default=None),
    file: UploadFile = File(default=None),
    text: str = Form(...),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
):
    result_bytes, content_type, filename = await WatermarkService.execute(
        pdf=pdf,
        file=file,
        text=text,
        x_api_key=x_api_key,
    )
    return Response(
        content=result_bytes,
        media_type=content_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )