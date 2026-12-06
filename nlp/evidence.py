"""Locate quoted paper evidence without guessing attribution."""
import re
import unicodedata


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    # Preserve numbers, words, punctuation and their order.
    return re.sub(r"\s+", " ", text).strip()


def locate_quote(quote: str, pages: list[str]) -> dict:
    """Return a page only when the passage occurs on one distinct page.

    This verifies the quote's location, not whether it entails a finding.
    """
    needle = _normalize(quote)
    if not 32 <= len(needle) <= 520 or len(needle.split()) < 6:
        return {"status": "unlocated"}
    matches = []
    for i, page in enumerate(pages, 1):
        normalized = _normalize(page)
        if re.search(r"(?<!\w)" + re.escape(needle) + r"(?!\w)", normalized):
            matches.append(i)
            if len(matches) > 1:
                return {"status": "ambiguous"}
    if not matches:
        return {"status": "unlocated"}
    return {"status": "located", "page": matches[0], "excerpt": needle}


def render_evidence_page(pdf_path: str, page_number: int, max_edge: int = 1440) -> bytes:
    """Rasterize one physical PDF page; cap both pixel dimensions."""
    import fitz

    if not 1 <= max_edge <= 1600 or page_number < 1:
        raise ValueError("Invalid preview bounds")
    with fitz.open(pdf_path) as doc:
        if not doc.is_pdf or page_number > len(doc):
            raise ValueError("Physical page not found")
        page = doc[page_number - 1]
        edge = max(page.rect.width, page.rect.height)
        if edge <= 0:
            raise ValueError("Invalid page dimensions")
        scale = max_edge / edge
        return page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False, annots=False).tobytes("png")
