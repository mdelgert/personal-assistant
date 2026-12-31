#!/usr/bin/env bash
# Print the test image's name, and build it if this computer doesn't have it. It is never published:
# CI keeps it in GitHub Actions' cache, see .github/actions/test-container.
# The name is a hash of its inputs, so it changes only when they do. `name` prints it without building.
set -euo pipefail
cd "$(dirname "$0")/.."
hash=$(sha256sum docker/test.Dockerfile backend/pyproject.toml backend/uv.lock \
  frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml | sha256sum | cut -c1-16)
image=personal-assistant-test:$hash
if [ "${1:-}" != name ] && ! docker image inspect "$image" >/dev/null 2>&1; then
  echo "Building $image" >&2
  docker build -f docker/test.Dockerfile -t "$image" . >&2
fi
echo "$image"
