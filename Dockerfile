FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv
FROM anchore/syft:v1.58.0@sha256:1be4f32a53fdf0e20751603b88a26853044648089a017cc5cad7f5778a9fda03 AS syft

FROM node:26.15.1-trixie-slim@sha256:a74d637856659a6f5bb7e8e815a0c9c0be1901711ae0d0279c1e8a53e8d0c27e AS web
RUN npm install --global pnpm@12.30.1
WORKDIR /build/frontend
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm run build

FROM python:3.14.11-slim-trixie@sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0 AS app
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
LABEL org.opencontainers.image.source=https://github.com/mdelgert/personal-assistant \
      org.opencontainers.image.licenses="GPL-3.0-only AND LicenseRef-Third-Party-Notices"
COPY backend/pyproject.toml backend/uv.lock ./
# GPU=1 adds faster-whisper and NVIDIA's libraries, for the image with the tag gpu.
ARG GPU=
RUN UV_PYTHON_DOWNLOADS=never uv sync --locked --no-dev ${GPU:+--group gpu} --no-cache --compile-bytecode \
    && rm /usr/local/bin/uv \
    && useradd --uid 10001 --no-create-home app
COPY backend/src ./src
COPY --from=web /tmp/dist ./static
COPY LICENSE ./

# Lists what the finished image contains, then hands over only the two files.
FROM app AS licenses
COPY --from=syft /syft /usr/local/bin/syft
COPY scripts/licenses.py /build/scripts/
COPY LICENSE /build/
COPY licenses /build/licenses
COPY --from=web /tmp/dist/licenses.json /build/
RUN SYFT_CHECK_FOR_APP_UPDATE=false syft scan dir:/ --source-name personal-assistant \
        --exclude './proc/**' --exclude './sys/**' --exclude './build/**' --exclude './usr/local/bin/syft' \
        -q -o spdx-json=/build/sbom.spdx.json \
    && /app/.venv/bin/python /build/scripts/licenses.py sbom /build/licenses.json /build/sbom.spdx.json \
    && /app/.venv/bin/python /build/scripts/licenses.py notices /build/licenses.json /build/notices.txt

FROM app
LABEL personal-assistant.gpu=$GPU
COPY --from=licenses /build/sbom.spdx.json ./
COPY --from=licenses /build/notices.txt ./THIRD_PARTY_NOTICES.txt
COPY --from=licenses /build/notices.txt ./static/third-party-notices.txt
RUN rm static/licenses.json && install -d -o 10001 -g 10001 /data
VOLUME /data
ARG COMMIT=unknown
ARG VERSION=dev
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1 \
    PYDANTIC_AI_NO_VERSION_CHECK=1 \
    PA_STATIC_DIR=/app/static \
    UVICORN_HOST=127.0.0.1 \
    UVICORN_PORT=8710 \
    PA_DATA_DIR=/data \
    LD_LIBRARY_PATH=/app/.venv/lib/python3.14/site-packages/nvidia/cublas/lib:/app/.venv/lib/python3.14/site-packages/nvidia/cudnn/lib \
    CUDA_CACHE_PATH=/data/gpu-cache \
    PA_COMMIT=$COMMIT \
    PA_VERSION="$VERSION"
LABEL org.opencontainers.image.version="$VERSION"
USER 10001
# Run with host networking, not -p: see Networking in docs/plan.md. The app listens on
# the computer's loopback address only. Staging sets UVICORN_PORT=8711.
# Stopping cuts off open replies after 3 seconds, which leaves time to save them.
CMD ["uvicorn", "--factory", "--timeout-graceful-shutdown", "3", "personal_assistant.api:app"]
HEALTHCHECK --interval=30s --start-period=30s --start-interval=1s --timeout=5s \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"UVICORN_PORT\"]}/api/health', timeout=4)"]
