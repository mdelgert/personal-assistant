#!/usr/bin/env bash
# What is in progress and what each environment runs.
set -euo pipefail
cd "$(dirname "$0")/.."
repo=mdelgert/personal-assistant
echo "Open PRs:"
gh pr list --repo "$repo" --json number,headRefName,title,author \
  --jq '.[] | "  #\(.number) \(.headRefName) (\(.author.login)): \(.title)"'
echo "Claimed issues:"
git ls-remote --heads origin 'issue/*' | sed 's/^/  /'
echo "Worktrees:"
git worktree list | sed 's/^/  /'
show() ( # in a subshell, because environment.sh sets the same names each time
  source scripts/environment.sh "$1"
  if [ ! -f "$state/current" ]; then
    echo "$1: not deployed"
    return
  fi
  read -r commit _ since <"$state/current"
  health=$(curl -s --max-time 3 "http://localhost:$port/api/health" || true)
  running=$(sed -n 's/.*"commit":"\([^"]*\)".*/\1/p' <<<"$health")
  if [ "$running" = "$commit" ]; then
    version=$(sed -n 's/.*"version":"\([^"]*\)".*/\1/p' <<<"$health")
    [[ $version = *${commit:0:7}* ]] || version+=" (${commit:0:7})"
    echo "$1: http://localhost:$port runs $version since ${since%% *}"
  else
    echo "$1: PROBLEM. It should run ${commit:0:7}, but http://localhost:$port runs ${running:-nothing}"
  fi
  if [ -s "$state/failed" ]; then
    echo "  Failed and skipped: $(cut -c1-7 "$state/failed" | tail -3 | xargs)"
  fi
)
show staging
show production
echo "Newest merged commit: $(git ls-remote origin refs/heads/main | cut -c1-7)"
states=${PA_STATE_DIR:-$HOME/.local/state/personal-assistant}
on_staging=$(cut -d' ' -f1 "$states/staging/current" 2>/dev/null || true)
on_production=$(cut -d' ' -f1 "$states/production/current" 2>/dev/null || true)
if [ -n "$on_production" ] && [ "$on_staging" != "$on_production" ]; then
  echo "On staging, waiting for production:"
  git log --format='  %h %s' "$on_production..$on_staging" || echo "  (run git fetch to list them)"
fi
