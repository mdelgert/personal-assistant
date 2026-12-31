#!/usr/bin/env bash
# The backend tests again, with PostgreSQL instead of SQLite. Use `make test-postgres`.
# The database has no network: the tests share its empty one.
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/postgres.sh
source scripts/postgres.sh
tests=$(scripts/test-image.sh)
name=personal-assistant-test-postgres-$$
folder=$(mktemp -d)
clean() {
  docker rm -f -v "$name" >/dev/null 2>&1 || true
  rm -rf "$folder"
}
trap clean EXIT
start_postgres "$name" "$folder" none 5432
docker run --rm --init --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$folder/ca.crt:/tls/ca.crt:ro" \
  --network "container:$name" -v "$PWD:/work:ro" --tmpfs /tmp:exec,mode=1777 \
  -e TEST_DATABASE_URL="postgresql://postgres:test@localhost/postgres?sslrootcert=/tls/ca.crt" \
  "$tests" bash -c 'cd backend && pytest "$@"' _ "$@"
