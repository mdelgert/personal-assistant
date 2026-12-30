#!/usr/bin/env bash
# Use the production image without internet: sign in, chat, use a tool and talk, then restart it.
#   scripts/test-offline.sh <image> [model]
# Needs Ollama and the speech models on this computer. Everything it makes is removed.
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/environment.sh
source scripts/environment.sh test
image=$1
model=${2:-}
tools=$(scripts/test-image.sh)
name=personal-assistant-offline-test
work=$(mktemp -d)
clean() {
  docker rm -f "$name-app" "$name-net" "$name-out" >/dev/null 2>&1 || true
  docker volume rm "$name" >/dev/null 2>&1 || true
  rm -rf "$work"
}
trap clean EXIT

echo "nameserver 127.0.0.1" >"$work/resolv.conf"
mkdir "$work/state" "$work/relay"
relay=(-v "$PWD/scripts:/scripts:ro" -v "$work/relay:/relay" "$tools" python /scripts/offline_relay.py)
docker run -d --init --name "$name-out" --network host --user "$(id -u):$(id -g)" \
  "${relay[@]}" outside >/dev/null
# Holds the empty network while the app restarts, and prints every name that anything looks up.
docker run -d --init --name "$name-net" --network none --user 0 "${relay[@]}" inside >/dev/null

if docker exec "$name-net" python -c '
import socket
socket.create_connection(("1.1.1.1", 443), 3)' 2>/dev/null; then
  echo "FAIL  the test can reach the internet" >&2
  exit 1
fi
echo "ok    no internet"

hash=$(docker run --rm -i --network none -v "$PWD/backend/src:/src:ro" -e PYTHONPATH=/src \
  "$tools" python -m personal_assistant.auth <<<"no internet here")
docker run -d --name "$name-app" --network "container:$name-net" --read-only --tmpfs /tmp \
  --cap-drop ALL -v "$name:/data" -v "$speech:/speech:ro" \
  -v "$work/resolv.conf:/etc/resolv.conf:ro" -e "$hash" -e PA_ENVIRONMENT=staging \
  -e PA_SPEECH_DIR=/speech -e UVICORN_PORT=8711 -e UVICORN_HOST=127.0.0.1 \
  -e "PA_MODEL=$model" "$image" >/dev/null

browse() {
  for _ in $(seq 60); do
    [ "$(docker inspect -f '{{.State.Health.Status}}' "$name-app")" = healthy ] && break
    sleep 0.5
  done
  docker run --rm --init --ipc=host --network "container:$name-net" --user "$(id -u):$(id -g)" \
    -v "$PWD:/work:ro" -v "$work/state:/state" "$tools" node /work/scripts/offline.mjs "$1" || {
    docker logs --tail 20 "$name-app" >&2
    exit 1
  }
}
browse first
docker restart "$name-app" >/dev/null
browse again

names=$(docker logs "$name-net" 2>&1)
if [ -n "$names" ]; then
  echo "FAIL  looked up: $names" >&2
  exit 1
fi
echo "ok    contacted no other address"
