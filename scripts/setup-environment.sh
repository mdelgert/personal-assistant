#!/usr/bin/env bash
# Once per environment: make its private settings with a random password.
#   scripts/setup-environment.sh staging      also starts the update timer
# It never replaces existing settings.
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/environment.sh
source scripts/environment.sh "${1:-}"
sign_in=$private/$environment-sign-in.env
umask 077
mkdir -p "$private"
if [ -e "$env_file" ]; then
  echo "$env_file already exists, so it was left alone."
else
  password=$(openssl rand -base64 18)
  image=$(scripts/test-image.sh)
  hash=$(docker run --rm -i --network none -v "$PWD/backend/src:/src:ro" -e PYTHONPATH=/src \
    -e PYTHONDONTWRITEBYTECODE=1 "$image" python -m personal_assistant.auth <<<"$password")
  echo "PASSWORD=$password" >"$sign_in"
  printf '%s\n' "$hash" "# PA_MODEL=qwen3.5:4b" >"$env_file"
  echo "The sign-in password is in $sign_in. Move it to a password manager, then delete that file."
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
