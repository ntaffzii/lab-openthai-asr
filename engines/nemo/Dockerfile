# engine-nemo: build context is ./engines (see compose.yaml)
FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends git build-essential libsndfile1 \
 && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir uv
ENV UV_HTTP_TIMEOUT=600 UV_LINK_MODE=copy

# Versions follow the OpenThai2.1-ASR-Edge model card: torch 2.13.0 (CPU wheel) and NeMo at a pinned commit.
RUN uv pip install --system --no-cache torch==2.13.0 --index-url https://download.pytorch.org/whl/cpu
RUN uv pip install --system --no-cache Cython packaging
RUN uv pip install --system --no-cache \
      --extra-index-url https://download.pytorch.org/whl/cpu --index-strategy unsafe-best-match \
      "nemo-toolkit[asr] @ git+https://github.com/NVIDIA-NeMo/Speech.git@cf724ac337d1ebc7d0dda1e23fb80916f52927a5"
RUN uv pip install --system --no-cache fastapi "uvicorn[standard]" python-multipart soundfile

WORKDIR /app
COPY common.py /app/common.py
COPY nemo/server.py /app/server.py

ENV HF_HOME=/cache THREADS=8 PYTHONUNBUFFERED=1
EXPOSE 8002
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8002"]
