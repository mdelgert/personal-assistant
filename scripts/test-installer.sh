#!/usr/bin/env bash
# Try scripts/get-docker.sh with a production image: install, update, a broken update, stop, start
# and uninstall. It uses its own container, volume and port, and no language or speech model.
set -euo pipefail
export PA_NAME=personal-assistant-installer-test PA_IMAGE=$1
here=$(dirname "$0")
trap 'docker rm -f "$PA_NAME" "$PA_NAME-before" >/dev/null 2>&1 || true
docker volume rm "$PA_NAME-data" >/dev/null 2>&1 || true' EXIT

try() { "$here/get-docker.sh" "$@" </dev/null; }
fail() { echo "FAIL: $*" >&2; exit 1; }
healthy() { curl -fs --retry 20 --retry-delay 1 --retry-all-errors -o /dev/null http://127.0.0.1:8712/api/health; }
id() { docker inspect -f '{{.Id}}' "$PA_NAME"; }

# Nothing answers at that address, so no model is offered.
said=$(try --port 8712 --ollama http://127.0.0.1:9/v1 --no-voice --no-open)
[[ $said = *"version $(docker run --rm --network none "$1" printenv PA_VERSION)"* ]] || fail "it named no version: $said"
healthy || fail "the app doesn't answer"
docker exec "$PA_NAME" sh -c 'echo kept > /data/marker'
first=$(id)

try --no-voice --no-open
healthy || fail "the update forgot the port"
[ "$(id)" != "$first" ] || fail "the update kept the old container"
[[ $(docker inspect -f '{{.Config.Env}}' "$PA_NAME") == *PA_OLLAMA_URL=http://127.0.0.1:9/v1* ]] ||
  fail "the update forgot an option"
[ "$(docker exec "$PA_NAME" cat /data/marker)" = kept ] || fail "the update lost data"

second=$(id)
# An image that isn't there can't start.
if PA_IMAGE=localhost/personal-assistant-missing:none try --no-voice --no-open; then fail "a broken update passed"; fi
[ "$(id)" = "$second" ] || fail "the version from before is gone"
healthy || fail "the version from before doesn't run"

if try --port 8712x --no-voice --no-open; then fail "a wrong port was accepted"; fi

try stop
! curl -fs -o /dev/null http://127.0.0.1:8712/api/health || fail "it didn't stop"
try start
healthy || fail "it didn't start again"

try uninstall
! docker inspect "$PA_NAME" >/dev/null 2>&1 || fail "the container is still there"
docker volume inspect "$PA_NAME-data" >/dev/null || fail "uninstalling deleted the chats without asking"
echo "ok"
