# The shell server of the MCP demo kit, for compose.mcp-demo.yaml. Never published, and not part of the app.
FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv

FROM debian:trixie-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979
COPY --from=uv /uv /usr/local/bin/
# Everything is chosen as of these dates, so every build gets the same: Debian's packages, and what the exact
# versions further down need in turn.
ARG DEBIAN_AS_OF=20261230T000000Z AS_OF=2026-12-30T00:00:00Z
RUN sed -i "s|http://deb.debian.org/|http://snapshot.debian.org/archive/|; s|^URIs: .*|&/$DEBIAN_AS_OF|" \
        /etc/apt/sources.list.d/debian.sources \
    && apt-get -o Acquire::Check-Valid-Until=false update \
    && apt-get install -y --no-install-recommends ca-certificates curl dnsutils iproute2 iputils-ping \
    && rm -rf /var/lib/apt/lists/*
ENV UV_PYTHON_INSTALL_DIR=/opt/python UV_TOOL_DIR=/opt/tools UV_TOOL_BIN_DIR=/usr/local/bin
RUN for tool in mcp-shell-server==1.1.15 mcp-proxy==0.15.4; do \
        uv tool install --no-cache --python 3.14.11 --exclude-newer "$AS_OF" "$tool" || exit 1; \
    done
USER 1000:1000
WORKDIR /tmp
