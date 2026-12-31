#!/usr/bin/env bash
# Use a published image with PostgreSQL from start to end: an empty database, a chat with a real model,
# restarts, a backup restored into a new PostgreSQL, and then all the browser tests.
#   scripts/test-external.sh <image> [model]
# Needs Ollama on this computer. Everything it makes is removed. It never touches staging or production.
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/postgres.sh
source scripts/postgres.sh
export IMAGE=$1 MODEL=${2:-} POSTGRES=$postgres WORK
tools=$(scripts/test-image.sh)
WORK=$(mktemp -d)
stack() { docker compose --progress quiet -f compose.external-test.yaml "$@"; }
clean() {
  stack --profile '*' down -v --timeout 5 >/dev/null 2>&1 || true
  rm -rf "$WORK"
}
trap clean EXIT
ok() { echo "ok    $*"; }
fail() {
  echo "FAIL  $*" >&2
  stack logs --tail 30 app >&2 || true
  exit 1
}
same() { [ "$2" = "$3" ] || fail "$1: expected $3, got $2"; ok "$1"; }

busy=$(ss -ltnH | awk '{print $4}' | grep -E ':(873[0-4]|874[0-2])$' || true)
[ -z "$busy" ] || { echo "Something else uses $busy" >&2; exit 1; }
hash() { docker run --rm -i --network none "$IMAGE" python -m personal_assistant.auth <<<"$1" | sed -n 's/^PA_PASSWORD_HASH=//p'; }
PASSWORD_HASH=$(hash "external test password")
BROWSER_PASSWORD_HASH=$(hash "$(sed -n 's/^export const PASSWORD = "\(.*\)";/\1/p' frontend/e2e/helpers.ts)")
export PASSWORD_HASH BROWSER_PASSWORD_HASH
mkdir "$WORK/tls" "$WORK/state"
make_certificate "$WORK/tls"

query() { stack exec -T "$1" psql -U postgres -d assistant -v ON_ERROR_STOP=1 -tAc "$2"; }
tables() { query "$1" "select string_agg(tablename, ' ' order by tablename) from pg_tables where schemaname = 'public'"; }
make_database() { # As docs/EXTERNAL_DATABASE.md says.
  stack exec -T "$1" psql -q -U postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE $2 TEMPLATE template0
    ENCODING 'UTF8' LOCALE_PROVIDER builtin BUILTIN_LOCALE 'C.UTF-8'"
}
rows() { # The number of rows in each table
  local table
  for table in $(tables "$1"); do echo "$table $(query "$1" "select count(*) from \"$table\"")"; done
}
browse() {
  docker run --rm --init --ipc=host --network host --user "$(id -u):$(id -g)" \
    -v "$PWD:/work:ro" -v "$WORK/state:/state" "$tools" node /work/scripts/external.mjs "$1" || fail "in the browser"
}

stack up -d --wait database
make_database database assistant
same "the database starts empty" "$(tables database)" ""
stack up -d --wait app || fail "the app doesn't start"
newest=$(stack exec -T app sh -c 'cd src/personal_assistant/migrations/versions && ls *.py' | sort | tail -n 1 | cut -d_ -f1)
same "Alembic made the tables, up to version $newest" "$(query database 'select version_num from alembic_version')" "$newest"
echo "      $(tables database)"
commit=$(docker image inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$IMAGE" | sed -n 's/^PA_COMMIT=//p')
same "it is the image of $commit" "$(curl -s localhost:8740/api/health | sed -n 's/.*"commit":"\([^"]*\)".*/\1/p')" "$commit"
same "the app uses encryption" \
  "$(query database "select bool_and(ssl) from pg_stat_ssl join pg_stat_activity using (pid) where application_name = 'personal-assistant'")" t
browse first
same "the rating is in the feedback table" "$(query database "select string_agg(rating, ',') from feedback")" positive
same "the question is in the approvals table" "$(query database 'select count(*) from approvals where not used')" 1
same "there is no SQLite database" "$(stack exec -T app sh -c 'ls /data/*.db 2>/dev/null | wc -l')" 0

stack restart app
stack up -d --wait app
browse restarted
same "the approval was used once" "$(query database 'select count(*) from approvals where used')" 1

# The backup, made and restored as docs/EXTERNAL_DATABASE.md says.
stack stop app
stack exec -T database pg_dump -U postgres -Fc assistant >"$WORK/assistant.dump"
before=$(rows database)
ok "pg_dump made a backup of $(stat -c %s "$WORK/assistant.dump") bytes"
stack up -d --wait restored
make_database restored assistant
stack exec -T restored pg_restore -U postgres -d assistant --exit-on-error <"$WORK/assistant.dump"
same "a new PostgreSQL has the same rows in all $(wc -l <<<"$before") tables" "$(rows restored)" "$before"
stack stop database
export APP_DATABASE="postgresql://postgres:test@localhost:8742/assistant?sslrootcert=/database/ca.crt"
stack up -d --wait --no-deps app || fail "the app doesn't start with the restored backup"
ok "the app starts with it, while the first PostgreSQL is off"
browse restored
ok "$(stack exec -T app python -m personal_assistant.chats)"

problems=$(stack logs app | grep -iE 'traceback|error|exception' || true)
same "the app's log has no errors" "$problems" ""
stack stop app

stack start database
stack up -d --wait database

# The data moves to SQLite, on to another PostgreSQL database, and back to SQLite. New chats each time.
hop() { # target address options... ; the address is empty for SQLite
  local target=$1 address=$2
  shift 2
  stack stop app
  stack run --rm --no-deps app python -m personal_assistant.move_data "$target" "$@" || fail "moving to $target"
  APP_DATABASE=$address
  stack up -d --wait --no-deps app || fail "the app doesn't start after moving to $target"
  browse moved
  ok "moved to $target: $(stack exec -T app python -m personal_assistant.chats)"
}
if stack run --rm --no-deps app python -c 'import personal_assistant.move_data' 2>/dev/null; then
  make_database database moved
  hop sqlite ""
  hop postgresql "postgresql://postgres:test@localhost:8741/moved?sslrootcert=/database/ca.crt"
  hop sqlite "" --force
  problems=$(stack logs app | grep -iE 'traceback|error|exception' || true)
  same "the app's log still has no errors" "$problems" ""
else
  echo "      This image can't move data yet, so that isn't tried"
fi
stack stop app restored

for number in 1 2 3; do make_database database browser_$number; done
stack up -d --wait browser-1 browser-2 browser-3
docker run --rm --init --ipc=host --network host --user "$(id -u):$(id -g)" -e HOME=/tmp -e PA_APPS_RUN_ELSEWHERE=1 \
  -v "$PWD:/work:ro" --tmpfs /tmp:exec,mode=1777 "$tools" bash -c 'cd frontend && playwright test' \
  || { stack logs --tail 40 browser-1 browser-2 browser-3 >&2; exit 1; }
chats=$(stack exec -T database psql -U postgres -d browser_1 -tAc 'select count(*) from sessions')
[ "$chats" -gt 0 ] || fail "the browser tests didn't use PostgreSQL"
ok "the browser tests used PostgreSQL"
