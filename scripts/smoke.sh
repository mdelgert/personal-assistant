#!/usr/bin/env bash
# Start the production image without any network and check it answers. It uses
# the staging port, which also proves the port can be changed.
set -euo pipefail
image=$1
id=$(docker run -d --network none --read-only --tmpfs /tmp --tmpfs /data:uid=10001 --cap-drop ALL \
  -e UVICORN_PORT=8711 "$image")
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
if [ "$(docker image inspect -f '{{index .Config.Labels "personal-assistant.gpu"}}' "$image")" = 1 ]; then
  docker exec "$id" python -c '
import ctypes, faster_whisper
for name in ("libcublas.so.12", "libcudnn.so.9"): ctypes.CDLL(name)
notices = open("/app/THIRD_PARTY_NOTICES.txt").read()
assert "The GPL does not cover these files" in notices and "\nnvidia-cublas-cu12 " in notices, "incomplete notices"
print("ok its GPU libraries load")'
fi
docker exec "$id" python -c '
import json, os, re, urllib.request
get = lambda path: urllib.request.urlopen("http://127.0.0.1:8711" + path, timeout=5).read().decode()
health = json.loads(get("/api/health"))
assert (health["status"], health["commit"]) == ("ok", os.environ["PA_COMMIT"]), health
assert health["version"] == os.environ["PA_VERSION"], health
assert re.fullmatch(r"v[\d.]+", health["version"]) or health["commit"][:7] in health["version"], health
assert "<div id=\"root\">" in get("/"), "the page is missing"
assert "GNU GENERAL PUBLIC LICENSE" in open("/app/LICENSE").read()
notices = get("/third-party-notices.txt")
assert "Its source: https://" in notices, "no way to the source"
assert "\nfastapi 0." in notices and "\nreact 19." in notices, "incomplete notices"
names = {p["name"] for p in json.load(open("/app/sbom.spdx.json"))["packages"]}
assert {"fastapi", "react", "libc6"} <= names, "incomplete SBOM"
assert os.getuid() != 0, "running as root"
print("ok", health["commit"])'
