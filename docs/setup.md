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
- In T3, turn on automatic worktree cleanup for merged PRs, under Settings, Worktrees, Cleanup.
- Choose the second machine for backups.

## The two images

Only the app's image is published. Nothing else is ever pushed to a registry.

| | `ghcr.io/mdelgert/personal-assistant` | `personal-assistant-test` |
|---|---|---|
| What it is | The app. Staging and production run it | The toolbox for tests, in CI and on your own computer |
| Published | On GHCR | Never. It is built on your computer, and kept in GitHub Actions' cache for CI |
| Holds | The app and what it needs to run | Playwright with Chromium's headless shell, Python with uv, Node, pnpm, gitleaks and every locked dependency. No app code and no secrets |
| Made from | `Dockerfile` | `docker/test.Dockerfile` |
| Tag | The commit. `latest` is the newest one, for trying the app elsewhere. What [an NVIDIA GPU](VOICE.md#turn-on-the-gpu) needs is added on the computer that has one | A hash of its Dockerfile and the dependency files, from `scripts/test-image.sh` |
| Size | About 0.9 GB | About 3 GB |

- **Deploying:** staging runs the image of the newest commit on `main` that has one. Production gets the
  very image that staging tested, by its digest. Nothing is built again. With an NVIDIA GPU that is the image
  staging made of the published one, which stays on `o1`.
- **Documents only:** a merge that changes nothing but documents publishes no image, and staging stays as it
  is. To deploy, name the commit that staging runs, which `scripts/status.sh` shows, not the newest one.
  `scripts/documents.sh` lists what counts as a document.
- **Testing:** `make check` and the other test targets run in the test image, with the source mounted
  read-only. `scripts/test-image.sh` uses the one on this computer, else builds it.
  It changes only when a tool or dependency does.
- **Why there are two:** tests don't install browsers and dependencies each time, they run in the
  same environment here and on GitHub, and the app's image stays small, without test tools.
- **Nothing proprietary:** the test image holds only the browser that the tests use. A full Chrome would bring
  Google's Widevine.
- **Who can pull the app's image:** everyone, for the one `docker run` command in the README. Only CI on `main`
  publishes it, in `.github/workflows/publish.yml`.

## Setting up a computer to run it
1. Install Docker, Git, Make, `gh` and Ollama, then run `ollama pull qwen3.5:4b`.
2. Clone the repository. Run `scripts/setup-environment.sh staging`, and the same for `production`.
   Each prints where its password is. Add `--no-password` for no sign-in, or
   `--set-password` to choose it. To use it from a phone, see [Remote access](REMOTE_ACCESS.md).
3. Run `loginctl enable-linger`, so the staging timer runs when nobody is signed in.
4. Once staging passes, deploy that commit with `scripts/deploy.sh production <commit>`.

## Updating versions
- Edit the exact version, then run `make lock`. It works in a container.
- After changing the API, run `make api-types` to update the front end's types.
- Python, Node, uv and pnpm versions also appear in `mise.toml` and the Dockerfiles, and the
  Playwright package must match `docker/test.Dockerfile`. `make check` fails if they differ, so a Dependabot PR
  that changes only one of them needs the others updated by hand.
- New releases wait a week. For an urgent security fix, use the exception settings in
  `backend/pyproject.toml` and `frontend/pnpm-workspace.yaml`.
