# Names and places for one environment. Source this with its name.
# shellcheck shell=bash
environment=$1
case $environment in
  production) project=personal-assistant port=8710 ;;
  staging) project=personal-assistant-staging port=8711 ;;
  test) project=personal-assistant-deploy-test port=8719 ;; # scripts/test-deploy.sh only
  *)
    echo "Unknown environment: $environment" >&2
    exit 2
    ;;
esac
repository=mdelgert/personal-assistant
registry=ghcr.io/mdelgert/personal-assistant
private=${PA_CONFIG_DIR:-$HOME/.config/personal-assistant}
env_file=$private/$environment.env
state=${PA_STATE_DIR:-$HOME/.local/state/personal-assistant}/$environment
volume=${project}_data
