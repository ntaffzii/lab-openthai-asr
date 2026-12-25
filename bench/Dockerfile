# bench: dataset prep, scoring, analysis, HTTP decode client. Build context ./bench; code is bind-mounted at /app in dev.
FROM python:3.12.14-slim@sha256:2f17fc044b579bab302c2e8054d3a686e2cb9a83de48e70534b94cd8ebbe06a9
RUN pip install --no-cache-dir uv==0.13.16
ENV UV_HTTP_TIMEOUT=600 UV_LINK_MODE=copy
COPY requirements.lock /tmp/requirements.lock
RUN uv pip install --system --no-cache --no-deps -r /tmp/requirements.lock
WORKDIR /app
COPY . /app
ENV HF_HOME=/cache PYTHONUNBUFFERED=1
