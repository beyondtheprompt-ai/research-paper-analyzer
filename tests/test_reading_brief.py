import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import fitz

import app as server
from nlp.brief import collect, build_brief, VERIFY_SYSTEM
from nlp.paper_store import PaperStore
from nlp.model_provider import ModelUnavailable, complete

AIM = "This study tests whether recalibration reduces forecast errors in a separate validation cohort."
RESULT = "The calibrated model reduced the forecast error by 18 percent relative to the uncalibrated model on the held-out dataset."
SECOND = "Among 72 participants, the intervention reduced the measured score against the standard comparator at the final visit."
LIMIT = "The results come from one dataset and do not demonstrate the same improvement in other regions."
REPEATED = "This finding increased performance in the repeated comparison without an independently verified baseline."
VISUAL = "The remaining results are shown in Figure 2, with no effect estimate reported in the text."
ABSTRACT = "We expect calibration to improve forecast performance across every region and in all future cohorts."


def source_pages():
    return [
        f"Abstract\n{ABSTRACT}\n\nIntroduction\n{AIM}",
        "Methods\nThe authors fitted the baseline on a development dataset and measured errors using an independent holdout.",
        "Results\n" + REPEATED,
        *["The experimental protocol used matching time periods with a separate validation run and recorded data distribution shifts."] * 13,
        f"Results\n{RESULT}\n{VISUAL}\n{REPEATED}\n\nLimitations\n{LIMIT}",
    ]


def provider(result=RESULT, negative=False, extra=None, fail_verify=False):
    calls = []
    def model(system, payload):
        data = json.loads(payload)
        calls.append(data)
        if "passages" in data:
            by_quote = {p["quote"]: p["id"] for p in data["passages"]}
            card = {
                "id": by_quote[RESULT],
                "finding": result,
                "why": "This gives a direct comparison with the uncalibrated model on held-out data.",
                "limit_id": by_quote[LIMIT],
                "limit": "The paper does not establish a benefit in other regions.",
            }
            return json.dumps({"question":{"id": by_quote[AIM],"text":"Does recalibration reduce forecast error in held-out data?"},
                               "findings": [card] + (extra or [])})
        if fail_verify:
            raise ModelUnavailable("not exposed")
        return json.dumps({"question":True,"cards":[{"id":c["id"],"finding":not negative,"why":True,"limit":True} for c in data["cards"]]})
    return model, calls


