FROM ghcr.io/astral-sh/uv:0.13.17@sha256:8378047194bd6f361220fb1a9af9cebb3f348ae967f2c7d5997d47fc3dd64fe9 AS uv

FROM node:26.15.1-trixie-slim@sha256:a74d637856659a6f5bb7e8e815a0c9c0be1901711ae0d0279c1e8a53e8d0c27e AS web
RUN npm install --global pnpm@12.30.1
WORKDIR /build/frontend
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm run build

FROM python:3.14.11-slim-trixie@sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
LABEL org.opencontainers.image.source=https://github.com/mdelgert/personal-assistant
COPY backend/pyproject.toml backend/uv.lock ./
RUN UV_PYTHON_DOWNLOADS=never uv sync --locked --no-dev --no-cache --compile-bytecode \
    && rm /usr/local/bin/uv \
    && useradd --uid 10001 --no-create-home app
COPY backend/src ./src
COPY --from=web /tmp/dist ./static
ARG COMMIT=unknown
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1 \
    PYDANTIC_AI_NO_VERSION_CHECK=1 \
    PA_STATIC_DIR=/app/static \
    UVICORN_HOST=127.0.0.1 \
    UVICORN_PORT=8710 \
    PA_COMMIT=$COMMIT
USER 10001
# Run with host networking, not -p: see Networking in docs/plan.md. The app listens on
# the computer's loopback address only. Staging sets UVICORN_PORT=8711.
CMD ["uvicorn", "personal_assistant.api:app"]
HEALTHCHECK --interval=30s --start-period=30s --start-interval=1s --timeout=5s \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"UVICORN_PORT\"]}/api/health', timeout=4)"]
