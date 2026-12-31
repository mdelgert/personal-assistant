#!/usr/bin/env bash
# Update an environment on this computer.
#   scripts/deploy.sh staging               the newest merged commit that has an image; a timer runs this
#   scripts/deploy.sh production <commit>   only when Matthew asks, and only what passed on staging
#   scripts/deploy.sh <environment> restart  the same version, after its private settings changed
#   scripts/deploy.sh staging migrate-db --to <postgresql or sqlite> [--force]
#       copies everything to the other database and uses that one. It asks for the address, or takes it
#       instead of the word postgresql. The old database stays as it is: see docs/EXTERNAL_DATABASE.md
# If the new version fails its checks, the previous image and data come back (only the image
# with DATABASE_URL), and staging doesn't try that commit again.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ ${1:-}:$# = staging:1 || ${1:-}:$# = *production:2 || ${1:-}:$# = test:2 || ${2:-}:$# = restart:2 \
  || "${*:2:2}:$#" = "migrate-db --to:4" || "${*:2:2}:$#:${5:-}" = "migrate-db --to:5:--force" ]] || { sed -n '2,10s/^# //p' "$0" >&2; exit 2; }
# shellcheck source=scripts/environment.sh
source scripts/environment.sh "$1"
# shellcheck source=scripts/documents.sh
source scripts/documents.sh
mkdir -p "$state"
exec 9>"$state/lock"
if [[ ${2:-} = restart || ${2:-} = migrate-db ]]; then
  flock -w 300 9 || { echo "Another $environment update is still running." >&2; exit 1; }
else
  flock -n 9 || { echo "Another $environment update is running."; exit 0; }
fi
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

say() { echo "$environment: $*"; }
fail() {
  say "$*" >&2
  exit 1
}

# The state folder holds "current" and "passed", with lines of: commit image time release
current_commit() { [ -f "$state/current" ] && cut -d' ' -f1 "$state/current" || true; }
current_image() { [ -f "$state/current" ] && cut -d' ' -f2 "$state/current" || true; }
new_release="" # Only production gets one, before it deploys.
release_of() { # commit ; what runs keeps its own, also when a new version is taken back
  if [ "$1" = "$(current_commit)" ]; then cut -d' ' -f4 "$state/current"; else echo "$new_release"; fi
}

fetch_main() {
  # HTTPS, because a timer has no SSH key. The repository is public.
  git fetch -q "https://github.com/$repository.git" main
}

pull() { # :commit or @digest -> prints the image by digest; fails if it isn't published
  local tag=$registry$1
  if [[ $environment = test* ]]; then
    tag=${PA_TEST_IMAGE%%:*}$1
  else
    # The package may be private, so borrow gh's sign-in for this one pull.
    export DOCKER_CONFIG=$work/docker
    mkdir -p "$DOCKER_CONFIG"
    if token=$(gh auth token 2>/dev/null); then
      docker login ghcr.io -u mdelgert --password-stdin <<<"$token" >/dev/null 2>&1
    fi
    docker pull -q "$tag" >/dev/null 2>"$work/pull" || {
      cat "$work/pull" >&2
      return 1
    }
    unset DOCKER_CONFIG
  fi
  docker image inspect -f '{{if .RepoDigests}}{{index .RepoDigests 0}}{{else}}{{.Id}}{{end}}' "$tag"
}

# Docker can pass an NVIDIA GPU on. The tests use an image without support for it.
has_gpu() { [[ $environment != test* ]] && grep -q "nvidia\.com/gpu" <<<"$(docker info 2>/dev/null)"; }
# Its libraries may not be published with this app, so they are added to the published image here.
gpu_images=personal-assistant-gpu
add_gpu() { # commit image ; prints the image to run
  if has_gpu && git cat-file -e "$1:docker/gpu.Dockerfile" 2>/dev/null; then
    git show "$1:docker/gpu.Dockerfile" >"$work/gpu.Dockerfile"
    docker build -q -t "$gpu_images:$1" --build-arg "APP=$2" - <"$work/gpu.Dockerfile"
  else
    echo "$2"
  fi
}
made_for_gpu() { [ "$(docker image inspect -f '{{index .Config.Labels "personal-assistant.gpu"}}' "$1" 2>/dev/null)" = 1 ]; }

# Only the private settings can open the app to other devices. An image or commit can't.
listen=$(sed -n 's/^UVICORN_HOST=//p' "$env_file" 2>/dev/null | tail -n 1 || true)
listen=${listen:-127.0.0.1}

# Set if the data is in the database in DATABASE_URL. The address holds a password, so it isn't kept.
read_external() {
  external=$(sed -n 's/^DATABASE_URL=//p' "$env_file" 2>/dev/null | tail -n 1 | sed 's/..*/yes/' || true)
}
read_external
if [ -n "$external" ]; then
  # Production needs a backup and a rehearsal, and neither can be made of that database yet.
  [ -z "$tried_on" ] || fail "it can't use DATABASE_URL yet: see docs/EXTERNAL_DATABASE.md. Nothing was changed"
  mkdir -p "$database"