class BriefUnitTests(unittest.TestCase):
    def test_long_page_and_exact_quote_not_abstract_or_ambiguous_quote(self):
        pages = source_pages()
        items, meta = collect(pages)
        matching = [e for e in items if e.kind == "result"]
        self.assertEqual([e.excerpt for e in matching],[RESULT])
        self.assertEqual(matching[0].page, len(pages))
        self.assertEqual(meta["text_pages"], len(pages))
        self.assertTrue(any(v["label"] == "Figure 2" and v["page"] == len(pages) for v in meta["visual_refs"]))
        self.assertFalse(any(e.excerpt == REPEATED for e in items))
        self.assertFalse(any(e.kind == "result" and e.excerpt == ABSTRACT for e in items))
        model,calls = provider()
        brief = build_brief(pages, model=model)
        self.assertEqual(len(calls),2)
        self.assertEqual(brief["findings"][0]["source"]["page"],len(pages))
        self.assertEqual(brief["findings"][0]["source"]["excerpt"],RESULT)
        self.assertEqual(brief["findings"][0]["limit_source"]["excerpt"],LIMIT)
        self.assertEqual(brief["question"]["source"]["page"],1)
        self.assertNotIn("page", calls[0]["passages"][0])

    def test_wrong_number_and_invented_source_are_never_rendered(self):
        model,calls = provider(result=RESULT.replace("18 percent","81 percent"),extra=[
            {"id":"E999","finding":"The figure proves the intervention worked for everyone.","why":"It matters for everyone.","limit":""}
        ])
        brief = build_brief(source_pages(),model=model)
        self.assertEqual(brief["findings"],[])
        self.assertEqual(calls[-1]["cards"],[])
        self.assertIn("No finding",brief["note"])

    def test_verifier_can_reject_exact_quote_with_wrong_interpretation(self):
        model,_ = provider(result="The calibrated model failed to reduce forecast error on the held-out data.",negative=True)
        self.assertEqual(build_brief(source_pages(),model=model)["findings"],[])

    def test_verified_result_survives_rejected_interpretation(self):
        source_model, _ = provider()
        def model(system, payload):
            reply = json.loads(source_model(system, payload))
            if "cards" in reply:
                reply["cards"][0]["why"] = False
            return json.dumps(reply)
        brief = build_brief(source_pages(), model=model)
        self.assertEqual(brief["findings"][0]["finding"], RESULT)
        self.assertEqual(brief["findings"][0]["why"], "")

    def test_figure_only_text_does_not_create_a_numeric_finding(self):
        pages = ["Introduction\n" + AIM,"Results\n" + VISUAL]
        def forbidden(*_):
            self.fail("A figure-only reference must not be sent for findings")
        brief=build_brief(pages,model=forbidden)
        self.assertEqual(brief["findings"],[])
        self.assertEqual(brief["visual_refs"][0]["page"],2)

    def test_invalid_json_abstains(self):
        result=build_brief(source_pages(),model=lambda *_:"unsupported narrative response")
        self.assertEqual(result["findings"],[])
        self.assertEqual(result["question"]["kind"],"author_aim")
        self.assertEqual(result["question"]["text"],AIM)

    def test_numbered_prior_work_cannot_supply_own_findings(self):
        # Fabricated paper with a literature table and later real-data test.
        prior = "An earlier model achieved 87 percent accuracy on an interview benchmark."
        real = "The vocabulary can represent 24 percent of annotated skills and has zero coverage for 40 percent of resumes on the independent corpus."
        pages = ["1 Introduction\n" + AIM,
                 "3 Literature review\n3.4 Interview evaluation\nFindings\n" + prior,
                 "4 Methodology\nThe authors designed a separate validation run using annotated examples.",
                 "7 Results\n7.1 Synthetic evaluation\nThe model achieved 98 percent accuracy on the synthetic benchmark.",
                 "7.4.1 Validation on an independent corpus\n" + real]
        rows, _ = collect(pages)
        results = [e for e in rows if e.kind == "result"]
        self.assertFalse(any(e.page == 2 for e in results))
        self.assertEqual(results[0].page, 5)
        self.assertEqual(results[0].excerpt, real)

    def test_direct_measurement_ranks_above_privacy_screening_on_same_corpus(self):
        privacy = "We measured residual direct identifiers in 10 percent of the primary corpus after redaction."
        main = "On the primary corpus, the detector can represent 35 percent of annotated labels, with no coverage for 40 percent of reports."
        pages = ["7 Results\n7.1 Validation on an independent corpus\n" + privacy, main]
        records, _ = collect(pages)
        self.assertEqual([r.excerpt for r in records if r.kind == "result"], [main, privacy])

    def test_prior_attribution_inside_results_does_not_become_a_finding(self):
        pages = ["Results\nAn earlier study achieved impressive performance on a separate benchmark. " + RESULT]
        rows, _ = collect(pages)
        self.assertEqual([r.excerpt for r in rows if r.kind == "result"], [RESULT])

    def test_experiments_and_experimental_results_are_result_sections(self):
        comparison = "The revised network needs 8 times fewer steps than the baseline to reach 72.2% accuracy."
        confirmation = "The replicate reached 74.8% accuracy on the fixed evaluation split."
        pages = ["4. Experiments\n4.1. Image classification\n" + comparison,
                 "5 Experimental Results\n" + confirmation]
        rows, _ = collect(pages)
        results = [r for r in rows if r.kind == "result"]
        self.assertEqual({(r.page, r.excerpt) for r in results}, {(1, comparison), (2, confirmation)})

    def test_named_evaluation_keeps_prose_context_but_excludes_caption(self):
        context = "Figure 5 shows agreement with expert ratings on an independent dataset of fifty inputs."
        comparison = "The correlation coefficient of 0.91 indicates that the score tracks the expert assessments in this test."
        pages = ["4 Metric vs Expert Evaluation\n" + context + " " + comparison
                 + "\nFigure 5: Example score with 99% accuracy."]
        rows, _ = collect(pages)
        result = [r for r in rows if r.kind == "result"]
        self.assertEqual([r.excerpt for r in result], [context + " " + comparison])

    def test_results_that_point_to_unstated_conditions_are_not_candidate_findings(self):
        pages = ["Results\nThe runtime ordering reverses when the task runs on the GPU. "
                 "There, the new model is about 9% faster than the baseline. "
                 "On the CPU, the baseline is faster than the new model."]
        evidence, _ = collect(pages)
        results = [e.excerpt for e in evidence if e.kind == "result"]
        self.assertFalse(any("9%" in t for t in results))
        self.assertTrue(any(t.startswith("On the CPU") for t in results))

    def test_network_failure_must_not_pass_as_success(self):
        model,_=provider(fail_verify=True)
        with self.assertRaises(ModelUnavailable):
            build_brief(source_pages(),model=model)


