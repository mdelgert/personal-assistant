#!/usr/bin/env bash
# Claim a ready issue by creating issue/<number> on GitHub from main.
# GitHub refuses a branch that already exists, so two agents can't both claim it.
set -euo pipefail
number=${1:?usage: scripts/claim.sh <issue number>}
repo=mdelgert/personal-assistant
ready=$(gh issue view "$number" --repo "$repo" --json state,labels \
  --jq '.state == "OPEN" and any(.labels[]; .name == "ready")')
if [ "$ready" != true ]; then
  echo "Issue $number is not open and labelled ready. Stop." >&2
  exit 1
fi
sha=$(gh api "repos/$repo/git/ref/heads/main" --jq .object.sha)
gh api "repos/$repo/git/refs" -f ref="refs/heads/issue/$number" -f sha="$sha" --jq .ref
