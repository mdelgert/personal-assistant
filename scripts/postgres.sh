# A throwaway PostgreSQL for the tests. Source this, then call start_postgres.
# It is its maker's image, only pulled and never published. It holds nothing worth keeping, so it
# doesn't wait for the disk.
# shellcheck shell=bash
postgres=postgres:18.7-trixie@sha256:6ffe8a1f493d046f17c6ba72238347d9b9c63bf90d1dd385ecee394942eaf8bc

start_postgres() { # container folder network port ; leaves ca.crt in the folder. The password is "test"
  local name=$1 folder=$2 network=$3 port=$4
  # A certificate for the name "localhost", from an authority that only this run knows.
  docker run --rm --network none --user "$(id -u):$(id -g)" -v "$folder:/tls" -w /tls --entrypoint bash "$postgres" -ec '
    openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj "/CN=Test CA" \
      -addext "keyUsage=critical,keyCertSign,cRLSign" -keyout ca.key -out ca.crt
    openssl req -newkey rsa:2048 -nodes -subj "/CN=localhost" -keyout server.key -out server.csr
    openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 2 \
      -extfile <(echo "subjectAltName=DNS:localhost") -out server.crt' >"$folder/log" 2>&1 || { cat "$folder/log"; return 1; }
  printf "%s\n" "local all all trust" "hostssl all all all scram-sha-256" >"$folder/pg_hba.conf"
  chmod 755 "$folder"
  docker run -d --name "$name" --network "$network" -v "$folder:/tls:ro" -e POSTGRES_PASSWORD=test -e PGPORT="$port" \
    --tmpfs /var/lib/postgresql --entrypoint bash "$postgres" -ec '
      install -d -o postgres -g postgres /etc/tls
      install -o postgres -g postgres -m 600 /tls/server.crt /tls/server.key /tls/pg_hba.conf /etc/tls
      exec docker-entrypoint.sh postgres -c listen_addresses=localhost -c hba_file=/etc/tls/pg_hba.conf \
        -c ssl=on -c ssl_cert_file=/etc/tls/server.crt -c ssl_key_file=/etc/tls/server.key \
        -c fsync=off -c full_page_writes=off -c synchronous_commit=off' >/dev/null
  for _ in $(seq 120); do
    # Over the network, which the image opens only once it is really ready.
    if docker exec "$name" pg_isready -q -h localhost 2>/dev/null; then return 0; fi
    [ "$(docker inspect -f "{{.State.Running}}" "$name")" = true ] || break
    sleep 0.5
  done
  docker logs "$name"
  return 1
}
