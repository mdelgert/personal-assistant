# Review later

On 2026-12-29 Matthew asked for the work to continue overnight without stopping for
approval. Each line is a decision that would normally have been his: what was decided, where,
and how to undo it. Tracked in the "Review overnight decisions" issue.

| Decided | Where | To undo or change |
|---|---|---|
| Labelled #1 to #9 and #18 `ready`, from Matthew's overnight go-ahead | GitHub issues | Remove the label |
| Merged #17 (CI, agent rules, dependencies) without a line-by-line review by Matthew | PR #17 | Revert the merge commit in a PR |
| Turned on the `main` ruleset and CodeQL's default setup | GitHub settings | Settings, Rules; Settings, Advanced Security |
| Allowed 11 permissive licenses, and MPL-2.0 for three named packages | `licenses/policy.toml` | Remove the line; `make check` then names what fails |
| Read Python licenses with Python's own library instead of adding `pip-licenses` as #18 suggested. It needs no new dependency and gives the same data | `scripts/licenses.py` | Swap the reader function |
| The page, its notices and the SBOM's package names can be read without signing in. The source is public anyway | `Dockerfile` | Move the notices behind sign-in |
| Left the GHCR packages private: GitHub has no API to make them public. `o1` uses the `gh` login to pull | GitHub package settings | Make both packages public by hand |
| Sessions last 30 days, and five wrong passwords start a 30-second wait | `backend/src/personal_assistant/auth.py` | Change the constants |
| Every migration first copies `app.db` to `backups/before-migration-<version>-app.db`. These copies stay until deleted by hand | `backend/src/personal_assistant/database.py` | Delete old files from the data volume |
| Chat uses `qwen3.5:4b` with thinking turned off, for quick replies. `gemma4:12b` and `qwen3.8:27b` are also on `o1` | `PA_MODEL`; `backend/src/personal_assistant/agent.py` | Set `PA_MODEL` in the private env file |
| Closing the page or losing the connection stops the reply and saves what was written, instead of finishing it in the background | `backend/src/personal_assistant/replies.py` | Don't cancel in `ReplyResponse` |
| Removed the library's limit of 50 model requests per chat. The agent has no tools yet, so it can't loop. Decide on a limit per reply before tools arrive (M1b) | `backend/src/personal_assistant/replies.py` | Set `request_limit` |
| Added two runtime dependencies for Markdown: `react-markdown` 10.1.0 and `remark-gfm` 4.0.1 (both MIT) | `frontend/package.json` | Revert the PR for #5 |
| Generate the API types with a small script, because `openapi-typescript` doesn't support TypeScript 7 | `scripts/api_types.py` | Switch to that package when it does |
| Opening another chat reloads the page, so a reply still being written is stopped and saved as it is | `frontend/src/Chats.tsx` | Revisit with chat management in M2 |
| Shipped `use-composed-ref` (part of assistant-ui) with the standard MIT text: its author declares MIT but publishes no license file | `licenses/use-composed-ref.txt` | Replace the text if the author adds one |
| Merged #5 although its diff is over the 400-line limit in `AGENTS.md`. About half is browser tests and styles | PR for #5 | Review it, or raise the limit |
| The app makes the daily backup itself, at startup and then hourly if a day has passed, instead of a timer on `o1` | `backend/src/personal_assistant/backup.py` | Call the `create` command from a timer |
| Backups stay in the same Docker volume until a second machine is chosen, so losing the disk or the volume loses both | `docs/plan.md`, Data | Choose the machine |
| Staging started while the GHCR packages are still private, using `gh`'s sign-in for each pull. Its timer runs `scripts/deploy.sh` from `~/source/personal-assistant` | `scripts/deploy.sh` | Make the packages public; the script then needs no sign-in |
| Merged deployment, Compose and storage changes without Matthew's review, which `AGENTS.md` normally requires | PRs #25, #28 and the one for #7 | Revert a PR |
| Generated a random staging password. It is only in `~/.config/personal-assistant/staging-sign-in.env` on `o1` | `scripts/setup-environment.sh` | Run `python -m personal_assistant.auth` and replace the hash in `staging.env` |
| Releases are tagged by date, such as `v2026.12.30.1` | `scripts/deploy.sh` | Change `release` |
