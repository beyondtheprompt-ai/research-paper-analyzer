"""Flask application entry point for Research Paper Analyzer."""

import atexit
import io
import json
import secrets
import os
import uuid
import tempfile
from threading import BoundedSemaphore
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

from flask import (
    Flask,
    render_template,
    request,
    session,
    jsonify,
    Response,
    send_file,
    send_from_directory,
    stream_with_context,
)
from dotenv import load_dotenv
from nlp.model_provider import ModelUnavailable, provider_name, validate_provider
from nlp.paper_store import PaperStore

load_dotenv()

app = Flask(__name__)
app.config.update(
    MAX_CONTENT_LENGTH=25 * 1024 * 1024,
    SECRET_KEY=os.getenv("RPA_SESSION_SECRET") or secrets.token_hex(32),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("RPA_SECURE_COOKIE") == "1",
)
_storage = tempfile.TemporaryDirectory(prefix="rpa-beta-")
atexit.register(_storage.cleanup)
papers = PaperStore(Path(_storage.name))
papers.start_cleanup()


def _owner():
    if "paper_session" not in session:
        session["paper_session"] = uuid.uuid4().hex
    return session["paper_session"]


@app.before_request
def require_same_origin():
    origin = request.headers.get("Origin")
    if (request.path.startswith("/api/") and origin
            and urlsplit(origin).netloc != request.host):
        return jsonify({"error": "Please use the analyzer from this site."}), 403


@app.after_request
def private_response(response):
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.errorhandler(413)
def upload_too_large(_error):
    return jsonify({"error": "The upload exceeds the 25 MB request limit."}), 413


# ---------------------------------------------------------------------------
# Model auto-download on first run
# ---------------------------------------------------------------------------

def ensure_models():
    """Check for required NLP models and download if missing."""
    # spaCy
    try:
        import spacy
        spacy.load("en_core_web_sm")
        print("[models] spaCy en_core_web_sm: ready")
    except OSError:
        print("[models] Downloading spaCy en_core_web_sm...")
        subprocess.check_call([sys.executable, "-m", "spacy", "download", "en_core_web_sm"])
        print("[models] spaCy model downloaded.")

    # NLTK
    import nltk
    try:
        nltk.data.find("tokenizers/punkt_tab")
        print("[models] NLTK punkt_tab: ready")
    except LookupError:
        print("[models] Downloading NLTK punkt_tab...")
        nltk.download("punkt_tab", quiet=True)

    try:
        nltk.data.find("corpora/stopwords")
        print("[models] NLTK stopwords: ready")
    except LookupError:
        print("[models] Downloading NLTK stopwords...")
        nltk.download("stopwords", quiet=True)

    if provider_name() == "ollama":
        try:
            import ollama
            client = ollama.Client(timeout=5)
            client.list()
        except Exception:
            print("[models] Ollama is not running. Start it before analysis.")
    else:
        validate_provider()

    print("[models] All checks complete.\n")


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/")
def index():
    _owner()
    try:
        mode = provider_name()
    except ModelUnavailable:
        mode = "unavailable"
    return render_template("index.html", hosted_analysis=(mode != "ollama"), analysis_path="/api/brief",
                           model_provider={"groq":"Groq","cloudflare":"Cloudflare Workers AI"}.get(mode,"the configured model provider"))


def _body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


