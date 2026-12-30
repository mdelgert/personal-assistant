#!/usr/bin/env bash
# What is in progress: open PRs, claimed issues and worktrees.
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
echo "Staging and production: not set up yet (M1a)."
