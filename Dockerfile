FROM node:24-bookworm-slim AS ui
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ .
RUN npm run build

FROM ghcr.io/astral-sh/uv:0.12.5 AS uv

FROM python:3.12-slim-bookworm
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    MACPULSE_MODE=demo \
    MACPULSE_CONTAINER=1 \
    MACPULSE_DATA_DIR=/data \
    MACPULSE_PORT=8765 \
    PYTHONPATH=/app/backend \
    PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev \
    && groupadd -g 10001 macpulse \
    && useradd -u 10001 -g macpulse -M macpulse \
    && install -d -o 10001 -g 10001 -m 700 /data
COPY backend/ backend/
COPY --from=ui /build/dist frontend/dist/
USER 10001:10001
EXPOSE 8765
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD ["/app/.venv/bin/python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8765/health', timeout=2).close()"]
ENTRYPOINT ["/app/.venv/bin/python", "-m", "macpulse"]