class FreeProviderContractTests(unittest.TestCase):
    def test_refuses_cloudflare_without_operator_verified_free_plan(self):
        settings = {"RPA_MODEL_PROVIDER": "cloudflare", "RPA_CF_FREE_PLAN_CONFIRMED": "0",
                    "RPA_CF_ACCOUNT_ID": "1234567890abcdef1234567890abcdef", "RPA_CF_AI_TOKEN": "contract-test"}
        with patch.dict("os.environ", settings):
            with self.assertRaisesRegex(ModelUnavailable, "verified free plan"):
                complete("Return JSON", "test", opener=lambda *_: self.fail("Network use before free-plan gate"))

    def test_cloudflare_sends_excerpts_and_no_other_data_to_fixed_destination(self):
        settings = {"RPA_MODEL_PROVIDER": "cloudflare", "RPA_CF_FREE_PLAN_CONFIRMED": "1",
                    "RPA_CF_ACCOUNT_ID": "1234567890abcdef1234567890abcdef", "RPA_CF_AI_TOKEN": "contract-test"}
        def stub(req, timeout):
            self.assertEqual(timeout,20)
            self.assertEqual(req.full_url,"https://api.cloudflare.com/client/v4/accounts/1234567890abcdef1234567890abcdef/ai/v1/chat/completions")
            self.assertEqual(req.get_header("Authorization"),"Bearer contract-test")
            body=json.loads(req.data)
            self.assertEqual(set(body),{"model","messages","temperature","max_completion_tokens","chat_template_kwargs","response_format"})
            self.assertEqual(body["model"],"@cf/google/gemma-4-26b-a4b-it")
            self.assertEqual(body["response_format"],{"type":"json_object"})
            self.assertEqual(body["messages"][-1]["content"],"Selected public excerpt")
            return io.BytesIO(b'{"choices":[{"finish_reason":"stop","message":{"content":"{\\"findings\\":[]}"}}]}')
        with patch.dict("os.environ",settings):
            self.assertEqual(json.loads(complete("Return JSON","Selected public excerpt",opener=stub)),{"findings":[]})

    def test_cloudflare_verifier_has_typed_verdicts_and_rejects_truncation(self):
        settings = {"RPA_MODEL_PROVIDER":"cloudflare", "RPA_CF_FREE_PLAN_CONFIRMED":"1",
                    "RPA_CF_ACCOUNT_ID":"1234567890abcdef1234567890abcdef", "RPA_CF_AI_TOKEN":"contract-test"}
        def stub(req, timeout):
            fmt=json.loads(req.data)["response_format"]
            self.assertEqual(fmt["type"],"json_schema")
            props=fmt["json_schema"]["schema"]["properties"]
            self.assertEqual(props["cards"]["items"]["properties"]["why"],{"type":"boolean"})
            return io.BytesIO(b'{"choices":[{"finish_reason":"length","message":{"content":"{}"}}]}')
        with patch.dict("os.environ",settings), self.assertRaises(ModelUnavailable):
            complete(VERIFY_SYSTEM,"Selected public excerpt",opener=stub)


