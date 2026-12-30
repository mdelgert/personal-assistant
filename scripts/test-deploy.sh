#!/usr/bin/env bash
# Try scripts/deploy.sh on a throwaway environment: a good version, then broken ones.
#   scripts/test-deploy.sh personal-assistant:local
set -euo pipefail
cd "$(dirname "$0")/.."
base=$1
folder=$(mktemp -d)
export PA_CONFIG_DIR=$folder/config PA_STATE_DIR=$folder/state PA_TEST_IMAGE=personal-assistant-deploy-test
# shellcheck source=scripts/environment.sh
source scripts/environment.sh test
clean() {
  docker rm -f "$project-app-1" >/dev/null 2>&1 || true
  docker volume rm "$volume" >/dev/null 2>&1 || true
  docker image rm -f $PA_TEST_IMAGE:{good,better,crashes,wrong-commit,open} >/dev/null 2>&1 || true
  rm -rf "$folder"
}
trap clean EXIT
clean
mkdir -p "$PA_CONFIG_DIR"
docker run --rm --network none "$base" python -c \
  'from personal_assistant.auth import hash_password as h; print("PA_PASSWORD_HASH=" + h("deploy test password"))' \
  >"$env_file"

build() { printf 'FROM %s\nENV PA_COMMIT=%s\n%s\n' "$base" "$2" "${3:-}" | docker build -q -t "$PA_TEST_IMAGE:$1" - >/dev/null; }
damage="python -c \"import pathlib; pathlib.Path('/data/app.db').write_text('damaged')\""
build good good
build better better
build crashes crashes "CMD $damage; exit 1"
build wrong-commit other
build open open 'CMD ["python", "-c", "import http.server as h, os\nclass A(h.BaseHTTPRequestHandler):\n  def do_GET(s): s.send_response(200); s.end_headers(); s.wfile.write(b\"{\\\"commit\\\":\\\"open\\\"}\")\nh.HTTPServer((\"127.0.0.1\", 8719), A).serve_forever()"]'

expect() { # description, command...
  local what=$1
  shift
  if "$@" >"$folder/out" 2>&1; then echo "ok    $what"; else
    echo "FAIL  $what"
    cat "$folder/out"
    exit 1
  fi
}
refused() { ! scripts/deploy.sh test "$1"; }
runs() { curl -sf localhost:$port/api/health | grep -q "\"commit\":\"$1\""; }
sign_in() {
  curl -sf -o /dev/null -c "$folder/cookies" localhost:$port/api/sign-in \
    -H 'Content-Type: application/json' -d '{"password":"deploy test password"}'
}
still_signed_in() { curl -sf -o /dev/null -b "$folder/cookies" localhost:$port/api/session; }

expect "the first version starts" scripts/deploy.sh test good
expect "sign-in works" sign_in
expect "a new version replaces it" scripts/deploy.sh test better
expect "the data is still there" still_signed_in
for bad in crashes wrong-commit open; do
  expect "$bad is refused" refused "$bad"
  expect "the previous version is back" runs better
  expect "so is its data" still_signed_in
done
expect "a failed version isn't tried again" grep -q "isn't tried again" <(scripts/deploy.sh test crashes)
expect "it doesn't run as root" test "$(docker exec "$project-app-1" id -u)" != 0