fi

compose() { # commit image arguments...
  local commit=$1 image=$2 files=(-f "$work/compose.yaml")
  shift 2
  if [[ $environment = test* ]]; then
    cp compose.yaml "$work/compose.yaml"
  else
    git show "$commit:compose.yaml" >"$work/compose.yaml"
  fi
  if has_gpu && made_for_gpu "$image"; then
    git show "$commit:compose.gpu.yaml" >"$work/compose.gpu.yaml"
    files+=(-f "$work/compose.gpu.yaml")
  fi
  if [ -n "$external" ]; then
    if [[ $environment = test* ]]; then
      cp compose.database.yaml "$work/compose.database.yaml"
    else
      git show "$commit:compose.database.yaml" >"$work/compose.database.yaml" || return 1
    fi
    files+=(-f "$work/compose.database.yaml")
  fi
  PA_PROJECT=$project PA_IMAGE=$image PA_ENV_FILE=$env_file PA_ENVIRONMENT=$environment \
    PA_PORT=$port PA_LISTEN=$listen PA_RELEASE=$(release_of "$commit") PA_LOCKS=$locks PA_SPEECH=$speech \
    PA_DATABASE=$database docker compose "${files[@]}" "$@"
}

data_command() { # image arguments... ; works on the data while the app is stopped
  local image=$1
  shift
  docker run --rm --network none --read-only --tmpfs /tmp --cap-drop ALL \
    -v "$volume:/data" "$image" python -m personal_assistant.backup "$@"
}

status_of() { curl -s -o "$work/answer" -w '%{http_code}' --max-time 10 "$@" || true; }

verify() { # commit
  local url=http://localhost:$port password
  [ "$(status_of "$url/api/health")" = 200 ] || { say "no answer from $url"; return 1; }
  grep -q "\"commit\":\"$1\"" "$work/answer" || { say "it runs a different commit"; return 1; }
  # Asks only whether there is one. An app that can't be asked is not trusted.
  password=$(docker exec "$project-app-1" sh -c 'echo "${PA_PASSWORD_HASH:+set}"') \
    || { say "its settings can't be checked"; return 1; }
  if [ -n "$password" ]; then
    [ "$(status_of "$url/api/chats")" = 401 ] || { say "strangers aren't refused"; return 1; }
    # A 401 also proves the app has the password: without one the answer is 503.
    [ "$(status_of "$url/api/sign-in" -H 'Content-Type: application/json' \
      -d '{"password":"not the password"}')" = 401 ] || { say "sign-in doesn't work"; return 1; }
  else
    [ "$(status_of "$url/api/chats")" = 200 ] || { say "it can't be used without a password"; return 1; }
    say "no password is set, so everyone on this computer is let in"
  fi
  # Anything but the loopback address must be refused, unless the settings open it.
  local address addresses reached=""
  addresses=$(ip -o addr show scope global | awk '{sub("/.*", "", $4); print $4}')
  [ -n "$addresses" ] || { say "this computer's network addresses can't be read"; return 1; }
  for address in $addresses; do
    if curl -s -o /dev/null --max-time 2 "http://${address/#*:*/[$address]}:$port/"; then
      reached=$address
    fi
  done
  if [ "$listen" = 127.0.0.1 ]; then
    [ -z "$reached" ] || { say "it can be reached at $reached"; return 1; }
  elif [ -n "$reached" ]; then
    say "other devices can reach it, as its settings ask, if the firewall lets them"
  else
    say "its settings open it to other devices, but this version doesn't support that yet"
  fi
}

start() { # commit image
  # Docker takes one that keeps crashing for started, and Compose would give up on it at once.
  if [ "$(docker inspect -f '{{.State.Restarting}}' "$project-app-1" 2>/dev/null)" = true ]; then
    compose "$1" "$2" stop >/dev/null 2>&1
  fi
  compose "$1" "$2" up -d --wait --wait-timeout 90 >"$work/up" 2>&1 || {
    cat "$work/up"
    return 1
  }
  verify "$1"
}

