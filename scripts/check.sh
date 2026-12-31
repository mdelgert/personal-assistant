#!/usr/bin/env bash
# Runs inside the test container. Use `make check`, or `make check-documents` for only the first steps.
set -uo pipefail
cd "$(dirname "$0")/.."
logs=$(mktemp -d)
names=() pids=()
step() { # name, directory, command...
  local name=$1 dir=$2
  shift 2
  (cd "$dir" && "$@") >"$logs/$name" 2>&1 &
  names+=("$name") pids+=($!)
}
step stack . python scripts/stack.py
step issue-forms . python scripts/check_issue_forms.py
step secrets . gitleaks dir . --no-banner --redact
if [ "${1:-}" != documents ]; then
  step pins . python scripts/check_pins.py
  step published . python scripts/check_published.py
  step uv-lock backend uv lock --check --offline
  step licenses . python scripts/licenses.py check
  step api-types . python scripts/api_types.py check
  step py-format backend ruff format --check . ../scripts
  step py-lint backend ruff check . ../scripts
  step py-types backend pyright
  step py-tests backend pytest
  step web-lint frontend biome ci .
  step web-types frontend tsc --noEmit
  step web-tests frontend vitest run --configLoader native
  step web-build frontend bash -c 'vite build --configLoader native && python ../scripts/check_offline.py /tmp/dist'
fi
failed=0
for i in "${!pids[@]}"; do
  if wait "${pids[$i]}"; then
    echo "ok    ${names[$i]}"
  else
    failed=1
    echo "FAIL  ${names[$i]}"
    cat "$logs/${names[$i]}"
  fi
done
exit $failed
