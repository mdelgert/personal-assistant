# Repository setup

What was set when the repository was created, and what is left.

## Applied
- Squash merge only, auto-merge available, merged branches deleted.
- Actions: read-only token, GitHub's own actions only, pinned to full commits.
- Secret scanning with push protection, private vulnerability reports, Dependabot alerts and
  security updates.

- The `main` ruleset in `.github/ruleset-main.json`, and CodeQL's default setup. Changing GitHub
  settings needs Matthew's say-so.

## Left for Matthew
- Make both GHCR packages public in their settings: `personal-assistant` and
  `personal-assistant-test`. GitHub has no API for this. Until then, a computer needs `gh` signed in
  to pull them.
- In T3, turn on automatic worktree cleanup for merged PRs, under Settings, Worktrees, Cleanup.
- Choose the second machine for backups.

## Setting up a computer to run it
1. Install Docker, Git, Make, `gh` and Ollama, then run `ollama pull qwen3.5:4b`.
2. Clone the repository. Run `scripts/setup-environment.sh staging`, and the same for `production`.
   Each prints where its password is. Add `--no-password` for no sign-in.
3. Run `loginctl enable-linger`, so the staging timer runs when nobody is signed in.
4. Once staging passes, deploy that commit with `scripts/deploy.sh production <commit>`.

## Updating versions
- Edit the exact version, then run `make lock`. It works in a container.
- After changing the API, run `make api-types` to update the front end's types.
- Python, Node, uv and pnpm versions also appear in `mise.toml` and the Dockerfiles, and the
  Playwright package must match its image. `make check` fails if they differ, so a Dependabot PR
  that changes only one of them needs the others updated by hand.
- New releases wait a week. For an urgent security fix, use the exception settings in
  `backend/pyproject.toml` and `frontend/pnpm-workspace.yaml`.
