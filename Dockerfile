FROM python:3.11-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 NLTK_DATA=/opt/nltk
WORKDIR /srv/fieldnotes
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr && rm -rf /var/lib/apt/lists/*
COPY requirements.staging.txt ./
RUN pip install --no-cache-dir -r requirements.staging.txt && \
    python -m spacy download en_core_web_sm && \
    python -m nltk.downloader -d /opt/nltk punkt_tab stopwords
COPY app.py staging.py ./
COPY nlp ./nlp
COPY templates ./templates
COPY static ./static
USER 65534:65534
CMD ["sh", "-c", "exec gunicorn --workers 1 --worker-class gthread --threads 4 --timeout 180 --bind 0.0.0.0:${PORT:-8080} staging:app"]
