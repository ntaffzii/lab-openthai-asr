# engine-whisper: build context is ./engines (see compose.yaml)
FROM python:3.12.14-slim@sha256:2f17fc044b579bab302c2e8054d3a686e2cb9a83de48e70534b94cd8ebbe06a9
RUN apt-get update && apt-get install -y --no-install-recommends libsndfile1 && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir uv==0.13.16
ENV UV_HTTP_TIMEOUT=600 UV_LINK_MODE=copy
COPY whisper/requirements.lock /tmp/requirements.lock
RUN uv pip install --system --no-cache --no-deps -r /tmp/requirements.lock
WORKDIR /app
COPY common.py /app/common.py
COPY whisper/server.py /app/server.py
ENV HF_HOME=/cache THREADS=8 PYTHONUNBUFFERED=1
EXPOSE 8003
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8003"]
