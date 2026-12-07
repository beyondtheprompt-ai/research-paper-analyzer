"""PDF text extraction with OCR fallback."""

import fitz  # PyMuPDF
import math
import time

# pytesseract / PIL imported lazily so the app still starts if Tesseract is not installed.

MIN_TEXT_LENGTH = 100  # characters – below this we assume scanned PDF
OCR_MAX_PAGES = 8
OCR_MAX_EDGE = 2100
OCR_MAX_TOTAL_SECONDS = 25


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

    ocr_pages = [""] * len(doc)
    deadline = time.monotonic() + OCR_MAX_TOTAL_SECONDS
    for i, page in enumerate(doc):
        remain = deadline - time.monotonic()
        if i >= OCR_MAX_PAGES or remain <= 0.5:
            break
        try:
            edge = max(page.rect.width, page.rect.height)
            if edge <= 0:
                continue
            scale = min(3.0, OCR_MAX_EDGE / edge)
            pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False, annots=False)
            with Image.open(io.BytesIO(pix.tobytes("png"))) as img:
                remain = deadline - time.monotonic()
                if remain > 0.25:
                    ocr_pages[i] = pytesseract.image_to_string(img, timeout=min(5, remain))
        except (OSError, ValueError, RuntimeError):
            # Keep failed/unread pages in their original position.
            continue
    return ocr_pages
