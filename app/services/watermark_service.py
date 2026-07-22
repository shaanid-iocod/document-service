import fitz
import io
from fastapi import HTTPException, status, UploadFile
from PIL import Image, ImageDraw, ImageFont
from app.validators.watermark_validator import WatermarkValidator


class WatermarkService:

    @classmethod
    async def execute(cls, file: UploadFile, text: str, x_api_key: str | None) -> tuple[bytes, str]:
        # Validations
        uploaded_file, text, file_content = await WatermarkValidator.validate(file, text, x_api_key)

        # Apply watermark
        try:
            content, mime_type = cls.apply(file_content=file_content, text=text, content_type=uploaded_file.content_type)

        except ValueError as exception:

            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exception)) from exception
        except Exception as exception:

            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to process file.") from exception
        return content, mime_type

    @staticmethod
    def apply(file_content: bytes, text: str, content_type: str) -> tuple[bytes, str]:
        text_spaced = " ".join(text.upper())

        # Determine format from client Content-Type, falling back to magic bytes
        if content_type == "application/pdf":
            is_pdf = True
        elif content_type.startswith("image/"):
            is_pdf = False
        else:
            is_pdf = file_content.startswith(b"%PDF")

        if is_pdf:
            return WatermarkService._apply_to_pdf(file_content, text_spaced), "application/pdf"
        else:
            return WatermarkService._apply_to_image(file_content, text_spaced)

    @staticmethod
    def _apply_to_pdf(file_content: bytes, text_spaced: str) -> bytes:
        try:
            document = fitz.open(stream=file_content, filetype="pdf")
        except Exception as e:
            raise ValueError("Invalid PDF format") from e

        try:
            if document.page_count == 0:
                raise ValueError("Document contains no pages.")

            for page in document:
                page.clean_contents()
                rect = page.rect
                font_size = min(rect.width, rect.height) * 0.08
                font_size = max(20, min(font_size, 80))

                text_width = fitz.get_text_length(text_spaced, fontname="helv", fontsize=font_size)

                max_allowed_width = rect.width - 40
                while text_width > max_allowed_width and font_size > 12:
                    font_size -= 2
                    text_width = fitz.get_text_length(text_spaced, fontname="helv", fontsize=font_size)

                x = max(10, (rect.width - text_width) / 2)
                y = rect.height / 2

                center_point = fitz.Point(x + text_width / 2, y)
                matrix = fitz.Matrix(45)

                page.insert_text(
                    (x, y),
                    text_spaced,
                    fontsize=font_size,
                    fontname="helv",
                    color=(0.6, 0.6, 0.6),
                    fill_opacity=0.25,
                    morph=(center_point, matrix),
                    overlay=True,
                )

            return document.tobytes(garbage=1, deflate=True)
        finally:
            document.close()


    @staticmethod
    def _apply_to_image(file_content: bytes, text_spaced: str) -> tuple[bytes, str]:
        try:
            image = Image.open(io.BytesIO(file_content))
        except Exception as e:
            raise ValueError("Invalid image format") from e

        save_format = image.format
        mime_type = f"image/{save_format.lower()}"

        # Create overlay layer for transparent text
        watermark_layer = Image.new("RGBA", image.size, (255, 255, 255, 0))
        draw = ImageDraw.Draw(watermark_layer)

        font_size = int(min(image.size) * 0.08)
        font_size = max(20, min(font_size, 80))

        # Load font
        font = None
        for font_name in [
            "Arial.ttf",
            "Helvetica.ttf",
            "DejaVuSans.ttf",
            "LiberationSans-Regular.ttf",
        ]:
            try:
                font = ImageFont.truetype(font_name, font_size)
                break
            except IOError:
                continue
        if font is None:
            font = ImageFont.load_default()

        # Center coordinates
        text_bbox = draw.textbbox((0, 0), text_spaced, font=font)
        text_width = text_bbox[2] - text_bbox[0]
        text_height = text_bbox[3] - text_bbox[1]

        x = (image.width - text_width) // 2
        y = (image.height - text_height) // 2

        # Draw grey text with opacity (alpha = 64/255 -> ~25% opacity)
        draw.text((x, y), text_spaced, fill=(153, 153, 153, 64), font=font)

        # Rotate layer by 45 degrees
        rotated_layer = watermark_layer.rotate(
            45, resample=Image.BICUBIC, center=(image.width // 2, image.height // 2)
        )

        # Blend
        original_mode = image.mode
        if original_mode != "RGBA":
            image = image.convert("RGBA")

        combined = Image.alpha_composite(image, rotated_layer)

        # Convert back to original mode for saving
        if original_mode in ["RGB", "L", "CMYK"]:
            combined = combined.convert(original_mode)
        elif original_mode == "P":
            combined = combined.convert("P", palette=Image.ADAPTIVE)

        out = io.BytesIO()
        combined.save(out, format=save_format)
        return out.getvalue(), mime_type


