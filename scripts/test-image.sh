#!/usr/bin/env bash
# Print the test image name, making sure it exists: reuse, then pull, then build.
# The name is a hash of its inputs, so it changes only when they do.
set -euo pipefail
cd "$(dirname "$0")/.."
repo=ghcr.io/mdelgert/personal-assistant-test
hash=$(sha256sum docker/test.Dockerfile backend/pyproject.toml backend/uv.lock \
  frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml | sha256sum | cut -c1-16)
image=$repo:$hash
if ! docker image inspect "$image" >/dev/null 2>&1 && ! docker pull -q "$image" >/dev/null 2>&1; then
  echo "Building $image" >&2
  # "cache" is only a source of unchanged layers. Tests always run the hashed name.
  docker buildx build --load -f docker/test.Dockerfile -t "$image" \
    --cache-from "type=registry,ref=$repo:cache" --cache-to type=inline . >&2
fi
echo "$image"
