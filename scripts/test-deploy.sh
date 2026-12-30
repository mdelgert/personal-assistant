#!/usr/bin/env bash
# Try scripts/deploy.sh on a throwaway environment: a good version, then broken ones.
#   scripts/test-deploy.sh personal-assistant:local
set -euo pipefail
cd "$(dirname "$0")/.."
base=$1
folder=$(mktemp -d)
export PA_CONFIG_DIR=$folder/config PA_STATE_DIR=$folder/state PA_SPEECH_DIR=$folder/speech PA_GPU_DIR=$folder/gpu PA_TEST_IMAGE=personal-assistant-deploy-test
# shellcheck source=scripts/environment.sh
source scripts/environment.sh test
base_project=$project # The script changes $project part-way.
clean() {
  docker rm -f "$base_project"{,-production}-app-1 >/dev/null 2>&1 || true
  docker volume rm "$base_project"{,-production}_data >/dev/null 2>&1 || true
  docker image rm -f $PA_TEST_IMAGE:{good,better,crashes,wrong-commit,open,exposed,exposed-too} >/dev/null 2>&1 || true
  rm -rf "$folder"
}
trap clean EXIT
clean
mkdir -p "$PA_CONFIG_DIR"
docker run --rm --network none "$base" python -c \
  'from personal_assistant.auth import hash_password as h; print("PA_PASSWORD_HASH=" + h("deploy test password"))' \
  >"$env_file"
cp "$env_file" "$PA_CONFIG_DIR/test-production.env"

build() { printf 'FROM %s\nENV PA_COMMIT=%s\n%s\n' "$base" "$2" "${3:-}" | docker build -q -t "$PA_TEST_IMAGE:$1" - >/dev/null; }
damage="python -c \"import pathlib; pathlib.Path('/data/app.db').write_text('damaged')\""
build good good
build better better
build crashes crashes "CMD $damage; exit 1"
build wrong-commit other
build open open 'CMD ["python", "-c", "import http.server as h, os\nclass A(h.BaseHTTPRequestHandler):\n  def do_GET(s): s.send_response(200); s.end_headers(); s.wfile.write(b\"{\\\"commit\\\":\\\"open\\\"}\")\nh.HTTPServer((\"127.0.0.1\", 8719), A).serve_forever()"]'
build exposed exposed 'CMD ["uvicorn", "--factory", "--host", "0.0.0.0", "personal_assistant.api:app"]'
build exposed-too exposed-too 'CMD ["uvicorn", "--factory", "--host", "0.0.0.0", "personal_assistant.api:app"]'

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
refused_by_production() { ! scripts/deploy.sh test-production "$1"; }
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
for bad in crashes wrong-commit open exposed; do
  expect "$bad is refused" refused "$bad"
  expect "the previous version is back" runs better
  expect "so is its data" still_signed_in
done
expect "a failed version isn't tried again" grep -q "isn't tried again" <(scripts/deploy.sh test crashes)
in_app() { docker exec "$project-app-1" "$@"; }
rules() {
  in_app python -c 'from personal_assistant import permissions as p, settings as s
print(p.LockFile(s.Settings.from_env().lock_file).lock("notes", "read"))'
}
locked() { [ "$(rules)" = "$1" ]; }
cant_unlock() { ! in_app sh -c 'echo {} >/locks/tools.json' && ! in_app sh -c 'echo {} >/locks/new'; }
expect "the lock file starts empty" locked None
echo '{"tools": {"notes/*": "ask"}}' >"$locks/tools.json"
expect "an edited lock file counts at once" locked ask
expect "the app can't change the lock file" cant_unlock
rm "$locks/tools.json"
expect "without a lock file every tool is blocked" locked block
expect "it doesn't run as root" test "$(docker exec "$project-app-1" id -u)" != 0

# Without a password.
visitor_gets() { [ "$(curl -s -o /dev/null -w '%{http_code}' localhost:$port/api/chats)" = "$1" ]; }
expect "strangers are refused" visitor_gets 401
expect "the password can be turned off" scripts/setup-environment.sh test --no-password
expect "then nobody has to sign in" visitor_gets 200
expect "an update works without a password" scripts/deploy.sh test good
expect "it is still off after the update" visitor_gets 200
expect "exposed is refused then too" refused exposed-too
expect "the password can be turned on again" scripts/setup-environment.sh test --password
expect "strangers are refused again" visitor_gets 401
expect "it is the same password" sign_in
expect "going back to the newer version works" scripts/deploy.sh test better

# Production: only what passed above, and only after a rehearsal.
project=$project-production port=8718
started() { docker inspect -f '{{.State.StartedAt}}' "$project-app-1"; }
promote() { scripts/deploy.sh test-production "$1"; }
stopped_early() { ! promote crashes && [ "$(started)" = "$before" ]; }
expect "a commit that failed on staging is refused" refused_by_production crashes
expect "the first production version starts" promote good
expect "sign-in works there too" sign_in
expect "the older version still runs beside it" curl -sf localhost:8719/api/health
expect "a version that passed on staging replaces it" promote better
expect "production's data is still there" still_signed_in
expect "it is the same image, not a new build" test \
  "$(cut -d' ' -f1,2 "$states/test/current")" = "$(cut -d' ' -f1,2 "$states/test-production/current")"
echo "crashes $(docker image inspect -f '{{.Id}}' $PA_TEST_IMAGE:crashes) now" >>"$states/test/passed"
before=$(started)
expect "a version that can't open the data never replaces production" stopped_early
expect "production kept its data" still_signed_in
expect "nothing is left of the rehearsal" test -z "$(docker volume ls -q -f name=rehearsal)"
