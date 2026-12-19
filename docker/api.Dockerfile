FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

# g++ is required by the C++ syntax checker (stage 5.2: g++ -fsyntax-only).
# git and ca-certificates are required by scripts/download_data.py (the compose index service).
RUN apt-get update \
    && apt-get install -y --no-install-recommends g++ git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .

# Copy the indexing script and committed knowledge-base manifest/problems (never data/eval/).
COPY scripts/download_data.py ./scripts/download_data.py
COPY data/sources.json ./data/sources.json
COPY data/problems ./data/problems

RUN groupadd --system --gid 10001 appuser \
    && useradd --system --uid 10001 --gid appuser --create-home appuser \
    && mkdir -p /app/data/index /app/data/checkpoints /app/data/raw /app/data/cache \
    && chown -R appuser:appuser /app/data

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).read()"

CMD ["agentic-rag-api"]
