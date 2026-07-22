from fastapi import HTTPException, status, UploadFile
from app.core.config import settings
from app.utils.helpers import FileHelper

class WatermarkValidator:

    @classmethod
    async def validate(cls, file: UploadFile, text: str, x_api_key: str | None) -> tuple[UploadFile, str, bytes]:
        cls.validate_api_key(x_api_key)
        valid_file = cls.validate_file(file)
        valid_text = cls.validate_text(text)
        
        file_content = await valid_file.read()
        cls.validate_content(file_content)
        
        return valid_file, valid_text, file_content

    @staticmethod
    def validate_api_key(x_api_key: str | None) -> None:
        if x_api_key != settings.api_key:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid API key.")

    @staticmethod
    def validate_file(file: UploadFile) -> UploadFile:
        if not file:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "No file uploaded.")
        if not FileHelper.is_allowed_content_type(file.content_type):
            raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Unsupported file format.")
        return file

    @staticmethod
    def validate_text(text: str) -> str:
        if not text or not text.strip():
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Watermark text is required.")
        return text.strip()

    @staticmethod
    def validate_content(file_content: bytes) -> None:
        if not file_content:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Uploaded file is empty.")
