# bench: dataset prep, scoring, analysis, HTTP decode client. Build context ./bench; code is bind-mounted at /app in dev.
FROM python:3.12-slim
RUN pip install --no-cache-dir uv
ENV UV_HTTP_TIMEOUT=600 UV_LINK_MODE=copy
RUN uv pip install --system --no-cache pythainlp jiwer rapidfuzz numpy httpx soundfile huggingface_hub pyarrow soxr
WORKDIR /app
COPY . /app
ENV HF_HOME=/cache PYTHONUNBUFFERED=1
