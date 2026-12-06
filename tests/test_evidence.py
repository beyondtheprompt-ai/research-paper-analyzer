import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import fitz

from nlp.evidence import locate_quote
from nlp.extractor import extract_text_from_pdf


QUOTE = "Across the validation cohort, careful calibration reduced the observed error rate."


class PageEvidenceTests(unittest.TestCase):
    def test_locates_actual_page_after_blank(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "paper.pdf"
            with fitz.open() as doc:
                doc.new_page()
                p = doc.new_page()
                p.insert_text((50, 55), QUOTE)
                p.insert_text((50, 85), "This additional line ensures native text is substantial enough.")
                doc.save(path)
            data = extract_text_from_pdf(str(path))
            self.assertEqual(data["page_count"], 2)
            self.assertEqual(locate_quote(QUOTE, data["page_text"]), {
                "status": "located", "page": 2, "excerpt": QUOTE,
            })

    def test_whitespace_only_is_normalized(self):
        self.assertEqual(locate_quote(QUOTE, [QUOTE.replace(" careful", "\n   careful")])["status"], "located")

    def test_same_page_repetition_remains_one_page(self):
        self.assertEqual(locate_quote(QUOTE, [QUOTE + "\n" + QUOTE, ""])["page"], 1)

    def test_multiple_pages_are_ambiguous(self):
        self.assertEqual(locate_quote(QUOTE, [QUOTE, "", QUOTE]), {"status": "ambiguous"})

    def test_no_fabricated_or_short_match(self):
        self.assertEqual(locate_quote(QUOTE.replace("reduced", "increased"), [QUOTE]), {"status": "unlocated"})
        self.assertEqual(locate_quote("calibration", [QUOTE]), {"status": "unlocated"})

    def test_whole_token_boundary(self):
        self.assertEqual(locate_quote(QUOTE, ["Not" + QUOTE]), {"status": "unlocated"})

    def test_cross_page_match_is_not_a_citation(self):
        left, right = QUOTE.split(" calibration", 1)
        self.assertEqual(locate_quote(QUOTE, [left, "calibration" + right]), {"status": "unlocated"})

    def test_ocr_keeps_physical_page_number(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scanned.pdf"
            with fitz.open() as doc:
                doc.new_page()
                doc.new_page()
                doc.save(path)
            with patch("nlp.extractor._ocr_extract_pages", return_value=["", QUOTE]):
                data = extract_text_from_pdf(str(path))
            self.assertEqual(locate_quote(QUOTE, data["page_text"])["page"], 2)


if __name__ == "__main__":
    unittest.main()
