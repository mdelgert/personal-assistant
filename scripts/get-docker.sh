#!/usr/bin/env bash
# Install, update, stop, start or uninstall the app on this computer.
#   bash -c "$(curl -fsSL https://raw.githubusercontent.com/mdelgert/personal-assistant/main/scripts/get-docker.sh)"
# It offers to install what is missing, and asks before it uses sudo. Running it again updates the
# app and keeps the chats and options. See docs/DOCKER.md.
set -euo pipefail

name=${PA_NAME:-personal-assistant}
image=${PA_IMAGE:-ghcr.io/mdelgert/personal-assistant:latest}
scripts=https://raw.githubusercontent.com/mdelgert/personal-assistant/main/scripts
# What a new container takes over from the one it replaces.
options=(UVICORN_PORT PA_MODEL PA_OLLAMA_URL PA_LISTENER PA_PASSWORD_HASH)
yes=0 open=1 voice=1 gpu= old_gpu_image=

usage() {
  cat <<'USAGE'
get-docker.sh [install|stop|start|uninstall] [options]
  --port N        the port, 8710 at first
  --model NAME    a model in Ollama, qwen3.5:4b at first
  --ollama URL    Ollama somewhere else, such as http://192.168.1.5:11434/v1
  --gpu           let Whisper listen on an NVIDIA GPU, about 4 GB more. --no-gpu turns it off
  --no-voice      don't download the speech models, about 1 GB
  --no-open       don't open the page
  --yes           answer yes to every question, except deleting chats
With the one-line command, put them after a --, such as: bash -c "..." -- --port 8720
USAGE
}

die() { printf '%s\n' "$*" >&2; exit 1; }
have() { command -v "$1" >/dev/null; }

confirm() {
  ((!yes)) || return 0
  [[ -t 0 ]] || return 1
  local reply
  read -rp "$1 [y/N] " reply || return 1
  [[ $reply == [yY]* ]]
}

as_root() {
  local command=("$@")
  ((!EUID)) || command=(sudo "$@")
  echo "  \$ ${command[*]}"
  "${command[@]}"
}

# From the container that is there now, if any.
saved() {
  docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$name" 2>/dev/null | sed -n "s/^$1=//p" ||
    true
}

ensure_docker() {
  if ! have docker; then
    if have pacman; then
      confirm "Docker is missing. Install it now?" || die "Install Docker: https://docs.docker.com/engine/install/"
      as_root pacman -S --needed --noconfirm docker
    else
      confirm "Docker is missing. Install it now, with Docker's own script from get.docker.com?" ||
        die "Install Docker: https://docs.docker.com/engine/install/"
      local script
      script=$(mktemp)
      curl -fsSL https://get.docker.com -o "$script"
      as_root sh "$script"
      rm -f "$script"
    fi
  fi
  ! docker info >/dev/null 2>&1 || return 0
  if have systemctl && ! systemctl is-active --quiet docker; then
    confirm "Docker isn't running. Start it now, and with this computer?" ||
      die "Start Docker, then run this again."
    as_root systemctl enable --now docker
  fi
  docker info >/dev/null 2>&1 || die "You can't use Docker yet. Run this, sign in to this computer again, then run the installer again:
  sudo usermod -aG docker $(id -un)
Whoever is in that group can do anything on this computer."
}

can_use_gpu() {
  if ! nvidia-smi -L >/dev/null 2>&1; then
    echo "Note: no working NVIDIA GPU was found here, so speech runs on the processor."
  elif ! grep -q "nvidia\.com/gpu" <<<"$(docker info 2>/dev/null)"; then
    echo "Note: Docker can't use the GPU yet, so speech runs on the processor. Install the NVIDIA Container
  Toolkit: https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html
  Then run: sudo nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml
  and run this again."
  else
    return 0
  fi
  return 1
}

