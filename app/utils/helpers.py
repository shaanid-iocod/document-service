class FileHelper:
    
    ALLOWED_CONTENT_TYPES = [
        "application/pdf",
        "image/png",
        "image/jpeg",
        "image/jpg",
        "image/gif",
        "image/webp",
        "application/octet-stream",
    ]

    @classmethod
    def is_allowed_content_type(cls, content_type: str | None) -> bool:
        if not content_type:
            return False
        return content_type.lower() in cls.ALLOWED_CONTENT_TYPES