replace_with() { # commit image ; the same steps for every environment
  local commit=$1 image=$2 old_commit old_image backup=""
  old_commit=$(current_commit) old_image=$(current_image)
  [ -f "$env_file" ] || fail "there is no $env_file. Run scripts/setup-environment.sh $environment"
  # Only with the folder. A lost file must block every tool, not come back empty.
  if [ ! -d "$locks" ]; then
    install -d -m 755 "$locks"
    install -m 644 <(echo '{"tools": {}}') "$locks/tools.json"
  fi
  # Empty until scripts/get-speech-models.sh fills it.
  mkdir -p "$speech"
  if [ -n "$old_image" ]; then
    # Stopped first, so nothing written after the backup can be lost by a rollback.
    compose "$old_commit" "$old_image" stop >/dev/null 2>&1
    if [ -n "$external" ]; then
      say "its data is in the database in DATABASE_URL, so no backup is made here"
    elif ! backup=$(data_command "$old_image" create); then
      compose "$old_commit" "$old_image" start >/dev/null 2>&1 || true
      fail "the backup failed, so nothing was changed"
    fi
  fi
  if start "$commit" "$image"; then
    echo "$commit $image $(date -Is) $new_release" | tee "$state/current" >>"$state/passed"
    status_of "http://localhost:$port/api/health" >/dev/null
    say "now runs $(sed -n 's/.*"version":"\([^"]*\)".*/\1/p' "$work/answer"), commit $commit"
    return
  fi
  compose "$commit" "$image" logs --tail 30 2>&1 | tail -30 || true
  echo "$commit" >>"$state/failed"
  compose "$commit" "$image" down >/dev/null 2>&1
  [ -n "$old_image" ] || fail "$commit failed, and there is no earlier version to go back to"
  [ -n "$external" ] || data_command "$old_image" restore "$backup" >/dev/null
  start "$old_commit" "$old_image" || fail "$commit failed, and so did going back to $old_commit"
  [ -z "$external" ] || fail "$commit failed its checks. Went back to $old_commit. The database was left as it is"
  fail "$commit failed its checks. Went back to $old_commit with its data"
}

rehearse() { # commit image ; starts the new version on a copy of the data, with no network
  local image=$2 name=$project-rehearsal copy=${volume}_rehearsal backup
  # From the running app, so nothing stops until this has passed.
  backup=$(docker exec "$project-app-1" python -m personal_assistant.backup create) \
    || fail "the backup failed, so nothing was changed"
  say "backed up as $backup. Trying the new version on a copy"
  forget_rehearsal() {
    docker rm -f "$name" >/dev/null 2>&1 || true
    docker volume rm "$copy" >/dev/null 2>&1 || true
  }
  forget_rehearsal
  docker run --rm --network none -v "$volume:/from:ro" -v "$copy:/data" "$image" \
    sh -c "mkdir -p /data/backups && cp -r '/from/backups/$backup' /data/backups/" \
    && docker run --rm --network none -v "$copy:/data" "$image" \
      python -m personal_assistant.backup restore "$backup" >/dev/null \
    && docker run -d --name "$name" --network none --read-only --tmpfs /tmp --cap-drop ALL \
      -v "$copy:/data" "$image" >/dev/null \
    && wait_until_healthy "$name" \
    && docker exec "$name" python -m personal_assistant.chats || {
    docker logs --tail 20 "$name" 2>&1 || true
    forget_rehearsal
    fail "$1 can't open a copy of the data, so nothing was changed"
  }
  forget_rehearsal
}

wait_until_healthy() { # container
  local state
  for _ in $(seq 60); do
    state=$(docker inspect -f '{{.State.Status}} {{.State.Health.Status}}' "$1")
    [ "$state" != "running healthy" ] || return 0
    [[ $state = running* ]] || return 1
    sleep 0.5
  done
  return 1
}

next_release() { # prints today's next tag
  local day tags last
  day=v$(date +%Y.%m.%d)
  tags=$(gh api "repos/$repository/git/matching-refs/tags/$day." --jq '.[].ref') || return 1
  last=$(sed 's/.*\.//' <<<"$tags" | sort -n | tail -n 1)
  echo "$day.$((${last:-0} + 1))"
}

release() { # commit
  if gh release create "$new_release" --repo "$repository" --target "$1" --generate-notes; then
    say "tagged as $new_release"
  else
    say "deployed, but the release couldn't be created. Make $new_release by hand for $1"
  fi
}

remove_old_images() {
  # Docker keeps any image a container uses, and GHCR has the rest.
  docker image ls -q --no-trunc "$registry" | sort -u | xargs -r docker image rm -f >/dev/null 2>&1 || true
  # Nobody else has these, so keep the last two of each environment. Without -f, for one in use.
  docker image ls -q --no-trunc "$gpu_images" | sort -u \
    | grep -vxFf <(tail -qn 2 "$states"/{staging,production}/passed 2>/dev/null | cut -d' ' -f2) \
    | xargs -r docker image rm >/dev/null 2>&1 || true
}

if [ "${2:-}" = restart ]; then
  [ -n "$(current_image)" ] || fail "nothing runs here yet"
  # Compose replaces the container only if its settings changed.
  start "$(current_commit)" "$(current_image)" || fail "it failed its checks with these settings"
  say "runs with its current settings"
  exit
fi

migrate_db() { # postgresql, an address, or sqlite ; --force or nothing
  local to=$1 force=${2:-} commit image before
  commit=$(current_commit) image=$(current_image)
  [ -z "$tried_on" ] || fail "it stays on SQLite for now: see docs/EXTERNAL_DATABASE.md. Nothing was changed"
  [ -n "$image" ] || fail "nothing runs here yet"
  docker run --rm --network none "$image" python -c 'import personal_assistant.move_data' 2>/dev/null \
    || fail "the version that runs can't do this yet. Nothing was changed"
  export PA_MOVE_TO=""
  if [ "$to" = sqlite ]; then
    [ -n "$external" ] || fail "its data is in SQLite already"
  else
    [ -z "$external" ] || fail "its data is in PostgreSQL already"
    # Typed, so it isn't kept in the shell's history. It has the password in it.
    if [ "$to" = postgresql ]; then IFS= read -rs -p "Address, postgresql://...: " to && echo >&2; fi
    [[ $to =~ ^postgres(ql)?://[^[:space:]]+$ ]] || fail "that isn't an address like postgresql://... Nothing was changed"
    PA_MOVE_TO=$to
    to=postgresql
  fi
  mkdir -p "$database"
  compose "$commit" "$image" stop >/dev/null 2>&1
  # The names of the settings only, so no address shows up in a list of processes.
  if ! docker run --rm --network host --read-only --tmpfs /tmp --cap-drop ALL --env-file "$env_file" -e PA_MOVE_TO \
    -v "$volume:/data" -v "$database:/database:ro" "$image" python -m personal_assistant.move_data "$to" ${force:+"$force"}; then
    start "$commit" "$image" || fail "the copy failed, and so did starting again with the database from before"
    fail "still uses the database from before"
  fi
  before=$(mktemp "$env_file.XXXXXX")
  cp -p "$env_file" "$before"
  if [ "$to" = sqlite ]; then
    # Kept as a comment. To go back without copying, make it a setting again and restart.
    sed -i 's/^DATABASE_URL=/# &/' "$env_file"
  else
    sed -i -e '/^\(# \)\?DATABASE_URL=/d' -e '$a\' "$env_file"
    printf 'DATABASE_URL=%s\n' "$PA_MOVE_TO" >>"$env_file"
  fi
  read_external
  if start "$commit" "$image" && docker exec "$project-app-1" python -m personal_assistant.chats; then
    rm "$before"
    say "now uses $to. The database from before is still there, unchanged"
    return
  fi
  mv "$before" "$env_file"
  read_external
  start "$commit" "$image" || fail "it failed its checks with $to, and so did going back"
  fail "it failed its checks with $to, so it uses the database from before again"
}

if [ "${2:-}" = migrate-db ]; then
  migrate_db "$4" "${5:-}"
  exit
fi

if [ -z "$tried_on" ]; then
  if [ "$environment" = test ]; then
    commits=${2//,/ }
  else
    fetch_main
    # Only newer than what runs. A merge that changes only documents publishes no image.
    commits=$(with_images FETCH_HEAD "$(current_commit)")
  fi
  image=""
  for commit in $commits; do
    [ "$commit" != "$(current_commit)" ] || exit 0
    if grep -qx "$commit" "$state/failed" 2>/dev/null; then
      say "$commit failed before, so it isn't tried again"
      continue
    fi
    # Publishing takes a few minutes after a merge. Until then the one before it will do.
    ! image=$(pull ":$commit") || break
    say "$commit isn't published yet"
  done
  [ -n "$image" ] || exit 0
  image=$(add_gpu "$commit" "$image") || fail "what the GPU needs couldn't be added, so nothing was changed"
  replace_with "$commit" "$image"
else
  commit=$2
  if [ "$environment" = production ]; then
    fetch_main
    commit=$(git rev-parse --verify --quiet "$2^{commit}") || fail "there is no commit $2"
  fi
  # The exact image that passed, never a new build.
  image=$(grep "^$commit " "$states/$tried_on/passed" 2>/dev/null | tail -1 | cut -d' ' -f2) || true
  [ -n "$image" ] || fail "$commit hasn't passed on $tried_on"
  [ "$commit" != "$(current_commit)" ] || { say "already runs $commit"; exit 0; }
  [[ $image != *@* ]] || pull "@${image#*@}" >/dev/null || fail "$image can't be pulled"
  if [ "$environment" = production ]; then
    new_release=$(next_release) || fail "GitHub didn't give the next release number, so nothing was changed"
  else
    new_release=release-of-$commit
  fi
  [ -z "$(current_image)" ] || rehearse "$commit" "$image"
  replace_with "$commit" "$image"
  [ "$environment" != production ] || release "$commit"
fi
[[ $environment = test* ]] || remove_old_images
