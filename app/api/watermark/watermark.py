from fastapi import (
    APIRouter,
    File,
    Form,
    Header,
    HTTPException,
    UploadFile,
    status,
)
from fastapi.responses import Response
from app.core.config import settings
from app.services.watermark.watermark_service import WatermarkService


router = APIRouter(
    prefix="/api/v1",
    tags=["Watermark"],
)


@router.post("/watermark")
async def apply_watermark(
    pdf: UploadFile = File(...),
    text: str = Form(...),
    x_api_key: str | None = Header(
        default=None,
        alias="X-API-Key",
    ),
):

    # API authentication
    if x_api_key != settings.api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key.",
        )

    # Validate file type
    if pdf.content_type != "application/pdf":
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only PDF files are supported.",
        )

    # Validate watermark text
    text = text.strip()

    if not text:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Watermark text is required.",
        )

    # Read uploaded PDF
    pdf_content = await pdf.read()

    if not pdf_content:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="PDF file is empty.",
        )

    # Validate size
    max_size = (
        settings.max_pdf_size_mb
        * 1024
        * 1024
    )

    if len(pdf_content) > max_size:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=(
                f"Maximum PDF size is "
                f"{settings.max_pdf_size_mb} MB."
            ),
        )

    try:
        result = WatermarkService.apply(
            pdf_content=pdf_content,
            text=text,
        )

    except ValueError as exception:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exception),
        ) from exception

    except Exception as exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to process PDF.",
        ) from exception

    filename = pdf.filename or "document.pdf"

    return Response(
        content=result,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{filename}"'
            ),
        },
    )