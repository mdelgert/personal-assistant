#!/usr/bin/env bash
# Once per environment: make its private settings with a random password.
#   scripts/setup-environment.sh staging      also starts the update timer
# It never replaces existing settings. To change only whether sign-in is needed:
#   scripts/setup-environment.sh <environment> --no-password   everyone on this computer gets in
#   scripts/setup-environment.sh <environment> --password      the password from before, or a new one
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/environment.sh
source scripts/environment.sh "${1:-}"
change=${2:-}
[[ $# -le 2 && $change =~ ^(|--password|--no-password)$ ]] || { sed -n '2,7s/^# //p' "$0" >&2; exit 2; }
sign_in=$private/$environment-sign-in.env
umask 077
mkdir -p "$private"

new_password() { # prints the line for the settings, and keeps the password itself apart
  local password image
  password=$(openssl rand -base64 18)
  image=$(scripts/test-image.sh)
  docker run --rm -i --network none -v "$PWD/backend/src:/src:ro" -e PYTHONPATH=/src \
    -e PYTHONDONTWRITEBYTECODE=1 "$image" python -m personal_assistant.auth <<<"$password"
  echo "PASSWORD=$password" >"$sign_in"
  echo "The sign-in password is in $sign_in. Move it to a password manager, then delete that file." >&2
}

if [ -n "$change" ] && [ -e "$env_file" ]; then
  before=$(mktemp "$env_file.XXXXXX")
  trap 'rm -f "$before"' EXIT
  cp -p "$env_file" "$before"
  if [ "$change" = --no-password ]; then
    sed -i 's/^PA_PASSWORD_HASH=./# &/' "$env_file"
  elif ! grep -q '^PA_PASSWORD_HASH=.' "$env_file"; then
    if grep -q '^# PA_PASSWORD_HASH=.' "$env_file"; then
      sed -i 's/^# \(PA_PASSWORD_HASH=.\)/\1/' "$env_file"
    else
      line=$(new_password)
      echo "$line" >>"$env_file"
    fi
  fi
  if ! scripts/deploy.sh "$environment" restart; then
    cp -p "$before" "$env_file"
    scripts/deploy.sh "$environment" restart || true
    echo "$environment: that didn't work, so the settings are as they were." >&2
    exit 1
  fi
  exit
fi

if [ -e "$env_file" ]; then
  echo "$env_file already exists, so it was left alone."
else
  line=""
  [ "$change" = --no-password ] || line=$(new_password)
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
