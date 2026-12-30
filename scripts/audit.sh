#!/usr/bin/env bash
# Runs inside the test container. Use `make audit`.
set -euo pipefail
cd "$(dirname "$0")/.."
(cd backend && uv export --locked --quiet --group gpu --format requirements-txt -o /tmp/requirements.txt)
pip-audit --disable-pip --require-hashes -r /tmp/requirements.txt
cd frontend && pnpm audit
