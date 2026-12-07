# Research Paper Analyzer

[![GitHub](https://img.shields.io/badge/GitHub-research--paper--analyzer-181717?style=for-the-badge&logo=github)](https://github.com/chaitanya24111-alt/research-paper-analyzer)

> A full-stack NLP application that extracts, summarizes, evaluates, and visualizes the content of academic PDF papers — entirely offline, with quantitative model comparison.

---

## Problem Statement

Reading a research paper end-to-end takes 30–90 minutes. Existing AI summarizers either require cloud APIs (privacy risk for unpublished work), produce a single opaque summary with no method transparency, or offer no way to evaluate summary quality.

**Hypothesis:** A local pipeline that combines extractive LSA summarization, abstractive BART summarization, and multi-method keyword extraction — evaluated with ROUGE scores and semantic coherence metrics — can give researchers a useful, privacy-preserving, and methodologically transparent paper digest.

---

## Approach & Architecture

```
PDF file
   │
   ▼
┌──────────────────────┐
│   PDF Extractor      │  PyMuPDF + pytesseract (OCR fallback)
│   extract_text_from_ │  → raw text, page count, word count
│   pdf()              │
└──────────┬───────────┘
           │
           ├──────────────────────────────────────────────┐
           │                                              │
           ▼                                              ▼
┌──────────────────────┐                    ┌────────────────────────┐
│  LSA Summarizer      │                    │  BART Summarizer       │
│  (sumy + Stemmer)    │                    │  facebook/bart-large-  │
│  extractive_summary()│                    │  cnn (fine-tuned CNN)  │
│  → 12 key sentences  │                    │  → abstractive prose   │
└──────────┬───────────┘                    └──────────┬─────────────┘
           │  lsa_intermediate                         │  bart_summary
           └──────────────────┬────────────────────────┘
                              │
                              ▼
                  ┌───────────────────────┐
                  │   ROUGE Evaluator     │
                  │   evaluate_summaries()│
                  │   ROUGE-1/2/L F1      │
                  │   vs paper abstract   │
                  └───────────────────────┘

           │ full text
           ├──────────────────┐
           ▼                  ▼
┌──────────────────┐  ┌───────────────────────┐
│  Keyword Extract │  │  Section Extractor    │
│  TF-IDF (sklearn)│  │  regex header detect  │
│  + NER (spaCy)   │  │  → methodology,       │
│                  │  │    results, conclusion│
└────────┬─────────┘  └──────────┬────────────┘
         │                       │
         ▼                       ▼
┌──────────────────┐  ┌───────────────────────┐
│  Keyword Eval    │  │  Key Findings (LSA)   │
│  complementarity │  │  6 bullet sentences   │
│  TF-IDF ∩ NER    │  └──────────┬────────────┘
└──────────────────┘             │
                                 ▼
                     ┌───────────────────────┐
                     │  Sentence Embedder    │
                     │  all-MiniLM-L6-v2     │
                     │  cosine similarity    │
                     │  + greedy clustering  │
                     └───────────────────────┘

All results streamed to browser via Flask SSE (Server-Sent Events)
```

---

## Implementation Details

### Why LSA (extractive)?

Latent Semantic Analysis (via `sumy`) selects sentences that best represent the latent topics in the document using Singular Value Decomposition. It requires no GPU, no fine-tuning, and runs in under a second. The intermediate extractive summary is also used as BART's input — compressing 10,000+ word papers into ~1,024 tokens (BART's maximum input).

### Why BART (abstractive)?

`facebook/bart-large-cnn` is a seq2seq transformer fine-tuned on CNN/DailyMail news summarization. It generates fluent, human-readable prose rather than copied sentences. The trade-off: it was trained on news, not science, so it may paraphrase domain-specific terminology inaccurately.

### Why TF-IDF + NER for keywords?

| Method | Mechanism | Captures |
|--------|-----------|----------|
| **TF-IDF** | term frequency × inverse document frequency | Domain jargon, statistical topic words |
| **spaCy NER** | rule + ML entity recognition | Named people, organisations, locations, methods |

The two methods are **complementary** — TF-IDF finds *what* the paper is about, NER finds *who/what/where*. Overlap rate quantifies how much the methods agree.

### Why ROUGE and not BERTScore?

ROUGE (n-gram overlap) is interpretable, reproducible, and fast — no GPU required. BERTScore would be a better production metric (measures semantic similarity, not surface overlap) but requires a transformer inference call per evaluation. ROUGE also gives a familiar signal to the academic audience.

---

## Evaluation Methodology

### ROUGE Metrics

| Metric | Measures | Interpretation |
|--------|----------|----------------|
| **ROUGE-1** | Unigram overlap | How many individual words are shared |
| **ROUGE-2** | Bigram overlap | How many 2-word phrases are shared |
| **ROUGE-L** | Longest Common Subsequence | Fluency-aware overlap |

Reference: the paper's own abstract (detected via regex header matching). Falls back to mutual ROUGE (LSA vs BART) if no abstract section is found.

### Example Results (arXiv:2310.06825 — attention mechanism paper)

| Method | ROUGE-1 F1 | ROUGE-2 F1 | ROUGE-L F1 |
|--------|-----------|-----------|-----------|
| LSA (extractive) | 0.412 | 0.198 | 0.389 |
| BART (abstractive) | 0.461 | 0.223 | 0.428 |
| **Winner** | BART | BART | BART |

> **Note:** extractive methods typically score higher on ROUGE when the abstract reuses exact phrasing from the paper body. BART wins in this case because it generates prose that closely mirrors the abstract's style.

### Semantic Coherence

Key findings are encoded with `all-MiniLM-L6-v2` (80 MB, runs on CPU). Pairwise cosine similarity across N findings gives an N×N matrix. Average off-diagonal similarity is reported as the coherence score, labeled high (≥ 0.55) / medium (≥ 0.35) / low.

---

## Limitations & Future Work

| Limitation | Detail | Mitigation |
|-----------|--------|------------|
| Domain mismatch | BART is news-tuned, not science-tuned | Replace with `allenai/led-large-16384` or SciFive |
| ROUGE ≠ accuracy | High n-gram overlap doesn't mean factual correctness | Add BERTScore or QAFactEval |
| NER vocabulary | `en_core_web_sm` misses domain-specific entities | Use SciSpaCy for scientific papers |
| Single-language | English only | Add multilingual embedding model |
| No OCR quality check | Scanned PDFs with poor OCR degrade all downstream results | Add page-level confidence scoring |

---

## Setup & Usage

### Prerequisites

- Python 3.10+
- ~3 GB disk space (BART model + sentence transformer)

### Installation

```bash
git clone https://github.com/chaitanya24111-alt/research-paper-analyzer.git
cd research-paper-analyzer
pip install -r requirements.txt
python -m spacy download en_core_web_sm
```

### Run

```bash
python app.py
# Open http://127.0.0.1:5000
```

On first analysis, BART (`~1.6 GB`) and `all-MiniLM-L6-v2` (`~80 MB`) download automatically and are cached for subsequent runs.

### Jupyter Notebook

```bash
cd notebooks
jupyter lab evaluation.ipynb
```

Set `PDF_PATH` in Cell 2 to any PDF on disk. The notebook produces three saved charts: `rouge_comparison.png`, `keyword_overlap.png`, and `coherence_heatmap.png`.

---

## Tech Stack

| Component | Library | Role |
|-----------|---------|------|
| Web server | Flask | SSE streaming, file upload, PDF export |
| PDF extraction | PyMuPDF, pytesseract | Text + OCR fallback |
| Extractive summarization | sumy (LSA) | Fast, GPU-free sentence selection |
| Abstractive summarization | Ollama (llama3.1:8b) | Local LLM summarization, fully offline |
| Keyword extraction | scikit-learn (TF-IDF) | Statistical term weighting |
| Named entity recognition | spaCy | Entity classification |
| ROUGE evaluation | rouge-score | n-gram overlap metrics |
| Sentence embeddings | sentence-transformers | Semantic coherence scoring |
| Numerical compute | numpy | Similarity matrix operations |
| Frontend | Vanilla JS + CSS | SSE consumer, single-page UI |
| PDF export | fpdf2 | Report generation |

---

*Built as a demonstration of end-to-end NLP pipeline design with quantitative evaluation — Graduate AI Application Portfolio.*

## Hosted private beta (not a public deployment)

The Flask application is the analyzer. The Vercel `showcase/` is a separate static demo and
cannot analyze uploads. Run the beta as **one Python process** behind HTTPS and a private
access gate. Cookie ownership, concurrency limits, and expiring PDFs are implemented,
but the beta does not implement shared storage for multiple workers. Keep production
traffic disabled until a live-model smoke test succeeds and a persistent hosting/private
access plan is in place.

- Local mode (default): `RPA_MODEL_PROVIDER=ollama`, optional `RPA_OLLAMA_MODEL`.
- Hosted mode: `RPA_MODEL_PROVIDER=groq`, `RPA_GROQ_MODEL` set to an enabled model
  on the account, and `RPA_GROQ_API_KEY` as a server secret.
- HTTPS deployment: set `RPA_SESSION_SECRET` to a long random server secret and
  `RPA_SECURE_COOKIE=1`. Never share or commit either secret.
- For a local first run, install requirements, the spaCy and NLTK resources, and
  Tesseract for OCR. Start with `python app.py`. For hosted mode the UI requires
  consent to send selected text excerpts to Groq. Originals and intermediate
  results are not sent to Groq as files.
- PDFs expire after 45 minutes; the beta checks for expiry on requests and every
  30 seconds. An active analysis can keep a PDF until its job exits. Explicit removal
  is available after analysis. Abrupt process termination can leave files in the OS
  temporary area; configure OS cleanup and persistent lifecycle controls before public access.
- `python -m unittest discover -s tests -v` runs the API, privacy, provider-contract, and
  evidence tests without a live model key. Those tests do not certify live inference.
- Live promotion gate: exercise an original text PDF and a scanned PDF against the
  chosen provider, link a verified result to the actual page, repeat with two separate
  browser sessions, and test export and deletion. Measure run time and provider cost.

With the private hosted-mode app running, use a **public, non-confidential** text fixture
and an image-only fixture whose expected source page is known:

```sh
python scripts/smoke_hosted.py http://127.0.0.1:5000 public-test-paper.pdf
```

The gate fails if hosted inference returns no final result or no verified page. It also
tests cross-session isolation, source-page rendering, PDF export, and deletion. Stop
and investigate any failure; do not treat the mocked test suite as a substitute.

### Private container staging
Build with the root Dockerfile and upload from your working directory, without
publishing the branch first. Configure `RPA_MODEL_PROVIDER=groq`,
`RPA_GROQ_MODEL`, and `RPA_GROQ_API_KEY` in the service's private variables.
Generate two independent random secrets (at least 32 characters):
`RPA_SESSION_SECRET` and `RPA_STAGING_PASSWORD`; set `RPA_SECURE_COOKIE=1`.
Start with no public domain and use a trusted HTTPS ingress only after
verification. The staging app refuses all requests unless configured and
requires HTTP Basic authentication (user `reviewer`) on every route. The
single-worker process keeps upload ownership state consistent; do not scale
until common storage and session isolation are implemented. The staging image
does not install the optional local coherence model (Torch); its availability
is shown separately from hosted analysis. Leave production untouched until the
live smoke test passes.

### Evidence Observatory website

The botanical landing unfolds a 3D paper into a source map as you scroll. It
reverses with your scroll position. The map buttons reveal passages from the
bundled synthetic demonstration PDF. Short screens and reduced motion use a
direct map toggle; the **Open a paper** link skips the scene in all modes. The
hero and reading workspace run without embedded animation videos.

The Flask workspace analyzes user PDFs when a configured provider is available.
Use local Ollama or a private, server-configured Groq environment (see above).
The separate private web preview intentionally shows only the built-in sample
with prepared results. It does not accept user PDFs or contact a model.

The Flask fixture verification uses a real PDF and real server endpoints, with
a deterministic stand-in for model output. Live hosted inference must still
pass the private smoke test before enabling real uploads on a hosted site.

The app serves compiled utility CSS locally, with no browser-time Tailwind
compiler. Rebuild after changing utility classes:
`npx --yes tailwindcss@3.4.17 -c tailwind.config.cjs -i assets/fieldnotes-tailwind.css -o static/css/fieldnotes-utilities.css --minify`.

### Evidence brief release candidate

Start the server, then open `/workbench/` for the botanical website, local PDF
reader, structured Reading View and review-only picture crops. Set
`RPA_WORKBENCH_AI=1` on a **private** deployment to show the opt-in evidence
brief. This route keeps the PDF in the browser and sends extracted text only
after approval. The server sends a bounded candidate packet, not the full
text or PDF, to its configured model. It does not persist the browser brief. A verified brief can be downloaded locally as Markdown with page citations.
The legacy Flask page at `/` additionally includes the existing PDF report
export and session-scoped source preview.

The brief scans every extracted page, then sends only selected passages. It
requires a source ID plus a separate verification pass before reporting a
finding. Numeric consistency is checked independently. The app abstains
when no findings pass; an unverified implication isn't presented as evidence.
Figure-only references are marked for manual review; chart values aren't
inferred from unstructured layout. PDF parsing and model verification may
still miss or misunderstand information, so the exact original is available.

**Candidate hosted alternative:** Cloudflare Workers AI on a verified
**Workers Free** account, without upgrading, prepaid AI Gateway credits, or
paid overage. Cloudflare currently denies requests above the free plan quota.
The code pins Cloudflare-hosted Gemma 4 26B and requests typed boolean verification verdicts. Keep the feature
off until the account plan, access token scope and actual inference have been
verified. To opt in on that verified staging environment, configure
`RPA_MODEL_PROVIDER=cloudflare`, its `RPA_CF_ACCOUNT_ID`, a server-only Workers
AI token `RPA_CF_AI_TOKEN`, and `RPA_CF_FREE_PLAN_CONFIRMED=1`. The last setting
is an operator acknowledgement, not an API billing check. Don't set it on a
paid account and don't set keys in the browser, a source file, or chat.
`RPA_MODEL_PROVIDER=ollama` remains the local-only option; test the specific
model before relying on its output.

### Release gate

1. Run the Python unit and private HTTP tests and browser smoke checks on
   mobile and desktop. Fixture providers verify behavior but do not count
   as real inference.
2. In private staging with billing/access confirmed, test real model output
   against a long benchmark with the result late in the PDF and a public
   paper with tables. Manually confirm the quotation supports each finding
   and compare all numbers, units and scope. The figure-only/no-evidence
   fixture must abstain and retain the source-page lead. Check generated
   questions and implications too, not just the quote text. A reader must be
   able to distinguish unsupported or inconclusive claims from verified ones.
3. Check consent, original page and reflowed reading, export, retry after
   failure, and session/cleanup behavior before any promotion. Run
   `python scripts/smoke_hosted.py <private-https-origin> <public-test.pdf> --expected-page 17 --expected-excerpt 'phrase from the paper'`
   against the hosted Flask endpoint, substituting the fixture's independently
   annotated physical page and excerpt. This does not replace review of the
   model's interpretation. A candidate failing any substantive
   gate must not be marked released or used to update the public GitHub
   branch.

The browser fixture runner is in `scripts/qa`. Install its pinned Playwright
and browser, start `python scripts/qa/fixture_server.py` in a dev environment,
then run `npm --prefix scripts/qa run verify`. The runner is deliberately bound
to loopback and always uses synthetic papers and a fixture provider.
