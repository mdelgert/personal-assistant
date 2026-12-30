#!/usr/bin/env bash
# Once per environment: make its private settings with a random password.
#   scripts/setup-environment.sh staging      also starts the update timer
# It never replaces existing settings. To change one thing and restart:
#   scripts/setup-environment.sh <environment> --no-password   everyone on this computer gets in
#   scripts/setup-environment.sh <environment> --password      the password from before, or a new one
#   scripts/setup-environment.sh <environment> --set-password  asks for one you choose
#   scripts/setup-environment.sh <environment> --remote <name> <proxy address>
#       other devices get in at https://<name>, through that proxy: see docs/REMOTE_ACCESS.md
#   scripts/setup-environment.sh <environment> --local         this computer only again
set -euo pipefail
cd "$(dirname "$0")/.."
usage() { sed -n '2,11s/^# //p' "$0" >&2; exit 2; }
# shellcheck source=scripts/environment.sh
source scripts/environment.sh "${1:-}"
change=${2:-} name=${3:-} proxy=${4:-}
case $change:$# in
  :1 | --password:2 | --no-password:2 | --set-password:2 | --local:2) ;;
  --remote:4)
    [[ $name =~ ^[a-z0-9][a-z0-9.,-]*$ ]] || { echo "Give the name in small letters, without https:// or a port." >&2; exit 2; }
    [[ $proxy =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]] || { echo "Give the proxy's IPv4 address, such as 192.168.1.5." >&2; exit 2; }
    ;;
  *) usage ;;
esac
sign_in=$private/$environment-sign-in.env
umask 077
mkdir -p "$private"

hash_of() { # reads a password, prints its line for the settings
  local image
  # The image that runs here will do, and the test image is several gigabytes.
  image=$(cut -d' ' -f2 "$state/current" 2>/dev/null) || image=$(scripts/test-image.sh)
  docker run --rm -i --network none -v "$PWD/backend/src:/src:ro" -e PYTHONPATH=/src \
    -e PYTHONDONTWRITEBYTECODE=1 "$image" python -m personal_assistant.auth "$@"
}

new_password() { # prints the line for the settings, and keeps the password itself apart
  local password
  password=$(openssl rand -base64 18)
  printf '%s\n' "$password" | hash_of
  echo "PASSWORD=$password" >"$sign_in"
  echo "The sign-in password is in $sign_in. Move it to a password manager, then delete that file." >&2
}

chosen_password() { # the same, but the password is typed, and kept nowhere
  local password again
  # printf and a pipe, because bash may write a here-string to a temporary file.
  IFS= read -rs -p "New password: " password && echo >&2
  IFS= read -rs -p "Again: " again && echo >&2
  [ -n "$password" ] || { echo "The password is empty, so nothing was changed." >&2; return 1; }
  [ "$password" = "$again" ] || { echo "The two passwords differ, so nothing was changed." >&2; return 1; }
  printf '%s\n' "$password" | hash_of --any-length
}

remove_line() { sed -i -e "/^\(# \)\?$1=/d" "$env_file"; }
set_line() { # name value
  remove_line "$1"
  sed -i -e '$a\' "$env_file" # ends the last line, if it wasn't
  echo "$1=$2" >>"$env_file"
}

if [ -n "$change" ] && [ -e "$env_file" ]; then
  if [ "$change" = --set-password ]; then
    line=$(chosen_password)
  elif [ "$change" = --remote ] && ! grep -q '^PA_PASSWORD_HASH=.' "$env_file"; then
    echo "$environment has no password. Choose one first: scripts/setup-environment.sh $environment --set-password" >&2
    exit 1
  fi
  before=$(mktemp "$env_file.XXXXXX")
  trap 'rm -f "$before"' EXIT
  cp -p "$env_file" "$before"
  case $change in
    --no-password) sed -i 's/^PA_PASSWORD_HASH=./# &/' "$env_file" ;;
    --set-password) set_line PA_PASSWORD_HASH "${line#*=}" ;;
    --remote)
      # A proxy on this computer, such as Tailscale Serve, needs no open port.
      listen=0.0.0.0
      [[ $proxy != 127.* ]] || listen=127.0.0.1
      set_line UVICORN_HOST "$listen"
      set_line PA_ALLOWED_HOSTS "$name"
      set_line FORWARDED_ALLOW_IPS "$proxy"
      ;;
    --local) for line in UVICORN_HOST PA_ALLOWED_HOSTS FORWARDED_ALLOW_IPS; do remove_line "$line"; done ;;
    --password)
      if ! grep -q '^PA_PASSWORD_HASH=.' "$env_file"; then
        if grep -q '^# PA_PASSWORD_HASH=.' "$env_file"; then
          sed -i 's/^# \(PA_PASSWORD_HASH=.\)/\1/' "$env_file"
        else
          line=$(new_password)
          echo "$line" >>"$env_file"
        fi
      fi
      ;;
  esac
  if ! scripts/deploy.sh "$environment" restart; then
    cp -p "$before" "$env_file"
    scripts/deploy.sh "$environment" restart || true
    echo "$environment: that didn't work, so the settings are as they were." >&2
    exit 1
  fi
  if [ "$change" = --set-password ] && [ -e "$sign_in" ]; then
    echo "The password in $sign_in no longer works. You can delete that file."
  fi
  exit
fi

if [ -e "$env_file" ]; then
  echo "$env_file already exists, so it was left alone."
else
  line=""
  case $change in
    --no-password) ;;
    --set-password) line=$(chosen_password) ;;
    --remote | --local) echo "$environment isn't set up yet. First run scripts/setup-environment.sh $environment" >&2; exit 1 ;;
    *) line=$(new_password) ;;
  esac
  printf '%s\n' "${line:-# PA_PASSWORD_HASH=}" "# PA_MODEL=qwen3.5:4b" >"$env_file"
fi
if [ "$environment" = staging ]; then
  units=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user
  mkdir -p "$units"
  sed "s|@REPOSITORY@|$PWD|" deploy/personal-assistant-staging.service \
    >"$units/personal-assistant-staging.service"
  cp deploy/personal-assistant-staging.timer "$units/"
  systemctl --user daemon-reload
  systemctl --user enable --now personal-assistant-staging.timer
fi
