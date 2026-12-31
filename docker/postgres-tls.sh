#!/bin/bash
# Starts PostgreSQL for a test, with the certificate in /tls, and refuses anything that isn't encrypted.
# The arguments are more settings for it. scripts/postgres.sh makes the certificate.
set -e
install -d -o postgres -g postgres /etc/tls
install -o postgres -g postgres -m 600 /tls/server.crt /tls/server.key /tls/pg_hba.conf /etc/tls
exec docker-entrypoint.sh postgres -c listen_addresses=localhost -c hba_file=/etc/tls/pg_hba.conf \
  -c ssl=on -c ssl_cert_file=/etc/tls/server.crt -c ssl_key_file=/etc/tls/server.key "$@"
