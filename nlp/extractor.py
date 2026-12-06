"""PDF text extraction with OCR fallback."""

import fitz  # PyMuPDF
import math

# pytesseract / PIL imported lazily so the app still starts if Tesseract is not installed.

MIN_TEXT_LENGTH = 100  # characters – below this we assume scanned PDF


def extract_text_from_pdf(pdf_path: str) -> dict:
    """Return extracted text and basic document statistics.

    Returns
    -------
    dict with keys: text, page_count, word_count, reading_time_min
    """
    with fitz.open(pdf_path) as doc:
        page_count = len(doc)
        pages_text = [page.get_text() for page in doc]
        full_text = "\n".join(pages_text).strip()
        if len(full_text) < MIN_TEXT_LENGTH:
            # Preserve one entry per PDF page; an OCR error must not shift pages.
            ocr_pages = _ocr_extract_pages(doc)
            if any(page.strip() for page in ocr_pages):
                pages_text = ocr_pages
                full_text = "\n".join(pages_text).strip()

    word_count = len(full_text.split())
    reading_time = max(1, math.ceil(word_count / 250))

    return {
        "text": full_text,
        "page_count": page_count,
        "page_text": pages_text,
        "word_count": word_count,
        "reading_time_min": reading_time,
    }


def _ocr_extract_pages(doc: fitz.Document) -> list[str]:
    """Extract text via Tesseract OCR (for scanned PDFs)."""
    try:
        import pytesseract
        from PIL import Image
        import io
    except ImportError:
        return []

    ocr_pages: list[str] = []
    for page in doc:
        # Render page to image at 300 DPI
        pix = page.get_pixmap(dpi=300)
        img = Image.open(io.BytesIO(pix.tobytes("png")))
        text = pytesseract.image_to_string(img)
        ocr_pages.append(text)

    return ocr_pages
