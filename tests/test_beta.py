import io
import json
import os
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import fitz

import app as server
from nlp.evidence import locate_quote
from nlp.extractor import extract_text_from_pdf
from nlp.model_provider import GROQ_CHAT_URL, ModelUnavailable, complete
from nlp.paper_store import PaperStore


QUOTE = "Careful calibration reduced the observed error rate in the validation cohort."


def pdf_bytes():
    with fitz.open() as doc:
        doc.new_page()
        page = doc.new_page()
        page.insert_text((42, 52), QUOTE, fontsize=10)
        page.insert_text((42, 85), "Measured on a separate held-out set alongside an uncalibrated comparator.", fontsize=10)
        return doc.tobytes()


def fixture_analyzer(path):
    doc = extract_text_from_pdf(path)
    result = {
        "doc_info": {k: doc[k] for k in ("page_count", "word_count", "reading_time_min")},
        "summary": "The experiment evaluated a calibrated model against a baseline.",
        "methodology": "The authors used a held-out set.",
        "results_discussion": QUOTE,
        "key_findings": ["The error rate fell after calibration."],
        "finding_evidence": [locate_quote(QUOTE, doc["page_text"])],
    }
    yield "data: " + json.dumps({"step": 12, "total": 12, "label": "Done", "results": result}) + "\n\n"


class BetaTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.clock = 0
        self.store = PaperStore(Path(self.temp.name), ttl=60, clock=lambda: self.clock)
        self.addCleanup(patch.stopall)
        patch.object(server, "papers", self.store).start()
        patch.dict(os.environ, {"RPA_MODEL_PROVIDER": "ollama"}).start()
        patch.dict("sys.modules", {"nlp.analyzer": types.SimpleNamespace(analyze_paper=fixture_analyzer)}).start()
        self.a = server.app.test_client()
        self.b = server.app.test_client()

    def upload(self, client, contents=None, consent=None):
        body = {"file": (io.BytesIO(contents if contents is not None else pdf_bytes()), "study.pdf")}
        if consent is not None:
            body["provider_consent"] = consent
        return client.post("/api/upload", data=body)

    def test_upload_analysis_source_and_export_are_private(self):
        a_id = self.upload(self.a).json["upload_id"]
        b_id = self.upload(self.b).json["upload_id"]
        self.assertNotEqual(a_id, b_id)
        self.assertEqual(self.b.post("/api/analyze", json={"upload_id": a_id}).status_code, 404)
        a_result = self.a.post("/api/analyze", json={"upload_id": a_id}).get_data(as_text=True)
        self.assertIn('"page": 2', a_result)
        self.assertEqual(self.b.post("/api/evidence-page/2", json={"upload_id": a_id}).status_code, 404)
        self.assertEqual(self.b.post("/api/paper/delete", json={"upload_id": a_id}).status_code, 404)
        self.assertEqual(self.b.post("/api/export", json={"upload_id": a_id, "sections": ["summary"]}).status_code, 404)
        page = self.a.post("/api/evidence-page/2", json={"upload_id": a_id})
        self.assertEqual((page.status_code, page.mimetype), (200, "image/png"))
        self.assertEqual(page.headers["Cache-Control"], "private, no-store")
        self.assertEqual(self.a.post("/api/evidence-page/1", json={"upload_id": a_id}).status_code, 404)
        report = self.a.post("/api/export", json={"upload_id": a_id, "sections": ["summary", "key_findings"]})
        self.assertEqual((report.status_code, report.mimetype), (200, "application/pdf"))
        self.assertTrue(report.data.startswith(b"%PDF-"))
        with fitz.open(stream=report.data) as doc:
            self.assertIn("error rate fell", "".join(p.get_text() for p in doc))
        self.assertEqual(self.a.post("/api/export", json={"upload_id": a_id, "sections": ["bogus"]}).status_code, 400)

    def test_delete_and_expiration_remove_original_files(self):
        key = self.upload(self.a).json["upload_id"]
        self.assertEqual(len(list(self.store.root.glob("*.pdf"))), 1)
        self.assertEqual(self.a.post("/api/paper/delete", json={"upload_id": key}).status_code, 204)
        self.assertEqual(len(list(self.store.root.glob("*.pdf"))), 0)
        key2 = self.upload(self.a).json["upload_id"]
        self.clock = 61
        self.assertEqual(self.a.post("/api/analyze", json={"upload_id": key2}).status_code, 404)
        self.assertEqual(len(list(self.store.root.glob("*.pdf"))), 0)

    def test_limits_and_invalid_pdf(self):
        self.assertEqual(self.upload(self.a, b"not a PDF").status_code, 415)
        self.assertEqual(self.upload(self.a, b"%PDF-broken").status_code, 422)
        for _ in range(3):
            self.assertEqual(self.upload(self.a).status_code, 200)
        self.assertEqual(self.upload(self.a).status_code, 429)
        self.assertEqual(len(list(self.store.root.glob("*.pdf"))), 3)

    def test_hosted_requires_consent_and_configuration(self):
        with patch.dict(os.environ, {"RPA_MODEL_PROVIDER": "groq", "RPA_GROQ_API_KEY": "", "RPA_GROQ_MODEL": ""}):
            self.assertEqual(self.upload(self.a, consent="1").status_code, 503)
        with patch.dict(os.environ, {"RPA_MODEL_PROVIDER": "groq", "RPA_GROQ_API_KEY": "TEST_ONLY", "RPA_GROQ_MODEL": "TEST_MODEL"}):
            self.assertEqual(self.upload(self.a).status_code, 400)
            self.assertEqual(self.upload(self.a, consent="1").status_code, 200)
        self.assertNotIn(b"TEST_ONLY", self.a.get("/").data)

    def test_cross_origin_delete_is_refused(self):
        key = self.upload(self.a).json["upload_id"]
        self.assertEqual(self.a.post("/api/paper/delete", json={"upload_id": key},
            headers={"Origin": "https://different.example"}).status_code, 403)

    def test_model_error_is_safe_and_unlocks_retry(self):
        def fail(_path):
            raise RuntimeError("private fixture error must not leak")
        key = self.upload(self.a).json["upload_id"]
        with patch.dict("sys.modules", {"nlp.analyzer": types.SimpleNamespace(analyze_paper=fail)}):
            data = self.a.post("/api/analyze", json={"upload_id": key}).get_data(as_text=True)
        self.assertNotIn("private fixture", data)
        self.assertIn("temporarily unavailable", data)
        self.assertIn('"page": 2', self.a.post("/api/analyze", json={"upload_id": key}).get_data(as_text=True))

    def test_parallel_store_leases_are_bounded_and_not_deleted_in_flight(self):
        keys = [self.store.add(str(i), self.store.root / str(i)) for i in range(3)]
        leased = self.store.begin("0", keys[0])
        self.assertIsNotNone(leased)
        self.assertIsNone(self.store.begin("0", keys[0]))
        self.assertEqual(self.store.delete("0", keys[0]), "busy")
        self.assertIsNotNone(self.store.begin("1", keys[1]))
        self.assertIsNone(self.store.begin("2", keys[2]))
        self.store.finish(leased, None)
        self.assertIsNotNone(self.store.begin("2", keys[2]))


class ProviderContractTests(unittest.TestCase):
    def test_hosted_request_sends_text_and_model_but_no_pdf(self):
        def stub(req, timeout):
            self.assertEqual((req.full_url, timeout), (GROQ_CHAT_URL, 20))
            self.assertEqual(req.get_header("Authorization"), "Bearer TEST_ONLY")
            data = json.loads(req.data)
            self.assertEqual(data["model"], "TEST_MODEL")
            self.assertEqual(data["messages"][1]["content"], "Excerpt for unit test")
            self.assertNotIn("file", data)
            return io.BytesIO(b'{"choices":[{"message":{"content":"  sample  "}}]}')
        with patch.dict(os.environ, {"RPA_MODEL_PROVIDER": "groq", "RPA_GROQ_API_KEY": "TEST_ONLY", "RPA_GROQ_MODEL": "TEST_MODEL"}):
            self.assertEqual(complete("system", "Excerpt for unit test", opener=stub), "sample")
            with self.assertRaisesRegex(ModelUnavailable, "did not respond"):
                complete("system", "excerpt", opener=lambda *a, **kw: io.BytesIO(b"{}"))


if __name__ == "__main__":
    unittest.main()
