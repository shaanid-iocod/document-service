import fitz
from fastapi import HTTPException, status, UploadFile
from app.core.config import settings

# Suppress harmless MuPDF syntax and parser warnings (e.g. from DomPDF outputs) in logs
fitz.TOOLS.mupdf_display_errors(False)

class WatermarkService:

    @classmethod
    async def execute(
        cls,
        pdf: UploadFile | None,
        file: UploadFile | None,
        text: str,
        x_api_key: str | None,
    ) -> tuple[bytes, str, str]:
        # 1. API authentication
        if x_api_key != settings.api_key:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid API key.",
            )

        # 2. Extract uploaded file
        uploaded_file = pdf or file
        if not uploaded_file:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="No file uploaded.",
            )

        # 3. Validate file type
        allowed_content_types = ["application/pdf", "image/png", "image/jpeg", "image/jpg"]
        if uploaded_file.content_type not in allowed_content_types:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="Only PDF and Image (PNG, JPEG) files are supported.",
            )

        # 4. Validate watermark text
        text = text.strip()
        if not text:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Watermark text is required.",
            )

        # 5. Read uploaded file content
        file_content = await uploaded_file.read()
        if not file_content:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Uploaded file is empty.",
            )

        # 6. Validate size
        max_size = (
            settings.max_pdf_size_mb
            * 1024
            * 1024
        )
        if len(file_content) > max_size:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Maximum file size is {settings.max_pdf_size_mb} MB.",
            )

        # 7. Apply watermark
        try:
            result_bytes = cls.apply(
                pdf_content=file_content,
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
                detail="Failed to process file.",
            ) from exception

        filename = uploaded_file.filename or "document.pdf"
        return result_bytes, uploaded_file.content_type, filename

    @staticmethod
    def apply(pdf_content: bytes, text: str) -> bytes:

        if not pdf_content:
            raise ValueError("File content cannot be empty.")

        text = text.strip()

        if not text:
            raise ValueError("Watermark text cannot be empty.")

        # Auto-detect if input is PDF or an Image
        if pdf_content.startswith(b"%PDF"):
            return WatermarkService._apply_to_pdf(pdf_content, text)
        else:
            return WatermarkService._apply_to_image(pdf_content, text)

    @staticmethod
    def _apply_to_pdf(pdf_content: bytes, text: str) -> bytes:
        try:
            document = fitz.open(
                stream=pdf_content,
                filetype="pdf",
            )
        except Exception as exception:
            raise ValueError(
                "Invalid PDF document."
            ) from exception

        try:
            if document.page_count == 0:
                raise ValueError(
                    "PDF contains no pages."
                )

            w_docs = {}
            try:
                for page in document:
                    rect = page.rect
                    size_key = (rect.width, rect.height)
                    if size_key not in w_docs:
                        w_docs[size_key] = WatermarkService._create_watermark_pdf(
                            text=text,
                            rect=rect,
                        )

                    w_doc = w_docs[size_key]
                    page.show_pdf_page(rect, w_doc, 0, overlay=True)

                return document.tobytes(
                    garbage=4,
                    deflate=True,
                )
            finally:
                for w_doc in w_docs.values():
                    w_doc.close()

        finally:
            document.close()

    @staticmethod
    def _apply_to_image(image_content: bytes, text: str) -> bytes:
        if image_content.startswith(b"\x89PNG\r\n\x1a\n"):
            image_format = "png"
        elif image_content.startswith(b"\xff\xd8"):
            image_format = "jpeg"
        else:
            image_format = "png"

        try:
            img_doc = fitz.open(stream=image_content, filetype=image_format)
            rect = img_doc[0].rect
            width, height = rect.width, rect.height
            img_doc.close()
        except Exception as exception:
            raise ValueError(
                "Invalid image file."
            ) from exception

        pdf_doc = fitz.open()
        try:
            pdf_page = pdf_doc.new_page(width=width, height=height)
            pdf_page.insert_image(pdf_page.rect, stream=image_content)

            w_doc = WatermarkService._create_watermark_pdf(text, rect)
            try:
                pdf_page.show_pdf_page(pdf_page.rect, w_doc, 0, overlay=True)
            finally:
                w_doc.close()

            pix = pdf_page.get_pixmap()
            return pix.tobytes(image_format)
        finally:
            pdf_doc.close()

    @staticmethod
    def _create_watermark_pdf(text: str, rect: fitz.Rect) -> fitz.Document:
        doc = fitz.open()
        w_page = doc.new_page(width=rect.width, height=rect.height)
        
        words = text.upper().split(" ")
        spaced_words = [" ".join(list(w)) for w in words]
        text_spaced = "   ".join(spaced_words)

        font_size = min(rect.width, rect.height) * 0.08
        font_size = max(20, min(font_size, 80))
        
        text_width = fitz.get_text_length(text_spaced, fontname="helv", fontsize=font_size)
        x = max(10, (rect.width - text_width) / 2)
        y = rect.height / 2

        center_point = fitz.Point(x + text_width / 2, y)
        matrix = fitz.Matrix(45)

        w_page.insert_text(
            (x, y),
            text_spaced,
            fontsize=font_size,
            fontname="helv",
            color=(0.6, 0.6, 0.6),
            fill_opacity=0.25,
            morph=(center_point, matrix),
            overlay=True,
        )
        
        return doc