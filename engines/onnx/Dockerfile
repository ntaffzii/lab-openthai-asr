# engine-onnx: build context is ./engines (see compose.yaml)
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends libsndfile1 && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir uv
ENV UV_HTTP_TIMEOUT=600 UV_LINK_MODE=copy

# onnx is needed only by quantize (int8). onnxruntime version is the one smoke-tested on 2026-12-16; iApp's edge_onnx.py does not pin its dependencies.
RUN uv pip install --system --no-cache onnxruntime==1.32.0 onnx==1.23.2 sentencepiece soundfile numpy \
      fastapi "uvicorn[standard]" python-multipart huggingface_hub

WORKDIR /app
COPY common.py /app/common.py
COPY onnx/server.py /app/server.py
COPY onnx/asr.py /app/asr.py

ENV HF_HOME=/cache THREADS=8 PYTHONUNBUFFERED=1
EXPOSE 8001
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8001"]
