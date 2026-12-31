#!/usr/bin/env bash
# Try scripts/deploy.sh on a throwaway environment: a good version, then broken ones.
#   scripts/test-deploy.sh personal-assistant:local
set -euo pipefail
cd "$(dirname "$0")/.."
base=$1
folder=$(mktemp -d)
export PA_CONFIG_DIR=$folder/config PA_STATE_DIR=$folder/state PA_SPEECH_DIR=$folder/speech PA_TEST_IMAGE=personal-assistant-deploy-test
# shellcheck source=scripts/environment.sh
source scripts/environment.sh test
# shellcheck source=scripts/postgres.sh
source scripts/postgres.sh
postgres_app=$project-postgres
base_project=$project # The script changes $project part-way.
clean() {
  docker rm -f -v "$postgres_app" >/dev/null 2>&1 || true
  docker rm -f "$base_project"{,-production}-app-1 >/dev/null 2>&1 || true
  docker volume rm "$base_project"{,-production}_data >/dev/null 2>&1 || true
  docker image rm -f $PA_TEST_IMAGE:{good,better,crashes,crashes-too,wrong-commit,open,exposed,exposed-too,exposed-local} >/dev/null 2>&1 || true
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
build crashes-too crashes-too "CMD exit 1"
build wrong-commit other
build open open 'CMD ["python", "-c", "import http.server as h, os\nclass A(h.BaseHTTPRequestHandler):\n  def do_GET(s): s.send_response(200); s.end_headers(); s.wfile.write(b\"{\\\"commit\\\":\\\"open\\\"}\")\nh.HTTPServer((\"127.0.0.1\", 8719), A).serve_forever()"]'
build exposed exposed 'CMD ["uvicorn", "--factory", "--host", "0.0.0.0", "personal_assistant.api:app"]'
build exposed-too exposed-too 'CMD ["uvicorn", "--factory", "--host", "0.0.0.0", "personal_assistant.api:app"]'
build exposed-local exposed-local 'CMD ["uvicorn", "--factory", "--host", "0.0.0.0", "personal_assistant.api:app"]'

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
shows() { curl -sf localhost:$port/api/health | grep -qF "\"version\":\"$1\""; }
runs() { curl -sf localhost:$port/api/health | grep -q "\"commit\":\"$1\""; }
sign_in() {
  curl -sf -o /dev/null -c "$folder/cookies" localhost:$port/api/sign-in \
    -H 'Content-Type: application/json' -d '{"password":"deploy test password"}'
}
still_signed_in() { curl -sf -o /dev/null -b "$folder/cookies" localhost:$port/api/session; }
api() { curl -sf -b "$folder/cookies" -H 'Content-Type: application/json' "localhost:$port/api/$1" "${@:2}"; }
ask_first() { # Every tool on Always ask, as its owner would set it
  local choices
  for _ in $(seq 20); do # Until the app has asked its servers for their tools.
    choices=$(api tools | python3 -c 'import json, sys
print(json.dumps([{**{k: t[k] for k in ("server", "name", "fingerprint")}, "was": t["setting"], "setting": "always_ask"}
                  for t in json.load(sys.stdin)]))')
    [ "$choices" = "[]" ] || break
    sleep 0.5
  done
  api tools -X PUT -d "$choices" && still_ask_first
}
still_ask_first() {
  local found
  for _ in $(seq 20); do
    found=$(api tools | python3 -c 'import json, sys; print(*{t["setting"] for t in json.load(sys.stdin)})')
    [ -z "$found" ] || break
    sleep 0.5
  done
  [ "$found" = always_ask ] || { echo "its tools are on: $found"; return 1; }
}

expect "the first version starts" scripts/deploy.sh test good
expect "sign-in works" sign_in
expect "its tools can be set to always ask" ask_first
expect "it shows the version in the image" shows "$(docker run --rm --network none "$base" printenv PA_VERSION)"
expect "a new version replaces it" scripts/deploy.sh test better
expect "the data is still there" still_signed_in
expect "its tools still ask" still_ask_first
expect "it stays if nothing newer is published" scripts/deploy.sh test missing
expect "it runs the same version" runs better
for bad in crashes wrong-commit open exposed; do
  expect "$bad is refused" refused "$bad"
  expect "the previous version is back" runs better
  expect "so is its data" still_signed_in
  expect "and its tools still ask" still_ask_first
done
skipped() { grep -q "isn't tried again" <<<"$(scripts/deploy.sh test "$1")"; }
expect "a failed version isn't tried again" skipped crashes
expect "the newest one that is published and didn't fail is taken" scripts/deploy.sh test missing,crashes,good,better
expect "it runs" runs good
expect "nothing older is taken instead of what runs" scripts/deploy.sh test missing,good,better
expect "it still runs" runs good
expect "the newer version is back" scripts/deploy.sh test better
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

# From other devices. A name with a proxy on this computer, then one with a proxy elsewhere.
setup() { scripts/setup-environment.sh test "$@"; }
choose() { printf '%s\n' "$1" "$2" | setup --set-password; }
address=$(ip -4 -o addr show scope global | awk '{sub("/.*", "", $4); print $4; exit}')
through_proxy() { # address password status ; as a proxy sends a browser's request
  [ "$(curl -s -o /dev/null -D "$folder/headers" -w '%{http_code}' "http://$1:$port/api/sign-in" \
    -H 'Host: pa.example' -H 'X-Forwarded-Proto: https' -H 'Origin: https://pa.example' \
    -H 'Content-Type: application/json' -d "{\"password\":\"$2\"}")" = "$3" ]
}
reachable() { curl -s -o /dev/null --max-time 2 "http://$address:$port/"; }
expect "two different passwords change nothing" eval '! choose one two && sign_in'
expect "a short password can be chosen" choose "a b1" "a b1"
expect "nothing keeps it as text" eval '! grep -rq "a b1" "$folder/config" "$folder/state"'
expect "a strange name is refused" eval '! through_proxy localhost "a b1" 204'
expect "a name can be added" setup --remote pa.example 127.0.0.1
expect "sign-in works at that name" through_proxy localhost "a b1" 204
expect "with a cookie for https only" grep -qi '^set-cookie:.*; secure' "$folder/headers"
expect "no port is open for that" eval '! reachable'
expect "turning the password off is refused then" eval '! setup --no-password && visitor_gets 401'
expect "the port can be opened for a proxy elsewhere" setup --remote pa.example 192.0.2.1
expect "it can be reached" reachable
expect "only that proxy can vouch for https" through_proxy "$address" "a b1" 403
expect "an update keeps it open" scripts/deploy.sh test good
expect "it can still be reached" reachable
expect "it can be closed again" setup --local
expect "then it can't be reached" eval '! reachable'
expect "exposed is still refused" refused exposed-local
expect "the first password can be chosen again" choose "deploy test password" "deploy test password"
expect "it works" sign_in
expect "the newer version is back" scripts/deploy.sh test better

# With the data in PostgreSQL. Its own port is open on this computer only.
mkdir "$folder/tls"
query() { docker exec "$postgres_app" psql -U postgres -tAc "$1"; }
sign_ins() { [ "$(query 'select count(*) from sessions')" = "$1" ]; }
backups() { docker exec "$project-app-1" ls /data/backups | wc -l; }
unreachable() { ! scripts/deploy.sh test restart; }
quiet() { scripts/deploy.sh test better >"$folder/said" 2>&1 && ! grep -q postgresql: "$folder/said"; }
no_production() { ! scripts/deploy.sh test-production good && ! docker inspect "$base_project-production-app-1"; }
expect "PostgreSQL starts" start_postgres "$postgres_app" "$folder/tls" host 8717
cp "$env_file" "$folder/sqlite.env"
echo "DATABASE_URL=postgresql://postgres:test@localhost:8717/postgres?sslrootcert=/database/ca.crt" >>"$env_file"
expect "without its certificate the app doesn't start" unreachable
# Docker waits longer after each crash. A start during such a wait is the hardest one.
crashing() { # six times by now, which takes most of a minute on a slow computer
  local state until=$((SECONDS + 120))
  while [ $SECONDS -lt $until ]; do
    state=$(docker inspect -f '{{.State.Status}} {{.RestartCount}}' "$project-app-1")
    [[ ! $state =~ ^restarting\ ([6-9]|[1-9][0-9])$ ]] || return 0
    sleep 0.1
  done
  echo "it is $state"
  return 1
}
expect "it keeps crashing" crashing
install -D -m 644 "$folder/tls/ca.crt" "$database/ca.crt"
expect "with it the app starts" scripts/deploy.sh test restart
expect "its database is new" sign_ins 0
expect "sign-in works" sign_in
expect "it is saved in PostgreSQL" sign_ins 1
expect "its tools can be set to always ask" ask_first
made=$(backups)
expect "an update works" scripts/deploy.sh test good
expect "the data is still there" still_signed_in
expect "its tools still ask" still_ask_first
expect "crashes is refused" refused crashes-too
expect "the previous version is back" runs good
expect "with the same data" still_signed_in
expect "an update never shows the address" quiet
expect "no backup of the unused files was made" test "$(backups)" = "$made"
cp "$env_file" "$PA_CONFIG_DIR/test-production.env"
expect "production can't use it yet" no_production
cp "$folder/sqlite.env" "$PA_CONFIG_DIR/test-production.env"
cp "$folder/sqlite.env" "$env_file"
expect "without DATABASE_URL it uses SQLite again" scripts/deploy.sh test restart
expect "the new sign-in isn't there" eval '! still_signed_in'
expect "the old tool settings are" eval 'sign_in && still_ask_first'

# Moving the data to PostgreSQL and back.
query 'create database moved' >/dev/null
moved="postgresql://postgres:test@localhost:8717/moved?sslrootcert=/database/ca.crt"
move() { scripts/deploy.sh test migrate-db --to "$@" >"$folder/said" 2>&1 || { cat "$folder/said"; return 1; }; }
not_moved() { cp "$env_file" "$folder/before.env" && ! move "$@" && cmp "$env_file" "$folder/before.env"; }
uses() { [ "$(docker exec "$project-app-1" sh -c 'echo "${DATABASE_URL:+postgresql}"')" = "$1" ]; }
silent() { ! grep -rq "postgres:test@" "$folder/said" "$folder/state"; }
expect "a database that isn't there changes nothing" not_moved "${moved/moved/missing}"
expect "the app still runs with SQLite" eval 'uses "" && still_signed_in'
expect "nothing shows the address" silent
expect "going to SQLite from SQLite is refused" not_moved sqlite
expect "the data moves to PostgreSQL" eval 'move postgresql <<<"$moved"'
expect "the app uses it" uses postgresql
expect "nothing shows the address" silent
expect "the sign-in came along" still_signed_in
expect "so did the tool settings" still_ask_first
expect "SQLite's old data isn't replaced by itself" not_moved sqlite
expect "the app still uses PostgreSQL" eval 'uses postgresql && still_signed_in'
expect "it is replaced with --force" move sqlite --force
expect "the app uses SQLite again" eval 'uses "" && still_signed_in && still_ask_first'
expect "going back to PostgreSQL only needs the setting" eval \
  'sed -i "s/^# DATABASE_URL=/DATABASE_URL=/" "$env_file" && scripts/deploy.sh test restart && uses postgresql && still_signed_in'
cp "$folder/sqlite.env" "$env_file"
expect "and so does SQLite" eval 'scripts/deploy.sh test restart && uses "" && still_signed_in'

# Production: only what passed above, and only after a rehearsal.
project=$project-production port=8718
started() { docker inspect -f '{{.State.StartedAt}}' "$project-app-1"; }
promote() { scripts/deploy.sh test-production "$1"; }
stopped_early() { ! promote crashes && [ "$(started)" = "$before" ]; }
expect "a commit that failed on staging is refused" refused_by_production crashes
expect "the first production version starts" promote good
expect "it shows its release" shows release-of-good
expect "sign-in works there too" sign_in
expect "the older version still runs beside it" curl -sf localhost:8719/api/health
expect "a version that passed on staging replaces it" promote better
expect "production's data is still there" still_signed_in
expect "it shows the new release" shows release-of-better
before=$(started)
stays() { ! scripts/deploy.sh test-production migrate-db --to "$moved" && [ "$(started)" = "$before" ]; }
expect "production's data can't be moved yet" stays
expect "a restart works" scripts/deploy.sh test-production restart
expect "it still shows its release" shows release-of-better
expect "it is the same image, not a new build" test \
  "$(cut -d' ' -f1,2 "$states/test/current")" = "$(cut -d' ' -f1,2 "$states/test-production/current")"
echo "crashes $(docker image inspect -f '{{.Id}}' $PA_TEST_IMAGE:crashes) now" >>"$states/test/passed"
before=$(started)
expect "a version that can't open the data never replaces production" stopped_early
expect "production kept its data" still_signed_in
expect "nothing is left of the rehearsal" test -z "$(docker volume ls -q -f name=rehearsal)"
