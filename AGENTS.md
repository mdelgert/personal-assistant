# Working on personal-assistant

Matthew's instructions for a task win over this file. This repository is public.
The plan is in `docs/plan.md`; milestones are in `docs/milestones.md`.

## Hard rules
1. All coding requests go through Dev Bot, which never writes code. Only Dev Bot
   starts an implementation thread. Any other thread: send it there and stop.
2. No code without an open issue labelled `ready`. Only Matthew decides that an
   issue is ready; never add the label without his explicit say-so.
3. Each implementation has its own issue, branch, worktree and PR. Several may be open at once.
4. Never weaken a check, ruleset, permission or test to get a pass.
5. Never commit, print or paste secrets, personal data, chats, .env or logs.
6. Never touch pipecat-voice-assistant or its deployments.

## Implementation
1. Run `scripts/status.sh`. If another open PR or claimed issue changes the same files, say so and
   agree on an order first.
2. Claim the issue with `scripts/claim.sh <number>`, which creates
   `issue/<number>` on GitHub from `main`. If it exists, stop. Work on that
   branch in your own worktree.
3. Make the smallest change that meets the acceptance test. Aim for at most 400 lines and
   15 files, without lockfiles and generated files. A larger PR may merge when CI is green:
   say in its description why it wasn't split. The size is only ever a guideline: never stop
   for it or ask Matthew about it.
4. Test as described below. Open one PR with `Closes #<number>`, and keep using
   it for every fix.
5. Unless the change is sensitive, turn on auto-merge: `gh pr merge <number> --auto --squash`. It merges
   when `ci` is green and the branch is up to date with `main`.
6. When another PR merges first, yours falls behind, and auto-merge doesn't update it. Run
   `gh pr update-branch <number>`, or merge `main` in your worktree if there are conflicts, and let CI run
   again. Never force-push.
7. After the merge, remove the worktree and branch. Confirm the merge by PR state, because git cannot
   recognise a squashed branch as merged.

## Sensitive changes: Matthew approves before merge
Sign-in, permissions, secrets, GitHub settings, CI,
agent rules or settings, deployment and Compose, new runtime dependencies,
major upgrades.

## Coding agents
- Threads run in T3's full-access mode. Each coding task uses its own worktree.
- Stay inside that worktree, except for the documented scripts.
- Planner and reviewer agents are read-only.
- Do not weaken or work around the deny rules in `.claude/settings.json`.
- Several may work in parallel, each on its own issue. Matthew decided this on 2026-12-30.

## Helpers
Up to three planners or reviewers at once, using the read-only agents in
`.claude/agents`. They return text only. An implementer may use one reviewer.
Give it the issue and the diff, not your conclusion.

## Tests
Tests run in the prebuilt test container. Do not install test tools on the host.
- While developing, run only what covers your change:
  `make test-backend T=tests/test_app.py`
  `make test-frontend T=src/App`
  `make test-e2e T=smoke`
- Before pushing, run `make check` once.
- Before merge, the full suite must pass in CI: `make check`, all browser tests,
  the production image test and the dependency audit. A PR that changes only documents runs
  `make check-documents` instead; `scripts/documents.sh` lists what counts.
- Run `make evals` if a model, instructions, tool description, permission rule
  or agent library changed.
- A bug fix needs a test that fails without it. Add tests for realistic failures,
  not to raise a count. Never retry a flaky test into passing: fix it or report it.
- Report the command and its result, not just "tests pass".

## Test container
- Its name comes from the test Dockerfile and the dependency files. Use the Make
  targets; they reuse or build it as needed.
- Do not add downloads to a test run. Add the dependency to the image instead.
- It contains no secrets, deployed data or proprietary software. It is never published.

## Dependencies
- Exact versions only. No `>=`, `^`, `~`, `*` or `latest`.
- Change a dependency and its lockfile together: edit the version, then `make lock`.
  Never edit a lockfile by hand. Install with `--locked` or `--frozen-lockfile`.
- Pin images by version and digest, and Actions by full commit.
- Upgrades get their own issue and PR, never mixed with a feature.
- pydantic-ai and its Harness upgrade together.

## Published images
Matthew decided this on 2026-12-30. Don't make or suggest exceptions.
- We never host anyone else's software in our registry. The only thing ever pushed to a registry is the
  app's own image, `ghcr.io/mdelgert/personal-assistant`, and only by the `app` job of `publish.yml`.
- Test, development, demo and GPU images are never pushed, and neither are build caches, not even to a
  private registry. They are pulled from their makers, or built on the computer or in GitHub Actions' own cache.
