---
name: deploy
description: Deploy a commit that passed on staging to production. Only Matthew can start this.
disable-model-invocation: true
argument-hint: "[commit]"
---

Deploy to production on `o1`. Follow Environments in `AGENTS.md`.

1. Run `scripts/status.sh`. If Matthew named no commit in `$ARGUMENTS`, use the one on staging.
2. Show the commit and the list waiting for production, and ask Matthew to confirm. Skip this only
   if he named the commit.
3. Run `scripts/deploy.sh production <commit>` once. Never build, change the script or work around
   a refusal.
4. Report the result, the release tag and `scripts/status.sh`. If it failed, say which version runs
   now and stop.
