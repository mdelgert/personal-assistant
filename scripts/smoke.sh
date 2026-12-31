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
print("ok its GPU libraries load")'
else
  # Not free software, so never in a published image. Some packages hold them behind a free license.
  docker exec "$id" python -c '
import pathlib, re
names = re.compile(r"lib(cublas|cudnn|cudart|nvrtc|mkl_|iomp5|openvino|ipp)")
marks = (b"mkl_serv_", b"oneAPI Math Kernel Library", b"__cudaRegisterFatBinary")
libraries = [f for top in ("/app", "/usr", "/opt") for f in pathlib.Path(top).rglob("*.so*") if f.is_file()]
found = [str(f) for f in libraries if names.match(f.name) or any(mark in f.read_bytes() for mark in marks)]
assert len(libraries) > 100, "the libraries were not found"
assert not found, f"libraries of NVIDIA or Intel that are not free: {found}"
print("ok no libraries of NVIDIA or Intel")'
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
assert "Silero Team" in notices, "no license for the model that hears speech"
assert "\nfastapi 0." in notices and "\nreact 19." in notices, "incomplete notices"
names = {p["name"] for p in json.load(open("/app/sbom.spdx.json"))["packages"]}
assert {"fastapi", "react", "libc6"} <= names, "incomplete SBOM"
assert os.getuid() != 0, "running as root"
print("ok", health["commit"])'