# NVIDIA's libraries aren't ours to pass on, so this computer gets them from NVIDIA's own packages.
add_gpu() {
  local recipe before
  docker buildx version >/dev/null 2>&1 ||
    die "For the GPU, Docker needs buildx. Install it (docker-buildx or docker-buildx-plugin), or use --no-gpu."
  echo "Adding what the GPU needs, about 1.5 GB the first time."
  recipe=$(mktemp)
  before=$(docker image ls -q personal-assistant-gpu:latest)
  curl -fsSL "${scripts%/scripts}/docker/gpu.Dockerfile" -o "$recipe" &&
    docker build -t personal-assistant-gpu --build-arg "APP=$image" - <"$recipe" ||
    die "What the GPU needs couldn't be added, so nothing was changed. --no-gpu installs without it."
  rm -f "$recipe"
  image=personal-assistant-gpu
  old_gpu_image=$before
}

# The app also starts without a model, so nothing here stops the installation.
ensure_model() {
  local model=$1 url=${2%/v1}
  if ! curl -fs -m 5 -o /dev/null "$url/api/version"; then
    if [[ $url == http://127.0.0.1:11434 ]] && ! have ollama &&
      confirm "Ollama, which runs the language model, is missing. Install it now, with its own script from ollama.com?"; then
      local script
      script=$(mktemp)
      curl -fsSL https://ollama.com/install.sh -o "$script"
      sh "$script" || echo "Ollama didn't install."
      rm -f "$script"
      for _ in {1..20}; do ! curl -fs -m 5 -o /dev/null "$url/api/version" || break; sleep 1; done
    fi
    if ! curl -fs -m 5 -o /dev/null "$url/api/version"; then
      echo "Note: Ollama doesn't answer at $url. Start it, then run: ollama pull $model"
      return 0
    fi
  fi
  ! grep -qF "\"$model\"" <<<"$(curl -fs -m 5 "$url/api/tags")" || return 0
  if ! confirm "Download the language model $model? The usual one is about 3 GB."; then
    echo "Note: $model is missing. To get it: ollama pull $model"
  elif have ollama; then
    OLLAMA_HOST=$url ollama pull "$model" || echo "Note: $model didn't download."
  else
    curl -fsS -o /dev/null -d "{\"model\":\"$model\",\"stream\":false}" "$url/api/pull" ||
      echo "Note: $model didn't download."
  fi
}

install() {
  # Changes only what this script made, or the same command by hand.
  if docker inspect "$name" >/dev/null 2>&1 &&
    [[ -n $(docker inspect -f '{{index .Config.Labels "com.docker.compose.project"}}' "$name") ]]; then
    die "The container $name belongs to Docker Compose. Update it there."
  fi
  local option value
  for option in "${options[@]}"; do
    value=${!option:-$(saved "$option")}
    [[ -z $value ]] || export "$option=$value"
  done
  export UVICORN_PORT=${UVICORN_PORT:-8710}
  local files=${XDG_DATA_HOME:-$HOME/.local/share}/personal-assistant
  local speech=$files/speech more=()
  [[ -n $gpu ]] || gpu=$(docker inspect -f '{{index .Config.Labels "personal-assistant.gpu"}}' "$name" 2>/dev/null || true)
  if ((gpu)) && ! can_use_gpu; then gpu=0; fi
  local arguments=(--name "$name" --network host --restart unless-stopped -v "$name-data:/data")
  if ((gpu)); then
    arguments+=(--device nvidia.com/gpu=all)
  fi

  ensure_model "${PA_MODEL:-qwen3.5:4b}" "${PA_OLLAMA_URL:-http://127.0.0.1:11434/v1}"
  if ((voice)) && confirm "Download the speech models, about 1 GB, or check those that are here?"; then
    local script
    [[ -z ${PA_LISTENER:-} ]] || more+=("$PA_LISTENER")
    if ((gpu)); then
      # The same models in the GPU's format. Parakeet has none.
      [[ ${PA_LISTENER:-} == whisper-* ]] && more+=("faster-$PA_LISTENER") || more+=(faster-whisper-large-v3-turbo)
    fi
    script=$(mktemp)
    curl -fsSL "$scripts/get-speech-models.sh" -o "$script" && bash "$script" "$speech" "${more[@]}" ||
      echo "Note: the speech models didn't download, so voice may be off."
    rm -f "$script"
  fi
  [[ ! -d $speech ]] || arguments+=(-v "$speech:/speech:ro" -e PA_SPEECH_DIR=/speech)
  # Named only, so that a password's hash isn't in the list of running programs.
  for option in "${options[@]}"; do [[ -z ${!option:-} ]] || arguments+=(-e "$option"); done

  # Download first: the app keeps running if that fails.
  [[ -n ${PA_IMAGE:-} ]] || docker pull "$image"
  ((!gpu)) || add_gpu
  docker stop "$name" >/dev/null 2>&1 || true
  if curl -s -m 3 -o /dev/null "http://127.0.0.1:$UVICORN_PORT"; then
    docker start "$name" >/dev/null 2>&1 || true
    die "Something else uses port $UVICORN_PORT. Choose another with --port."
  fi
  docker rm -f "$name-before" >/dev/null 2>&1 || true
  docker rename "$name" "$name-before" 2>/dev/null || true
  if docker run -d "${arguments[@]}" "$image" >/dev/null && answers; then
    docker rm -f "$name-before" >/dev/null 2>&1 || true
    [[ -z $old_gpu_image ]] || docker image rm "$old_gpu_image" >/dev/null 2>&1 || true
  else
    docker logs --tail 20 "$name" >&2 || true
    docker rm -f "$name" >/dev/null 2>&1 || true
    if docker rename "$name-before" "$name" 2>/dev/null; then
      docker start "$name" >/dev/null
      ! answers || die "The new version didn't start, so the one from before runs again."
    fi
    die "The app didn't start. The reason may be above."
  fi

  local url=http://localhost:$UVICORN_PORT version
  version=$(curl -fs -m 3 "$url/api/health" | sed -n 's/.*"version":"\([^"]*\)".*/\1/p') || true
  echo "Ready: $url${version:+, version $version}"
  [[ -n ${PA_PASSWORD_HASH:-} ]] ||
    echo "There is no password: anyone who can use this computer can read the chats and approve tool calls."
  if ((open && EUID)) && [[ -n ${DISPLAY:-}${WAYLAND_DISPLAY:-} ]] && have xdg-open; then
    (setsid xdg-open "$url" >/dev/null 2>&1 &)
  fi
}

answers() {
  for _ in {1..60}; do
    ! curl -fs -m 3 -o /dev/null "http://127.0.0.1:$UVICORN_PORT/api/health" || return 0
    sleep 1
  done
  return 1
}

uninstall() {
  docker rm -f "$name" >/dev/null 2>&1 || true
  echo "The app is gone. The chats are still in the Docker volume $name-data."
  local reply=""
  [[ ! -t 0 ]] || read -rp "Delete all chats and settings too? They can't be restored. Type delete: " reply || true
  if [[ $reply == delete ]]; then
    docker volume rm "$name-data" >/dev/null
    echo "Deleted."
  fi
  echo "Docker, Ollama and the speech models stay."
}

main() {
  local action=install
  while (($#)); do
    case $1 in
      install | stop | start | uninstall) action=$1 ;;
      --port) export UVICORN_PORT=${2:?--port needs a number}; shift ;;
      --model) export PA_MODEL=${2:?--model needs a name}; shift ;;
      --ollama) export PA_OLLAMA_URL=${2:?--ollama needs an address}; shift ;;
      --gpu) gpu=1 ;;
      --no-gpu) gpu=0 ;;
      --no-voice) voice=0 ;;
      --no-open) open=0 ;;
      --yes) yes=1 ;;
      -h | --help) usage; return ;;
      *) usage >&2; return 2 ;;
    esac
    shift
  done
  [[ $(uname -s) == Linux ]] || die "This is for Linux. On Windows, use scripts/get-windows.ps1."
  [[ $(uname -m) == x86_64 ]] || die "This needs an amd64 computer."
  [[ ${UVICORN_PORT:-8710} =~ ^[0-9]{4,5}$ ]] || die "--port needs a number from 1024."
  have curl || die "Install curl, then run this again."
  ensure_docker
  case $action in
    install) install ;;
    uninstall) uninstall ;;
    *) docker "$action" "$name" ;;
  esac
}

main "$@"
