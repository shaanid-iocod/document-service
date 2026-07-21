import fitz

# Suppress harmless MuPDF syntax and parser warnings (e.g. from DomPDF outputs) in logs
fitz.TOOLS.mupdf_display_errors(False)

class WatermarkService:

    @staticmethod
    def apply(pdf_content: bytes, text: str) -> bytes:

        if not pdf_content:
            raise ValueError("PDF content cannot be empty.")

        text = text.strip()

        if not text:
            raise ValueError("Watermark text cannot be empty.")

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