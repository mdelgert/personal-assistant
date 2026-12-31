# Adds what Whisper needs on an NVIDIA GPU to the published image, on your own computer:
#   docker build -t personal-assistant-gpu --build-arg APP=ghcr.io/mdelgert/personal-assistant:latest - <docker/gpu.Dockerfile
# Never publish the result. It holds NVIDIA's and Intel's libraries, which are not free software.
ARG APP
FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv
FROM $APP
USER root
# The exact versions and checksums in the image's own lockfile. The cache saves the next download.
RUN --mount=from=uv,source=/uv,target=/usr/local/bin/uv --mount=type=cache,target=/root/.cache/uv \
    UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy uv sync --locked --no-dev --group gpu --compile-bytecode
ENV LD_LIBRARY_PATH=/app/.venv/lib/python3.14/site-packages/nvidia/cublas/lib:/app/.venv/lib/python3.14/site-packages/nvidia/cudnn/lib \
    CUDA_CACHE_PATH=/data/gpu-cache
LABEL personal-assistant.gpu=1
USER 10001