@app.post("/api/upload")
def upload():
    from fitz import open as open_pdf

    try:
        validate_provider()
    except ModelUnavailable as exc:
        return jsonify({"error": str(exc)}), 503
    if provider_name() != "ollama" and request.form.get("provider_consent") != "1":
        return jsonify({"error": "Confirm hosted text processing before uploading."}), 400
    file = request.files.get("file")
    if not file or not file.filename or not file.filename.lower().endswith(".pdf"):
        return jsonify({"error": "Choose a PDF file."}), 400
    if not file.stream.read(5).startswith(b"%PDF-"):
        return jsonify({"error": "This file is not a readable PDF."}), 415
    file.stream.seek(0)
    path = papers.root / (uuid.uuid4().hex + ".pdf")
    try:
        file.save(path)
        with open_pdf(path) as document:
            if (not document.is_pdf or document.needs_pass
                    or not 1 <= len(document) <= 80):
                path.unlink(missing_ok=True)
                return jsonify({"error": "Use an unlocked PDF with 1–80 pages."}), 422
    except (OSError, RuntimeError, ValueError):
        path.unlink(missing_ok=True)
        return jsonify({"error": "This PDF could not be read."}), 422
    key = papers.add(_owner(), path)
    if not key:
        path.unlink(missing_ok=True)
        return jsonify({"error": "The workspace is full. Delete an old paper or try again later."}), 429
    return jsonify({"filename": file.filename, "upload_id": key, "ttl_minutes": papers.ttl // 60})


@app.post("/api/analyze")
def analyze():
    data = _body()
    key = data.get("upload_id")
    owner = _owner()
    if not papers.get(owner, key):
        return jsonify({"error": "This paper is unavailable or expired. Upload it again."}), 404
    try:
        validate_provider()
    except ModelUnavailable as exc:
        return jsonify({"error": str(exc)}), 503
    item = papers.begin(owner, key)
    if not item:
        return jsonify({"error": "Analysis is busy. Try again in a moment."}), 429

    def generate():
        result = None
        try:
            from nlp.analyzer import analyze_paper
            for event in analyze_paper(str(item.path)):
                try:
                    payload = json.loads(event.removeprefix("data: ").strip())
                    if "results" in payload:
                        result = payload["results"]
                        # Publish the result before a browser requests an evidence page.
                        papers.finish(item, result)
                except (ValueError, AttributeError, TypeError):
                    pass
                yield event
        except Exception:
            yield ("data: " + json.dumps({
                "step": 12, "total": 12, "label": "Analysis could not finish",
                "data": {"error": "Analysis is temporarily unavailable. Please try again."},
            }) + "\n\n")
        finally:
            if result is None:
                papers.finish(item, None)

    return Response(stream_with_context(generate()), mimetype="text/event-stream",
                    headers={"X-Accel-Buffering": "no"})


_workbench_slots = BoundedSemaphore(1)
_WORKBENCH = Path(__file__).with_name("static") / "workbench"


@app.get("/workbench/")
def workbench_index():
    if not (_WORKBENCH / "index.html").is_file():
        return "Workbench assets unavailable.", 404
    try:
        mode = provider_name()
        validate_provider()
        enabled = os.getenv("RPA_WORKBENCH_AI") == "1"
    except ModelUnavailable:
        mode, enabled = "", False
    html = (_WORKBENCH / "index.html").read_text(encoding="utf-8")
    if enabled:
        # Only a server-owned allowlist can choose the displayed destination.
        display = {"ollama": "local Ollama", "groq": "Groq", "cloudflare": "Cloudflare Workers AI"}[mode]
        html = html.replace("</head>", f'<meta name="fieldnotes-ai-brief" content="{display}"></head>', 1)
    return Response(html, mimetype="text/html", headers={"Cache-Control":"private, no-store",
                                                         "X-Content-Type-Options":"nosniff"})


@app.get("/workbench/<path:asset>")
def workbench_asset(asset):
    return send_from_directory(_WORKBENCH, asset)


@app.post("/api/workbench/brief")
def workbench_brief():
    from nlp.brief import build_brief

    if os.getenv("RPA_WORKBENCH_AI") != "1":
        return jsonify({"error": "Live brief generation is not enabled."}), 404
    if not request.is_json or not request.content_length or request.content_length > 540_000:
        return jsonify({"error": "The extracted text is too large or unreadable."}), 413
    payload = _body()
    if payload.get("consent") is not True:
        return jsonify({"error": "Opt in before requesting model analysis."}), 400
    pages = payload.get("pages")
    if (not isinstance(pages, list) or not 1 <= len(pages) <= 100
            or any(not isinstance(page, str) for page in pages)
            or sum(map(len, pages)) > 450_000):
        return jsonify({"error": "Use 1–100 pages and up to 450,000 characters of extracted text."}), 422
    try:
        validate_provider()
    except ModelUnavailable as exc:
        return jsonify({"error": str(exc)}), 503
    if not _workbench_slots.acquire(blocking=False):
        return jsonify({"error": "A brief is being checked. Try again shortly."}), 429
    try:
        return jsonify(build_brief(pages))
    except ModelUnavailable:
        return jsonify({"error": "The model is unavailable. No AI brief was generated."}), 503
    finally:
        _workbench_slots.release()


def _brief_payload(doc_info, brief):
    findings = brief["findings"]
    ev = [{"status": "located", "page": f["source"]["page"], "excerpt": f["source"]["excerpt"]} for f in findings]
    question = brief.get("question")
    notes = []
    for f in findings:
        line = f["finding"] + " (PDF page " + str(f["source"]["page"]) + ")."
        if f.get("why"):
            line += "\nWhy it matters (interpretation): " + f["why"]
        if f.get("limit_source"):
            line += "\nWhat it does not establish: " + f["limit"] + " (PDF page " + str(f["limit_source"]["page"]) + ")."
        notes.append(line)
    summary = ("Study question: " + question["text"] + "\n\n" if question else "") + "\n\n".join(notes)
    if brief.get("note"):
        summary += "\n\n" + brief["note"]
    return {
        "reading_brief": brief,
        "doc_info": {k: doc_info[k] for k in ("page_count", "word_count", "reading_time_min")},
        "summary": summary.strip() or "No model-verified findings.",
        "key_findings": [f["finding"] for f in findings],
        "finding_evidence": ev,
    }


@app.post("/api/brief")
def reading_brief():
    from nlp.brief import build_brief
    from nlp.extractor import extract_text_from_pdf

    owner = _owner()
    key = _body().get("upload_id")
    if not papers.get(owner, key):
        return jsonify({"error": "This paper is unavailable or expired. Upload it again."}), 404
    try:
        validate_provider()
    except ModelUnavailable as exc:
        return jsonify({"error": str(exc)}), 503
    item = papers.begin(owner, key)
    if not item:
        return jsonify({"error": "Analysis is busy. Try again in a moment."}), 429

    def event(step, label, **data):
        return "data: " + json.dumps({"step": step, "total": 3, "label": label, **data}) + "\n\n"

    def generate():
        result = None
        try:
            yield event(1, "Reading the paper page by page")
            info = extract_text_from_pdf(str(item.path))
            yield event(2, "Checking candidate findings against the paper")
            brief = build_brief(info["page_text"])
            result = _brief_payload(info, brief)
            papers.finish(item, result)
            yield event(3, "Reading brief ready", results=result)
        except ModelUnavailable:
            yield event(3, "Model unavailable", data={"error": "The model could not be reached. No AI brief was generated."})
        except Exception:
            yield event(3, "Brief unavailable", data={"error": "The paper could not be processed. No AI brief was generated."})
        finally:
            if result is None:
                papers.finish(item, None)

    return Response(stream_with_context(generate()), mimetype="text/event-stream",
                    headers={"X-Accel-Buffering": "no"})


@app.post("/api/evidence-page/<int:page_number>")
def evidence_page(page_number):
    from nlp.evidence import render_evidence_page

    item = papers.get(_owner(), _body().get("upload_id"))
    if not item or not item.result:
        return jsonify({"error": "No current source preview is available."}), 404
    pages = {entry.get("page") for entry in item.result.get("finding_evidence", [])
             if entry.get("status") == "located"}
    if page_number < 1 or page_number not in pages:
        return jsonify({"error": "No verified excerpt was found for this page."}), 404
    try:
        png = render_evidence_page(str(item.path), page_number)
    except (ValueError, OSError, RuntimeError):
        return jsonify({"error": "Open the original PDF instead."}), 422
    return send_file(io.BytesIO(png), mimetype="image/png", conditional=False)


@app.post("/api/export")
def export_pdf():
    data = _body()
    item = papers.get(_owner(), data.get("upload_id"))
    if not item or not item.result:
        return jsonify({"error": "No analysis results available for this paper."}), 404
    sections = data.get("sections")
    if (not isinstance(sections, list) or not 1 <= len(sections) <= len(SECTION_TITLES)
            or any(not isinstance(section, str) or section not in SECTION_TITLES
                   for section in sections)):
        return jsonify({"error": "Select at least one valid report section."}), 400
    # No public export URL or retained export file.
    try:
        with tempfile.TemporaryDirectory(dir=papers.root) as workspace:
            export_path = Path(workspace) / "analysis.pdf"
            _build_export_pdf(item.result, list(dict.fromkeys(sections)), str(export_path))
            result = export_path.read_bytes()
    except Exception:
        return jsonify({"error": "The report could not be exported. Try again."}), 500
    return send_file(io.BytesIO(result), as_attachment=True, mimetype="application/pdf",
                     download_name="analysis-report.pdf", conditional=False)


@app.post("/api/paper/delete")
def delete_paper():
    outcome = papers.delete(_owner(), _body().get("upload_id"))
    if outcome == "busy":
        return jsonify({"error": "This paper is still being analyzed. Try again shortly."}), 409
    if outcome != "deleted":
        return jsonify({"error": "This paper is unavailable or expired."}), 404
    return "", 204


# ---------------------------------------------------------------------------
# Export PDF builder (fpdf2)
# ---------------------------------------------------------------------------

SECTION_TITLES = {
    "summary": "Summary",
    "methodology": "Methodology",
    "results_discussion": "Results & Discussion",
    "key_findings": "Key Findings",
    "evaluation": "Model Evaluation",
    "keywords": "Keywords & Entities",
    "strengths_weaknesses": "Strengths & Weaknesses",
    "future_scope": "Future Research Directions",
    "citations": "Citations / References",
}


def _clean(text: str) -> str:
    """Replace Unicode characters that Helvetica (Latin-1) cannot render."""
    if not text:
        return ""
    _map = {
        "\u2022": "-",    # bullet •
        "\u2023": "-",    # triangular bullet ‣
        "\u2013": "-",    # en dash –
        "\u2014": "--",   # em dash —
        "\u2015": "--",   # horizontal bar ―
        "\u2018": "'",    # left single quote '
        "\u2019": "'",    # right single quote '
        "\u201A": ",",    # single low-9 quotation ‚
        "\u201C": '"',    # left double quote "
        "\u201D": '"',    # right double quote "
        "\u201E": '"',    # double low-9 quotation „
        "\u2026": "...",  # ellipsis …
        "\u00B7": "-",    # middle dot ·
        "\u2212": "-",    # minus sign −
        "\u00D7": "x",    # multiplication ×
        "\u00F7": "/",    # division ÷
        "\u2264": "<=",   # ≤
        "\u2265": ">=",   # ≥
        "\u2248": "~=",   # ≈
        "\u00B1": "+/-",  # ±
        "\u00B2": "^2",   # superscript 2 ²
        "\u00B3": "^3",   # superscript 3 ³
        "\u2192": "->",   # →
        "\u2190": "<-",   # ←
        "\u2194": "<->",  # ↔
        "\u00A0": " ",    # non-breaking space
        "\u00AD": "-",    # soft hyphen ­
        "\u2032": "'",    # prime ′
        "\u2033": '"',    # double prime ″
        "\u03B1": "alpha",
        "\u03B2": "beta",
        "\u03B3": "gamma",
        "\u03B4": "delta",
        "\u03B5": "epsilon",
        "\u03BB": "lambda",
        "\u03BC": "mu",
        "\u03C3": "sigma",
        "\u03C9": "omega",
    }
    for char, replacement in _map.items():
        text = text.replace(char, replacement)
    # Catch any remaining non-Latin-1 characters with a safe fallback
    return text.encode("latin-1", errors="replace").decode("latin-1")


def _build_export_pdf(results: dict, sections: list[str], output_path: str):
    """Generate a PDF report using fpdf2."""
    from fpdf import FPDF

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.add_page()

    # Title
    pdf.set_font("Helvetica", "B", 20)
    pdf.set_text_color(124, 58, 237)
    pdf.cell(0, 14, "Research Paper Analysis Report", new_x="LMARGIN", new_y="NEXT")
    pdf.set_draw_color(124, 58, 237)
    pdf.line(10, pdf.get_y(), 200, pdf.get_y())
    pdf.ln(6)

    # Document info
    doc_info = results.get("doc_info", {})
    if doc_info:
        pdf.set_font("Helvetica", "", 10)
        pdf.set_text_color(80, 80, 80)
        info_text = (
            f"Pages: {doc_info.get('page_count', 'N/A')}  |  "
            f"Words: {doc_info.get('word_count', 'N/A')}  |  "
            f"Reading time: ~{doc_info.get('reading_time_min', 'N/A')} min"
        )
        pdf.cell(0, 8, info_text, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(4)

    for section_key in sections:
        title = SECTION_TITLES.get(section_key, section_key.replace("_", " ").title())

        # Section header
        pdf.set_font("Helvetica", "B", 14)
        pdf.set_text_color(99, 102, 241)
        pdf.ln(4)
        pdf.cell(0, 10, _clean(title), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)

        # Section body
        pdf.set_font("Helvetica", "", 10)
        pdf.set_text_color(30, 30, 30)

        if section_key == "summary":
            pdf.multi_cell(0, 6, _clean(results.get("summary", "N/A")))

        elif section_key == "methodology":
            pdf.multi_cell(0, 6, _clean(results.get("methodology", "N/A")))

        elif section_key == "results_discussion":
            pdf.multi_cell(0, 6, _clean(results.get("results_discussion", "N/A")))

        elif section_key == "key_findings":
            for i, finding in enumerate(results.get("key_findings", []), 1):
                pdf.multi_cell(0, 6, f"{i}. " + _clean(finding), new_x="LMARGIN", new_y="NEXT")
                rows = results.get("finding_evidence", [])
                if i <= len(rows) and rows[i-1].get("status") == "located":
                    src = rows[i-1]
                    pdf.multi_cell(0, 5, f"Source: PDF page {src['page']}. " + _clean(src["excerpt"]),
                                   new_x="LMARGIN", new_y="NEXT")
                pdf.ln(1)

        elif section_key == "keywords":
            kws = results.get("keywords", [])
            kw_text = ", ".join(_clean(kw["keyword"]) for kw in kws)
            pdf.multi_cell(0, 6, kw_text or "No keywords found.")

        elif section_key == "strengths_weaknesses":
            sw = results.get("strengths_weaknesses", {})
            pdf.multi_cell(0, 6, _clean(sw.get("analysis", "N/A")))
            if sw.get("disclaimer"):
                pdf.ln(3)
                pdf.set_font("Helvetica", "I", 9)
                pdf.set_text_color(120, 100, 0)
                pdf.multi_cell(0, 5, "Note: " + _clean(sw["disclaimer"]))
                pdf.set_text_color(30, 30, 30)

        elif section_key == "future_scope":
            fs = results.get("future_scope", {})
            pdf.multi_cell(0, 6, _clean(fs.get("analysis", "N/A")))
            if fs.get("disclaimer"):
                pdf.ln(3)
                pdf.set_font("Helvetica", "I", 9)
                pdf.set_text_color(120, 100, 0)
                pdf.multi_cell(0, 5, "Note: " + _clean(fs["disclaimer"]))
                pdf.set_text_color(30, 30, 30)

        elif section_key == "citations":
            cites = results.get("citations", [])
            if cites:
                pdf.set_font("Helvetica", "B", 9)
                col_w = [12, 40, 80, 20, 30]
                headers = ["#", "Author", "Title", "Year", "Style"]
                for i, h in enumerate(headers):
                    pdf.cell(col_w[i], 7, h, border=1)
                pdf.ln()
                pdf.set_font("Helvetica", "", 8)
                for idx, c in enumerate(cites, 1):
                    row = [
                        str(idx),
                        _clean((c.get("author") or "-")[:25]),
                        _clean((c.get("title") or "-")[:50]),
                        _clean(c.get("year") or "-"),
                        _clean(c.get("style") or "-"),
                    ]
                    for i, val in enumerate(row):
                        pdf.cell(col_w[i], 6, val, border=1)
                    pdf.ln()
            else:
                pdf.multi_cell(0, 6, "No citations detected.")

        pdf.ln(4)

    # Footer
    pdf.ln(10)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(150, 150, 150)
    pdf.cell(0, 6, "Generated by Research Paper Analyzer", align="C")

    pdf.output(output_path)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    ensure_models()
    print("Starting Research Paper Analyzer on http://127.0.0.1:5000\n")
    app.run(debug=False, threaded=True, port=5000)
