# The coding agents of the MCP demo kit, for compose.mcp-demo.yaml. Never published, and not part of the app.
FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv

FROM node:26.15.1-trixie-slim@sha256:a74d637856659a6f5bb7e8e815a0c9c0be1901711ae0d0279c1e8a53e8d0c27e
COPY --from=uv /uv /usr/local/bin/
ENV UV_PYTHON_INSTALL_DIR=/opt/python PATH=/opt/agents/bin:$PATH
# Exact versions here. What they need in turn is chosen as of this date, so every build gets the same.
ARG AS_OF=2026-12-30T00:00:00Z
# OpenCode comes with a copy of itself for other kinds of processor and system. Its install step has picked one by then.
RUN uv venv --no-cache --python 3.14.11 /opt/agents \
    && uv pip install --no-cache --python /opt/agents --exclude-newer "$AS_OF" mcp==2.4.1 \
    && npm install --global --no-audit --no-fund --before "$AS_OF" \
        @opencode/cli@2.7.0 @earendil-works/pi-coding-agent@1.12.0 \
    && rm -rf /usr/local/lib/node_modules/@opencode/cli/node_modules/@opencode/cli-linux-* \
    && npm cache clean --force
COPY agents.py /opt/agents/
USER node
ENV HOME=/tmp
WORKDIR /tmp
CMD ["python", "/opt/agents/agents.py"]
