# Test container: every tool and locked dependency, no project code and no secrets.
# scripts/test-image.sh names it after this file and the lockfiles.
FROM ghcr.io/astral-sh/uv:0.13.17@sha256:8378047194bd6f361220fb1a9af9cebb3f348ae967f2c7d5997d47fc3dd64fe9 AS uv
FROM ghcr.io/gitleaks/gitleaks:v8.30.1@sha256:c00b6bd0aeb3071cbcb79009cb16a60dd9e0a7c60e2be9ab65d25e6bc8abbb7f AS gitleaks
FROM node:26.15.1-trixie-slim@sha256:a74d637856659a6f5bb7e8e815a0c9c0be1901711ae0d0279c1e8a53e8d0c27e AS node

FROM mcr.microsoft.com/playwright:v1.66.1-noble@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199 AS tools
COPY --from=uv /uv /usr/local/bin/uv
COPY --from=gitleaks /usr/bin/gitleaks /usr/local/bin/gitleaks
COPY --from=node /usr/local/bin/node /usr/local/bin/node
ENV UV_PYTHON_INSTALL_DIR=/opt/python \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    PATH=/opt/venv/bin:/opt/frontend/node_modules/.bin:/usr/local/bin:/usr/bin:/bin
RUN npm install --global --prefix /usr/local pnpm@12.30.1 \
    && uv python install 3.14.11
WORKDIR /work

FROM tools AS test
LABEL org.opencontainers.image.source=https://github.com/mdelgert/personal-assistant
COPY backend/pyproject.toml backend/uv.lock /opt/backend/
RUN cd /opt/backend && uv sync --locked --no-cache --python 3.14.11
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml /opt/frontend/
RUN cd /opt/frontend && pnpm install --frozen-lockfile --store-dir /tmp/pnpm-store \
    && rm -rf /tmp/pnpm-store \
    && ln -s /opt/frontend/node_modules /node_modules
# Source is mounted read-only at /work, so everything written goes to /tmp.
ENV HOME=/tmp \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/work/backend/src \
    RUFF_CACHE_DIR=/tmp/ruff \
    PYDANTIC_AI_NO_VERSION_CHECK=1 \
    PYRIGHT_PYTHON_IGNORE_WARNINGS=1 \
    CI=1
