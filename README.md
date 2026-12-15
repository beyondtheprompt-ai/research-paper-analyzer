# Research Paper Analyzer

A Python/Flask project for reading academic PDFs: text extraction, OCR fallback for scanned pages, and summary comparison.

**[Open the implementation and full documentation](https://github.com/beyondtheprompt-ai/research-paper-analyzer/tree/master).** The code is on `master`; this page is the starting point for the repository’s default branch.

## Run locally

Install Python 3.10 or later. For scanned PDFs, install Tesseract and make it available on your path. For local LLM summarization, have Ollama running and pull `llama3.1:8b`.

```sh
git clone --branch master https://github.com/beyondtheprompt-ai/research-paper-analyzer.git
cd research-paper-analyzer
python -m pip install -r requirements.txt
python -m spacy download en_core_web_sm
python app.py
```

Open <http://127.0.0.1:5000> and try a public paper you can freely share. First-time setup can download model and language data.

## What to inspect

- [App entry point](https://github.com/beyondtheprompt-ai/research-paper-analyzer/blob/master/app.py) for the PDF upload and analysis flow.
- [Evaluation method and limitations](https://github.com/beyondtheprompt-ai/research-paper-analyzer/blob/master/README.md#evaluation-methodology). ROUGE measures text overlap, not factual accuracy.
- [Reading-workspace redesign in review](https://github.com/beyondtheprompt-ai/research-paper-analyzer/pull/1). This is an unmerged preview, separate from the runnable branch above.
