#!/usr/bin/env bash
# Start the production image without any network and check it answers.
set -euo pipefail
image=$1
id=$(docker run -d --network none --read-only --tmpfs /tmp --cap-drop ALL "$image")
trap 'docker rm -f "$id" >/dev/null' EXIT
for _ in $(seq 60); do
  state=$(docker inspect -f '{{.State.Health.Status}}' "$id")
  [ "$state" = healthy ] && break
  sleep 0.5
done
if [ "$state" != healthy ]; then
  docker logs "$id" >&2
  echo "FAIL: container is $state" >&2
  exit 1
fi
docker exec "$id" python -c '
import json, os, urllib.request
get = lambda path: urllib.request.urlopen("http://127.0.0.1:8710" + path, timeout=5).read().decode()
health = json.loads(get("/api/health"))
assert health == {"status": "ok", "commit": os.environ["PA_COMMIT"]}, health
assert "<div id=\"root\">" in get("/"), "the page is missing"
assert os.getuid() != 0, "running as root"
print("ok", health["commit"])'
