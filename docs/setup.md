# Repository setup

What was set when the repository was created, and what is left.

## Applied
- Squash merge only, auto-merge available, merged branches deleted.
- Actions: read-only token, GitHub's own actions only, pinned to full commits.
- Secret scanning with push protection, private vulnerability reports, Dependabot alerts and
  security updates.

## After Matthew approves the bootstrap PR
Changing GitHub settings needs Matthew's say-so.

1. Turn on the ruleset, before merging:
   ```sh
   gh api -X POST repos/mdelgert/personal-assistant/rulesets --input .github/ruleset-main.json
   ```
2. Squash-merge the PR. This starts the `publish` workflow.
3. After the license notices in
   [#18](https://github.com/mdelgert/personal-assistant/issues/18) are merged, and before staging, make
   both GHCR packages public in their settings, so machines can pull them without a token:
   `personal-assistant` and `personal-assistant-test`. GitHub has no API for this.
4. Turn on CodeQL:
   ```sh
   gh api -X PATCH repos/mdelgert/personal-assistant/code-scanning/default-setup -f state=configured
   ```
5. Prove the guards: a failing PR can't merge, a second open PR fails, and claiming an issue twice
   fails.
6. In T3, turn on automatic worktree cleanup for merged PRs, under Settings, Worktrees, Cleanup.

## Updating versions
- Edit the exact version, then run `make lock`. It works in a container.
- After changing the API, run `make api-types` to update the front end's types.
- Python, Node, uv and pnpm versions also appear in `mise.toml` and the Dockerfiles, and the
  Playwright package must match its image. `make check` fails if they differ, so a Dependabot PR
  that changes only one of them needs the others updated by hand.
- New releases wait a week. For an urgent security fix, use the exception settings in
  `backend/pyproject.toml` and `frontend/pnpm-workspace.yaml`.
