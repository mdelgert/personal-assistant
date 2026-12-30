#!/usr/bin/env bash
# Update an environment on this computer.
#   scripts/deploy.sh staging      the newest merged commit; a timer runs this
# If the new version fails its checks, the previous image and data come back, and
# that commit isn't tried again.
set -euo pipefail
cd "$(dirname "$0")/.."
[ $# -ge 1 ] || { sed -n '2,5s/^# //p' "$0" >&2; exit 2; }
# shellcheck source=scripts/environment.sh
source scripts/environment.sh "$1"
mkdir -p "$state"
exec 9>"$state/lock"
flock -n 9 || { echo "Another $environment update is running."; exit 0; }
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

say() { echo "$environment: $*"; }
fail() {
  say "$*" >&2
  exit 1
}

# The state folder holds "current" and "passed", with lines of: commit image time
current_commit() { [ -f "$state/current" ] && cut -d' ' -f1 "$state/current" || true; }
current_image() { [ -f "$state/current" ] && cut -d' ' -f2 "$state/current" || true; }

fetch_main() {
  # HTTPS, because a timer has no SSH key. The repository is public.
  git fetch -q "https://github.com/$repository.git" main
}

pull() { # commit -> prints the image by digest; fails if it isn't published
  local tag=$registry:$1
  if [ "$environment" = test ]; then
    tag=$PA_TEST_IMAGE:$1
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

compose() { # commit image arguments...
  local commit=$1 image=$2
  shift 2
  if [ "$environment" = test ]; then
    cp compose.yaml "$work/compose.yaml"
  else
    git show "$commit:compose.yaml" >"$work/compose.yaml"
  fi
  PA_PROJECT=$project PA_IMAGE=$image PA_ENV_FILE=$env_file PA_ENVIRONMENT=$environment \
    PA_PORT=$port docker compose -f "$work/compose.yaml" "$@"
}

data_command() { # image arguments... ; works on the data while the app is stopped
  local image=$1
  shift
  docker run --rm --network none --read-only --tmpfs /tmp --cap-drop ALL \
    -v "$volume:/data" "$image" python -m personal_assistant.backup "$@"
}

status_of() { curl -s -o "$work/answer" -w '%{http_code}' --max-time 10 "$@" || true; }

verify() { # commit
  local url=http://localhost:$port
  [ "$(status_of "$url/api/health")" = 200 ] || { say "no answer from $url"; return 1; }
  grep -q "\"commit\":\"$1\"" "$work/answer" || { say "it runs a different commit"; return 1; }
  [ "$(status_of "$url/api/chats")" = 401 ] || { say "strangers aren't refused"; return 1; }
  # A 401 also proves a password is set: without one the answer is 503.
  [ "$(status_of "$url/api/sign-in" -H 'Content-Type: application/json' \
    -d '{"password":"not the password"}')" = 401 ] || { say "sign-in doesn't work"; return 1; }
  # Anything but the loopback address must be refused.
  local address
  for address in $(hostname -I); do
    if curl -s -o /dev/null --max-time 2 "http://${address/#*:*/[$address]}:$port/"; then
      say "it can be reached at $address"
      return 1
    fi
  done
}

start() { # commit image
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
  if [ -n "$old_image" ]; then
    # Stopped first, so nothing written after the backup can be lost by a rollback.
    compose "$old_commit" "$old_image" stop >/dev/null 2>&1
    if ! backup=$(data_command "$old_image" create); then
      compose "$old_commit" "$old_image" start >/dev/null 2>&1 || true
      fail "the backup failed, so nothing was changed"
    fi
  fi
  if start "$commit" "$image"; then
    echo "$commit $image $(date -Is)" | tee "$state/current" >>"$state/passed"
    say "now runs $commit"
    return
  fi
  compose "$commit" "$image" logs --tail 30 2>&1 | tail -30 || true
  echo "$commit" >>"$state/failed"
  compose "$commit" "$image" down >/dev/null 2>&1
  [ -n "$old_image" ] || fail "$commit failed, and there is no earlier version to go back to"
  data_command "$old_image" restore "$backup" >/dev/null
  start "$old_commit" "$old_image" || fail "$commit failed, and so did going back to $old_commit"
  fail "$commit failed its checks. Went back to $old_commit with its data"
}

remove_old_images() {
  # Docker keeps any image a container uses, and GHCR has the rest.
  docker image ls -q --no-trunc "$registry" | sort -u | xargs -r docker image rm -f >/dev/null 2>&1 || true
}

case $environment in
  staging | test)
    if [ "$environment" = test ]; then
      commit=$2
    else
      fetch_main
      commit=$(git rev-parse FETCH_HEAD)
    fi
    [ "$commit" != "$(current_commit)" ] || exit 0
    if grep -qx "$commit" "$state/failed" 2>/dev/null; then
      say "$commit failed before, so it isn't tried again"
      exit 0
    fi
    # Publishing takes a few minutes after a merge. The timer tries again.
    image=$(pull "$commit") || { say "$commit isn't published yet"; exit 0; }
    replace_with "$commit" "$image"
    [ "$environment" = test ] || remove_old_images
    ;;
  *) fail "not available yet" ;;
esac
