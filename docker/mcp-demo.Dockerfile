# The servers of the MCP demo kit, for compose.mcp-demo.yaml. Never published, and not part of the app.
FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv

FROM node:26.15.1-trixie-slim@sha256:a74d637856659a6f5bb7e8e815a0c9c0be1901711ae0d0279c1e8a53e8d0c27e
COPY --from=uv /uv /usr/local/bin/
ENV UV_PYTHON_INSTALL_DIR=/opt/python UV_TOOL_DIR=/opt/tools UV_TOOL_BIN_DIR=/usr/local/bin
# Exact versions here. What they need in turn is chosen as of this date, so every build gets the same.
ARG AS_OF=2026-12-30T00:00:00Z
RUN for tool in 'duckduckgo-mcp-server[browser]==0.8.0' mcp-server-time==2026.12.25 mcp-proxy==0.15.4; do \
        uv tool install --no-cache --python 3.14.11 --exclude-newer "$AS_OF" "$tool" || exit 1; \
    done \
    && npm install --global --ignore-scripts --no-audit --no-fund --before "$AS_OF" \
        @modelcontextprotocol/server-filesystem@2.6.0 @modelcontextprotocol/server-memory@2.2.4 \
    && npm cache clean --force \
    && install -d -o node -g node /demo /memory
COPY --chown=node:node files /demo/
USER node
WORKDIR /tmp
