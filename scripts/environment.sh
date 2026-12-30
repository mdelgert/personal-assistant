# Names and places for one environment. Source this with its name.
# shellcheck shell=bash
environment=$1
case $environment in
  production) project=personal-assistant port=8710 tried_on=staging ;;
  staging) project=personal-assistant-staging port=8711 tried_on="" ;;
  # For scripts/test-deploy.sh only.
  test) project=personal-assistant-deploy-test port=8719 tried_on="" ;;
  test-production) project=personal-assistant-deploy-test-production port=8718 tried_on=test ;;
  *)
    echo "Unknown environment: $environment" >&2
    exit 2
    ;;
esac
repository=mdelgert/personal-assistant
registry=ghcr.io/mdelgert/personal-assistant
private=${PA_CONFIG_DIR:-$HOME/.config/personal-assistant}
env_file=$private/$environment.env
locks=$private/locks/$environment
# Both environments share these, and the app only reads them.
speech=${PA_SPEECH_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/personal-assistant/speech}
# Make this folder to let both use an NVIDIA GPU. scripts/deploy.sh fills it, about 2 GB.
gpu=${PA_GPU_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/personal-assistant/gpu}
states=${PA_STATE_DIR:-$HOME/.local/state/personal-assistant}
state=$states/$environment
volume=${project}_data
