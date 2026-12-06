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
