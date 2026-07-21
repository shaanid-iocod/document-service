import fitz
import os
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
from fastapi import HTTPException, status, UploadFile

fitz.TOOLS.mupdf_display_errors(False)

class WatermarkService:

    @classmethod
    async def execute(cls, pdf: UploadFile | None, file: UploadFile | None, text: str, x_api_key: str | None) -> tuple[bytes, str, str]:
        # 1. API authentication
        api_key = os.getenv("API_KEY", "")
        if x_api_key != api_key:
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
        allowed_content_types = [
            "application/pdf",
            "image/png",
            "image/jpeg",
            "image/jpg",
            "image/gif",
            "image/webp",
            "application/octet-stream",
        ]
        if uploaded_file.content_type not in allowed_content_types:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="Only PDF and Image (PNG, JPEG, GIF, WebP) files are supported.",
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

        # 7. Apply watermark
        try:
            result_bytes, out_mime_type = cls.apply(
                file_content=file_content,
                text=text,
                content_type=uploaded_file.content_type,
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
        # If output format changed (e.g. gif/webp to png), update extension in filename
        if out_mime_type != uploaded_file.content_type and filename:
            ext = out_mime_type.split("/")[-1]
            base = filename.rsplit(".", 1)[0]
            filename = f"{base}.{ext}"

        return result_bytes, out_mime_type, filename

    @staticmethod
    def apply(file_content: bytes, text: str, content_type: str) -> tuple[bytes, str]:
        if not file_content:
            raise ValueError("File content cannot be empty.")

        text = text.strip()
        if not text:
            raise ValueError("Watermark text cannot be empty.")

        # 1. Precompute spaced text once to speed up execution
        words = text.upper().split(" ")
        spaced_words = [" ".join(list(w)) for w in words]
        text_spaced = "   ".join(spaced_words)

        # 2. Determine file format directly from Content-Type
        if content_type == "application/octet-stream":
            is_pdf = file_content.startswith(b"%PDF")
            file_format = "pdf" if is_pdf else "png"
            content_type = "application/pdf" if is_pdf else "image/png"
        else:
            is_pdf = (content_type == "application/pdf")
            file_format = content_type.split("/")[-1]
            if file_format == "jpg":
                file_format = "jpeg"

        # 3. Open source file
        try:
            document = fitz.open(stream=file_content, filetype=file_format)
        except Exception as e:
            raise ValueError(f"Invalid file format: {file_format}") from e

        # 4. If not PDF, convert it to a temporary PDF
        if not is_pdf:
            try:
                try:
                    pdf_bytes = document.convert_to_pdf()
                finally:
                    document.close()  # Prevent C-level memory leaks if conversion fails
                
                document = fitz.open(stream=pdf_bytes, filetype="pdf")
            except Exception as e:
                raise ValueError("Failed to convert image to PDF.") from e

        # 5. Apply watermark (unified loop for all files)
        try:
            if document.page_count == 0:
                raise ValueError("Document contains no pages.")

            w_docs = {}
            try:
                for page in document:
                    rect = page.rect
                    size_key = (rect.width, rect.height)
                    if size_key not in w_docs:
                        w_docs[size_key] = WatermarkService._create_watermark_pdf(
                            text_spaced=text_spaced,
                            rect=rect,
                        )

                    w_doc = w_docs[size_key]
                    page.show_pdf_page(rect, w_doc, 0, overlay=True)

                if is_pdf:
                    return document.tobytes(garbage=1, deflate=True), "application/pdf"
                else:
                    pix = document[0].get_pixmap(annots=False)
                    try:
                        # Output gif/webp as png since pixmap.tobytes() only supports ('png', 'jpg', 'jpeg')
                        output_format = file_format
                        if output_format not in ["png", "jpeg", "jpg"]:
                            output_format = "png"
                        
                        mime_type = f"image/{output_format}"
                        return pix.tobytes(output_format), mime_type
                    finally:
                        pix = None  # Force garbage collection of Pixmap C-memory immediately

            finally:
                for w_doc in w_docs.values():
                    w_doc.close()
                w_docs.clear()
        finally:
            document.close()

    @staticmethod
    def _create_watermark_pdf(text_spaced: str, rect: fitz.Rect) -> fitz.Document:
        doc = fitz.open()
        w_page = doc.new_page(width=rect.width, height=rect.height)

        font_size = min(rect.width, rect.height) * 0.08
        font_size = max(20, min(font_size, 80))
        
        text_width = fitz.get_text_length(text_spaced, fontname="helv", fontsize=font_size)
        
        # Prevent overflow: scale down font size if text exceeds page width
        max_allowed_width = rect.width - 40
        while text_width > max_allowed_width and font_size > 12:
            font_size -= 2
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