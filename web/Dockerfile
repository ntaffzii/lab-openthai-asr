# web: build context is ./web. Stage 1 downloads the pinned UI assets and compiles Tailwind (no Node).
FROM python:3.12.14-slim@sha256:2f17fc044b579bab302c2e8054d3a686e2cb9a83de48e70534b94cd8ebbe06a9 AS assets
WORKDIR /build
COPY assets.lock.json fetch_assets.py ./
RUN python fetch_assets.py assets.lock.json /assets
COPY templates ./templates
COPY static ./static
RUN mkdir -p vendor && cp -r /assets/basecoat vendor/basecoat \
 && /assets/tailwindcss -i static/css/input.css -o static/css/app.css --minify

FROM python:3.12.14-slim@sha256:2f17fc044b579bab302c2e8054d3a686e2cb9a83de48e70534b94cd8ebbe06a9
RUN pip install --no-cache-dir uv==0.13.16
ENV UV_HTTP_TIMEOUT=600 UV_LINK_MODE=copy
COPY requirements.lock /tmp/requirements.lock
RUN uv pip install --system --no-cache --no-deps -r /tmp/requirements.lock
WORKDIR /app
COPY *.py ./
# the one scorer (AGENTS.md hard constraint 2)
COPY --from=bench score.py ./
COPY templates ./templates
COPY static ./static
COPY --from=assets /build/static/css/app.css ./static/css/app.css
COPY --from=assets /assets/vendor ./static/vendor
ENV PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-graceful-shutdown", "3"]
