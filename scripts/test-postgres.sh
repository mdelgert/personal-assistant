#!/usr/bin/env bash
# The backend tests again, with PostgreSQL instead of SQLite. Use `make test-postgres`.
# The database is its maker's image, only pulled and never published. It has no network: the tests share
# its empty one. It holds nothing worth keeping, so it doesn't wait for the disk.
set -euo pipefail
cd "$(dirname "$0")/.."
postgres=postgres:18.7-trixie@sha256:6ffe8a1f493d046f17c6ba72238347d9b9c63bf90d1dd385ecee394942eaf8bc
tests=$(scripts/test-image.sh)
name=personal-assistant-test-postgres-$$
folder=$(mktemp -d)
clean() {
  docker rm -f -v "$name" >/dev/null 2>&1 || true
  rm -rf "$folder"
}
trap clean EXIT
in_tests() { docker run --rm --init --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$folder:/tls" "$@"; }

# A certificate for the name "localhost", from an authority that only this run knows.
in_tests --network none -w /tls "$tests" bash -ec '
  openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj "/CN=Test CA" \
    -addext "keyUsage=critical,keyCertSign,cRLSign" -keyout ca.key -out ca.crt
  openssl req -newkey rsa:2048 -nodes -subj "/CN=localhost" -keyout server.key -out server.csr
  openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 2 \
    -extfile <(echo "subjectAltName=DNS:localhost") -out server.crt' 2>"$folder/log" || { cat "$folder/log"; exit 1; }
printf "%s\n" "local all all trust" "hostssl all all all scram-sha-256" >"$folder/pg_hba.conf"
chmod 755 "$folder"
docker run -d --name "$name" --network none -v "$folder:/tls:ro" -e POSTGRES_PASSWORD=test --tmpfs /var/lib/postgresql \
  --entrypoint bash "$postgres" -ec '
    install -d -o postgres -g postgres /etc/tls
    install -o postgres -g postgres -m 600 /tls/server.crt /tls/server.key /tls/pg_hba.conf /etc/tls
    exec docker-entrypoint.sh postgres -c ssl=on -c ssl_cert_file=/etc/tls/server.crt -c ssl_key_file=/etc/tls/server.key \
      -c hba_file=/etc/tls/pg_hba.conf -c fsync=off -c full_page_writes=off -c synchronous_commit=off' >/dev/null
for _ in $(seq 120); do
  # Over the network, which the image opens only once it is really ready.
  if docker exec "$name" pg_isready -q -h localhost 2>/dev/null; then ready=1 && break; fi
  [ "$(docker inspect -f "{{.State.Running}}" "$name")" = true ] || break
  sleep 0.5
done
[ -n "${ready:-}" ] || { docker logs "$name"; exit 1; }
in_tests --network "container:$name" -v "$PWD:/work:ro" --tmpfs /tmp:exec,mode=1777 \
  -e TEST_DATABASE_URL="postgresql://postgres:test@localhost/postgres?sslrootcert=/tls/ca.crt" \
  "$tests" bash -c 'cd backend && pytest "$@"' _ "$@"
