# engine-nemo: build context is ./engines (see compose.yaml)
FROM python:3.12.14-slim@sha256:2f17fc044b579bab302c2e8054d3a686e2cb9a83de48e70534b94cd8ebbe06a9

RUN apt-get update \
 && apt-get install -y --no-install-recommends git build-essential libsndfile1 \
 && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir uv==0.13.16
ENV UV_HTTP_TIMEOUT=600 UV_LINK_MODE=copy

# Versions follow the OpenThai2.1-ASR-Edge model card: torch 2.13.0 (CPU wheel) and NeMo at a pinned commit.
COPY nemo/requirements.lock /tmp/requirements.lock
RUN uv pip install --system --no-cache --no-deps --extra-index-url https://download.pytorch.org/whl/cpu --index-strategy unsafe-best-match -r /tmp/requirements.lock

WORKDIR /app
COPY common.py /app/common.py
COPY nemo/server.py /app/server.py

ENV HF_HOME=/cache THREADS=8 PYTHONUNBUFFERED=1
EXPOSE 8002
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8002"]