- `scripts/check_published.py`, part of `make check`, enforces this. Never loosen it.
- Base images and published images never include NVIDIA's or Intel's proprietary libraries, such as
  CUDA, cuDNN, cuBLAS or MKL. This includes the test image, and libraries hidden inside another package.
- GPU support is opt-in. What it needs is built or pulled on the user's own computer; a one-time
  download is fine.

## Tool permissions
Four layers. Code enforces them; prompt wording is never the safeguard.
1. Tool setting: Always allow, Needs approval, Always ask or Blocked.
2. Conversation mode: Manual asks for Needs approval tools. Auto runs them only
   if the risk check says safe; risky, unsure or failed checks ask.
3. Server lock file: can force a prompt or a block over any app setting.
   The app and the model can never write to it.
4. MCP server questions: added on top. They never replace layers 1-3.

Rules
- Strictest wins: Blocked, then lock, then Always ask, then mode.
- Defaults: read-only tools Always allow; write/delete tools Needs approval;
  deleting, sending, spending, running commands and changing access Always ask.
  New conversations start in Manual.
- Prompts offer Allow once, Always allow or Deny. For Always ask tools they offer
  only Allow once or Deny; loosening those tools happens in Settings.
- A tool is read-only only if Matthew confirmed it or trusts its server's hints.
  No hint means write/delete and Unreviewed. Unreviewed tools ask in every mode.
- A new or changed tool definition returns the tool to Unreviewed.
- Give every tool an explicit decision from saved settings. Do not rely on
  Harness modes or a catch-all ask rule.
- Approvals cover one exact call, are checked against server-side history, and
  expire. Only the signed-in owner can approve or change settings.
- Any permission change needs the full settings-and-modes test grid, and
  Matthew's approval before merge.
- Auto stays unavailable until its checker passes `make evals`.

## Data
- Staging and production on `o1` are test boxes with demo data. Never hold back a release or change
  because it alters storage or could lose that data. Matthew decided this on 2026-12-30.
- Still write a proper migration where it's cheap. If data will be reset, say so in the PR.
- This is no reason to delete data or volumes by hand: that still needs Matthew's approval.
- Back up before every deploy and migration. If the backup fails, stop.
- Migrations are numbered, run once at startup, and never edited after merge.

## Environments
There are exactly two, both on `o1`. Never add another without Matthew.
- Staging, http://localhost:8711, follows `main` automatically. Its data is disposable.
- Production, http://localhost:8710, changes only when Matthew asks for that deploy.
Both listen on 127.0.0.1 only, unless Matthew has opened one to his reverse proxy with
`scripts/setup-environment.sh <environment> --remote`: see `docs/REMOTE_ACCESS.md`. Whether they need a password is Matthew's choice, made with
`scripts/setup-environment.sh`; never turn it off or on for him. Never open them to the network,
or add a proxy or hostname, unless Matthew asks.
They normally run different commits. Do not try to match them.
`make dev` is a throwaway run in a worktree, not an environment. Never point it
at deployed data.

Staging
- Never deploy a branch or local build to it. Merge, then let the timer update it.
- After a merge, confirm staging runs your commit, or a newer one that contains it, and passes its checks.
  A merge of only documents publishes no image, so staging stays as it is.
  If the update failed, fix that before starting other work.
- Use test accounts or read-only connectors. Never copy production data or
  secrets into it.

Production
- Deploy only on Matthew's explicit request. A merge, a finished milestone or
  an earlier request is not permission. One request covers one deploy.
- Use only `scripts/deploy.sh production <commit>`, with a commit that passed on
  staging. Never rebuild for production.
- If Matthew did not name a commit, confirm it and list the changes first.
- Stop if the backup or migration test fails. Never bypass the script.
- Restore production data only with Matthew's approval: newer data is lost.
- Never read or print `production.env`, delete a volume or run `down -v`.

## Stop and report when
- the same problem survives three fixes;
- the work goes beyond the issue: propose a new issue instead;
- a secret or a control is at risk, or data anywhere but on `o1`.
Do not start another agent, branch or PR to get around a stop.

Time is a guideline, not a stop: after 60 minutes without a PR, or 120 in total, check whether the
work is still on track, and say in the report that it took longer.

## Done
A task is done when it is merged and staging runs it and passes its checks.
Report the PR, commit, staging result, test results and anything not verified.
Say "not in production" unless Matthew asked for that deploy and it passed.

## Status report
Issue | state | branch@commit | PR | test commands and results |
staging | production | not verified | blocker | next step

## Changing this file
Its own issue and PR, never mixed with code.
