#!/usr/bin/env bash
# One spoken conversation with the real speech models and Ollama, from recordings.
#   scripts/try-voice.sh [model]
# Needs scripts/get-speech-models.sh once. Nothing is saved.
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/environment.sh
source scripts/environment.sh staging
docker run --rm --init --network host --user "$(id -u):$(id -g)" -e HOME=/tmp -e PA_MODEL="${1:-}" -e PA_LISTENER \
  -v "$PWD:/work:ro" -v "$speech:/speech:ro" --tmpfs /tmp:exec,mode=1777 "$(scripts/test-image.sh)" \
  bash -c 'cd backend && PYTHONPATH=src python -m tests.try_voice'