class BriefHTTPTests(unittest.TestCase):
    def test_route_owns_document_cleans_up_and_exports_anchored_evidence(self):
        def put_text(pdf,s):
            p=pdf.new_page()
            free=p.insert_textbox(fitz.Rect(44,48,550,700),s,fontsize=11)
            self.assertGreaterEqual(free,0)
        with tempfile.TemporaryDirectory() as directory, fitz.open() as pdf, patch.object(server, "papers", PaperStore(Path(directory))):
            for page in source_pages():
                put_text(pdf,page)
            a,b=server.app.test_client(),server.app.test_client()
            with patch.dict("os.environ",{"RPA_MODEL_PROVIDER":"ollama"}):
                sale=a.post("/api/upload",data={"file":(io.BytesIO(pdf.tobytes()),"late-results.pdf")})
                self.assertEqual(sale.status_code,200)
                key={"upload_id":sale.json["upload_id"]}
                self.assertEqual(b.post("/api/brief",json=key).status_code,404)
                model,_ = provider()
                with patch("nlp.brief.complete",model):
                    r=a.post("/api/brief",json=key).get_data(as_text=True)
                result=json.loads(r.strip().split("\n\n")[-1].removeprefix("data: "))["results"]
                end=len(source_pages())
                self.assertEqual(result["reading_brief"]["findings"][0]["source"]["page"],end)
                self.assertEqual(a.post(f"/api/evidence-page/{end}",json=key).mimetype,"image/png")
                self.assertEqual(b.post(f"/api/evidence-page/{end}",json=key).status_code,404)
                response=a.post("/api/export",json={**key,"sections":["summary","key_findings"]})
                self.assertEqual(response.status_code,200)
                with fitz.open(stream=response.data) as report:
                    text=" ".join(" ".join(p.get_text().split()) for p in report)
                    self.assertIn("Why it matters (interpretation)",text)
                    self.assertIn("Source: PDF page "+str(end),text)
                self.assertEqual(a.post("/api/paper/delete",json=key).status_code,204)
                self.assertEqual(a.post("/api/brief",json=key).status_code,404)

    def test_current_workbench_only_enables_ai_with_flag_and_explicit_opt_in(self):
        app = server.app.test_client()
        fixture = {"pages": source_pages(), "consent": True}
        with patch.dict("os.environ",{"RPA_MODEL_PROVIDER":"ollama","RPA_WORKBENCH_AI":"0"}):
            root=app.get("/workbench/")
            self.assertEqual(root.status_code,200)
            self.assertNotIn(b'name="fieldnotes-ai-brief"',root.data)
            self.assertEqual(app.post("/api/workbench/brief",json=fixture).status_code,404)
        with patch.dict("os.environ",{"RPA_MODEL_PROVIDER":"ollama","RPA_WORKBENCH_AI":"1"}):
            self.assertIn(b'name="fieldnotes-ai-brief" content="local Ollama"',app.get("/workbench/").data)
            self.assertEqual(app.post("/api/workbench/brief",json={**fixture,"consent":"true"}).status_code,400)
            self.assertEqual(app.post("/api/workbench/brief",json={"consent":True,"pages":[{"text":"not text"}]}).status_code,422)
            model,calls=provider()
            with patch("nlp.brief.complete",model):
                res=app.post("/api/workbench/brief",json=fixture)
            self.assertEqual(res.status_code,200)
            self.assertEqual(res.json["findings"][0]["source"]["page"],len(source_pages()))
            self.assertEqual(res.headers["Cache-Control"],"private, no-store")
            self.assertEqual(len(calls),2)
            self.assertNotIn("experimental protocol",json.dumps(calls[0]))


if __name__=="__main__":
    unittest.main()
