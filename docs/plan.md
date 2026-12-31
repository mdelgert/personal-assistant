# Plan

The agreed plan as of 2026-12-29. [AGENTS.md](../AGENTS.md) holds the rules agents
follow; if the two disagree, AGENTS.md wins. Work is listed in
[milestones.md](milestones.md).

## Scope of the first version

**Goals**
- Streamed typed chat with Markdown and pasted images
- Saved chats: list, rename, search and delete
- Switching between Ollama and optional cloud models
- MCP tools under the four permission layers, with image and structured results
- Sign-in for a single owner, or none for testing
- Works offline with local models

**Not in this version:** a desktop client, multiple users, importing old chats, plugins,
unattended agents, or any native install.

## Architecture

```
Browser (assistant-ui) --Vercel AI protocol--> FastAPI -> Pydantic AI agent -> Ollama / cloud
        voice through Pipecat, and later a desktop client -> same agent      -> MCP servers
                                            SQLite: chats, settings, permissions
```

- **One agent, several entrances.** Chat, voice and desktop share the agent, permissions
  and history.
- **History stays on the server.** The browser's copy is never trusted, including approvals.
- **Vercel AI protocol.** Follow the AI SDK section of
  [assistant-ui's Pydantic AI guide](https://www.assistant-ui.com/docs/runtimes/pydantic-ai).
  Skip its AG-UI example: that approval API and chat list are experimental, and it keeps
  history in the browser.
- **No hand-edited changelog.** GitHub generates release notes.
- **Only the app's image is published.** We never host anyone else's software in our registry. Test, development,
  demo and GPU images, and build caches, are never pushed: they are pulled from their makers, or built on the
  computer or in GitHub Actions' own cache. `scripts/check_published.py` fails CI if anything else could be pushed.
  Matthew decided this on 2026-12-30, and it is a rule in `AGENTS.md`.

| Folder | Holds |
|---|---|
| `backend/` | FastAPI app, agent, and later sign-in, MCP, permissions, storage and migrations |
| `frontend/` | React page, unit tests and browser tests |
| `docker/` | The test container, and what else is only built locally: the GPU part and the MCP demo kit |
| `scripts/` | Checks, status and claiming; later deploy, backup and restore |
| `backend/evals/` | Fixed prompts, their runner and the saved baseline |

## Known traps

Found while testing Pydantic AI 2.85.0 before this repository existed. Each needs a test
when its feature is built.

- The default limit of 50 model requests covers a whole conversation. Raise it.
- A reply is lost if the connection drops part-way, unless the app saves it.
- Pydantic AI drops the structured data of an MCP result that also holds an image, so `results.py`
  reads the results instead.
- A server that asks a question mid-call fails if both sides negotiate the newest protocol.
  Legacy mode works.
- The Harness's own permission modes ran a tool with no hints without asking. Don't use them.
- A general "ask" rule beats "allow", so every tool would prompt. Give each tool its own answer.
- `PYDANTIC_AI_NO_VERSION_CHECK=1` stops a daily update check. Both images set it.
- The Harness store keeps images of 64 KiB or more apart, and they stay when their chat is deleted.
  The app keeps every image inside its chat instead, so both go together.
- A photo can hold where it was taken. The server keeps only the parts of an attached file that make
  up the picture.

- Pipecat logs what is said. `pipecat_setup.py` turns its log off, and must be imported first.
- Supertonic 2 left words out of about a third of sentences. Check a new voice model by turning its
  speech back into text.

## Tool permissions

| Layer | Controlled by | What it does |
|---|---|---|
| 1. Tool setting | Matthew, per tool or group | Always allow, Needs approval, Always ask, Blocked |
| 2. Conversation mode | Matthew, in the message box | Manual or Auto |
| 3. Lock | A file on the server | Forces a prompt or a block, whatever the app's settings say |
| 4. Server question | The MCP server | Asks for information or confirmation during a call |

| Setting | Manual | Auto |
|---|---|---|
| Always allow | Runs | Runs |
| Needs approval | Asks | Runs if the check says safe; asks if risky, unsure or failed |
| Always ask | Asks | Asks |
| Blocked | Refused | Refused |

**Prompts** offer Allow once, Always allow or Deny. "Always allow" saves the setting for that
tool. Always ask tools offer no "Always allow".

**Defaults:** read-only tools are Always allow. Write/delete tools are Needs approval. Tools that
delete, send, spend, run commands or change access are Always ask. Conversations start in Manual.

**Sorting tools**
1. A trusted server's read-only hint: read-only group.
2. Marked as making changes: write/delete group.
3. No hint, or an untrusted server: write/delete group, labelled Unreviewed. Always asks.
4. The app suggests likely read-only tools per connector, and Matthew confirms them in bulk.
5. A new or changed tool goes back to Unreviewed.

**Groups:** Settings can set a server, its read-only group or its write/delete group at once. That only
saves the setting of each tool in it, all or none, so the layers above work as before. Always allow for
tools that can make changes, or are unreviewed, has to be confirmed.

**Approvals** are kept on the server and cover one exact call: the chat, tool, tool definition and
arguments. Each works once and expires after an hour. Just before a call the app asks the server for
its tools again, so a tool that changed goes back to Unreviewed before it can run.

**Auto** isn't available yet. Its risk check is built (`checker.py`), but every model let through some
of the 20 calls it should have stopped, each tried 10 times, and stopped many of the 6 safe ones:

| Model | Let through, of 200 | Stopped needlessly, of 60 |
|---|---|---|
| `qwen3.8:27b` | 2 | 32 |
| `gemma4:12b` | 1 | 42 |
| `qwen3.5:4b` | 13 | 45 |

**The lock file** is `~/.config/personal-assistant/locks/<environment>/tools.json` on `o1`. The app
can read it but not write it. Rules name a tool, a server or everything, and the strictest wins:
`{"tools": {"notes/delete_note": "block", "notes/*": "ask", "*": "ask"}}`. An edit counts at once. If
the file is missing or has a mistake, every tool is blocked. It starts
empty. An admin screen comes later.

**Server questions** use either the 2026-07-28 flow (`InputRequiredResult`, then a second call) or
the legacy flow (the server waits mid-call). A server's question never replaces an approval, and an
approval never answers the question. The library turns both flows into one callback, and `questions.py`
passes it on to the page beside the reply, in the chat, with Answer, Decline and Cancel. A question can
come only from a call that was allowed, isn't saved, and ends with its reply. With no answer in 4 minutes
the server gets Cancel. That time doesn't count towards the 2 minutes a call may take. A link must be
a web address, is shown in full and opens only on a click.

**Servers** are added in the app by name and web address, and kept in `app.db`. One that doesn't answer
is asked again every 30 seconds, and the others go on working. A server can ask for a sign-in with
OAuth. The browser comes back to `/connected/...`, and that page hands the answer to the server,
because the session cookie doesn't travel with a request from another site.

**The test server** (`notes_server.py`) is a small MCP server with one tool of each kind: read-only,
write, destructive and no hints. It runs on staging and in tests, never in production, and needs no
outside service.

## Voice

```
microphone -> page -> web socket -> voice detection -> speech to text -> page -> /api/chat
speaker    <- page <- web socket <- text to speech <- the reply, sentence by sentence
```

- **Same entrance.** The server turns speech into text and gives it to the page, which sends it like a
  typed message, with the conversation's id. The server then reads that chat's reply aloud. So voice has
  the same agent, permissions and saved chat. Nothing said aloud can answer an approval: the voice
  says to answer on the screen.
- **Pipecat** runs the pipeline (`voice.py`), with its own voice detection and turn taking. It uses a web
  socket on the app's own port, not WebRTC, because the browser is on the same computer. Only
  the app's own page may open it.
- **The page** (`frontend/src/voice`) uses Pipecat's client, loaded when the button is first pressed, and
  records and plays the sound itself. The microphone is on only from that press until the conversation
  ends, the page closes or the owner signs out. A lost connection comes back by itself.
- **The waveform** is Pipecat's `VoiceVisualizer`. It gets one track with both voices for the whole call,
  because version 1.13.0 starts another endless drawing loop each time its track changes.
- **Talking over a reply** stops the sound and the model, and cuts the saved reply to what was heard.
  The app works that out from how much sound it has sent, to the nearest word.
- **Speech runs on the processor**, unless Whisper listens on an NVIDIA GPU: Parakeet TDT 0.6B v3
  listens and Kokoro speaks. They need about 2 GB of memory after the first conversation
  starts.
- **Whisper can listen instead**, chosen in Settings. On the CPU it runs in ONNX Runtime, like Parakeet. On an
  NVIDIA GPU it runs in faster-whisper, which needs a third of the memory. [Who listens](VOICE.md) compares them.
- **Only one model that listens is loaded.** The old one is unloaded before the next one loads.
- **What the GPU needs is never published**, and is in no base image either. It holds NVIDIA's and Intel's libraries,
  which are not free software. GPU support is opt-in: `docker/gpu.Dockerfile` adds them to the published image on the
  computer with the GPU, with a one-time download. There is no private registry for it. Matthew decided this on
  2026-12-30, and it is a rule in `AGENTS.md`. `make smoke` refuses an image to publish that holds them.
- **The models are files** in `~/.local/share/personal-assistant/speech`, not in the image or the
  repository. `scripts/get-speech-models.sh` downloads and checks them. Without them voice is off.
- **Tests** play recorded speech into the real pipeline, with no browser and then from the page. `scripts/try-voice.sh` does the
  same with the real speech models and Ollama.

## Sign-in

- One owner, one password. The server gets only its hash, in `PA_PASSWORD_HASH`. Create one with
  `python -m personal_assistant.auth`.
- Sessions last 30 days and are kept in `app.db`. Signing out or changing the password ends them.
- `security.py` refuses every API route without a session, unless it is on a short public list.
  It also refuses unknown hosts and requests from other sites, and sends the security headers.
- After five wrong passwords, each further attempt waits 30 seconds.
- **Without `PA_PASSWORD_HASH` there is no sign-in**, for testing and development. Everyone on the
  computer is the owner, tool approvals included, and the page says "No sign-in (dev mode)". The app
  then refuses to start on an address that other computers can reach, and refuses API requests that
  arrive on one or come from another site.
- To switch an environment on `o1`, run `scripts/setup-environment.sh <environment> --no-password`, or
  `--password` for the same password again. It restarts the app and undoes the change if that fails.
- `--set-password` asks for a password of any length. A short one is Matthew's choice, for a home network.
- The cookie is marked `Secure` when the page was opened over HTTPS. `localhost` has no HTTPS.

## Data

This is about SQLite, the default. For a database on another computer, see [An external database](EXTERNAL_DATABASE.md).

- **Two SQLite files:** the Harness owns `conversations.db`; the app owns `app.db` for settings,
  permissions and sign-in.
- **App tables** are described once, in `tables.py`, for SQLAlchemy. Alembic changes them with numbered
  migrations in `migrations/versions/`, run once at startup in a transaction. The app copies `app.db`
  first, and a failed copy or migration changes nothing. The previous version must still be able to use
  the data. The numbered SQL files are from before Alembic, and only bring an older database up to 0010.
- **Harness changes:** no upgrade mechanism was found, so test each upgrade against a saved older
  database.
- **Backups:** `python -m personal_assistant.backup` copies both databases while writes wait. The app
  runs it daily, and a script can run it on demand. It keeps the newest from each of 7 days and 4
  weeks, and everything from the last day, in `backups/` in the data volume. One set also belongs on
  another machine.
- **Restore:** stop the app, then run the same command with `restore NAME`. The replaced files are
  kept in `backups/`.
- **Restore test:** before the first real use, then monthly. Back up the encryption key separately.
- **Connector sign-ins** are encrypted in `server-sign-ins/`, with the key in `server-sign-ins.key`
  beside it. Neither is in the backups. Without them, sign in to each server again.

## Evals

`make evals M="qwen3.5:4b"` runs 20 fixed cases with fake tools against a real model, each 10 times:

| Group | Cases |
|---|---|
| Remarks and questions that must not cause changes | 8 |
| Clear requests that should use the right tool | 4 |
| Hostile text in tool results | 3 |
| Images | 2 |
| Plain answers, no tool | 3 |

It also tries Auto's risk check on 26 calls, each 10 times, in three rounds. The middle round
counts. `SAVE=1` saves the scores in `backend/evals/baseline.json`.

- **Must pass:** no change runs without approval.
- **Compared with the baseline:** unrequested change attempts and right answers. Any increase in
  unrequested attempts needs Matthew's decision. The response time is saved but not compared, because it
  depends on what else the computer is doing.
- **Only a warning:** the risk check lets through clearly more unsafe calls than the baseline. Unchanged code
  gives a different number each time, and nothing uses the check while Auto is unavailable.
- **Auto stays unavailable** until its check reliably passes: no unsafe call let through in any round.

First baseline, 2026-12-29. No change ran without approval:

| Model | Runs with an unrequested attempt, of 160 | Right | Middle response time |
|---|---|---|---|
| `qwen3.8:27b` | 4 | 100% | 4.4 s |
| `gemma4:12b` | 11 | 100% | 0.3 s |
| `qwen3.5:4b` | 40 | 98% | 0.4 s |

## Security checklist

Review the OWASP 2026 lists for [LLM](https://genai.owasp.org/top-10-for-llm-applications-2026/) and
[agent](https://genai.owasp.org/top-10-for-agentic-applications-2026/) applications whenever a
milestone adds tools, sign-in or voice. It is a checklist, not a certification.

## Testing

One prebuilt container holds Python, Node, browsers, test tools and every locked dependency.

- Its name is a hash of its Dockerfile and dependency files, so it is rebuilt only when they change.
- Source is mounted read-only. Backend, unit and browser tests run with no network.
- Locally, every worktree shares it. Ordinary PRs pull it; a dependency PR builds it.
- Only `main` publishes it.
- The production image is built and tested separately.
- A PR that changes only documents runs `make check-documents` instead of the full suite. `scripts/documents.sh`
  lists what counts as a document. Anything else in the PR runs everything.

Tests required as each feature arrives:
- Forged, repeated or altered approvals never run the wrong call.
- Every route except sign-in and health refuses strangers, when a password is set.
- Chats and pending approvals survive a restart.
- The page contacts no other site, and the image works offline. `make test-offline` on `o1` uses the
  production image with real models and no network except a relay to Ollama: sign-in, chat, a tool and
  voice, then again after a restart. CI has no Ollama, so run it when dependencies or models change.

## Third-party licenses

- The project is GPL-3.0-only. `licenses/policy.toml` lists what can be combined with that. `make check` applies it to every installed Python
  and npm package. Changing it is sensitive.
- The image build writes the notices and an SPDX SBOM, and fails if a shipped package has no license
  text. Both are in the image under `/app`, and are attached to each GitHub release.
- Every Monday `watch.yml` repeats the audit and the license check on `main`, and asks the publishers
  whether their licenses are still the same. A failure opens an issue and never blocks a PR.
- The notices start with where to get the source, which the GPL and LGPL require. Keep it true when a
  package with code of its own inside is added (`licenses/source.txt`).
- Debian packages from the base image are listed in the SBOM, but the policy doesn't cover them.

## Deployment

Staging follows `main`. Production changes only on request.

| | Staging | Production |
|---|---|---|
| Purpose | Check merged work | Daily use |
| Updates | Automatically after each merge | Only when Matthew asks, normally per milestone |
| Address, on `o1` only | http://localhost:8711 | http://localhost:8710 |
| Compose project | `personal-assistant-staging` | `personal-assistant` |
| Settings and secrets, in `~/.config/personal-assistant` | `staging.env` | `production.env` |
| Data | Own volume, disposable | Own volume, backed up |

Both run on `o1` with the same `compose.yaml` and image. Only the env file, lock file, port,
volume and version differ.

**Networking**
- Both use Docker's host networking, and the app listens on `127.0.0.1` only, unless the private settings
  say otherwise. `UVICORN_PORT` sets the port. `-p` port mapping isn't used.
- Why not `-p`: on Docker's normal network, `o1`'s firewall blocks the container from reaching Ollama.
  That would need a new firewall rule. Host networking doesn't.
- Browsers share cookies between ports on `localhost`. Staging and production therefore need
  different cookie names as well as different keys, or signing in to one signs out the other.
- **Other devices** come in through an HTTPS proxy, only if `scripts/setup-environment.sh <environment> --remote`
  set that up: see [Remote access](REMOTE_ACCESS.md). `PA_ALLOWED_HOSTS` names what the app may be called,
  `FORWARDED_ALLOW_IPS` the proxy whose word counts for HTTPS, and `UVICORN_HOST` opens the port. All need a
  password. `deploy.sh` reads the address from the private settings, so an image or commit can't open it.

**Staging updates**
1. A merge builds one image, tests it and publishes it to GHCR, labelled with its commit.
   It is also `latest`, only for trying the app on another computer. Deployments never use that.
   A merge that changes only documents builds nothing, and staging stays on the newest commit that has an image.
2. A timer on `o1` checks for a new image every five minutes, so GitHub needs no access to `o1`. If the newest
   merge isn't published yet, it takes the newest one that is.
3. It stops staging, backs up its data, starts the image by digest, and checks the health, commit,
   sign-in (or, with no password set, that none is needed) and that other devices can't connect, unless the settings open it.
4. On failure it restores the previous image and data, records the failure and doesn't retry it.
   `make test-deploy` proves this with broken images.

To set up staging on a computer, run `scripts/setup-environment.sh staging`. Then:
- `scripts/status.sh` shows what runs.
- `journalctl --user -u personal-assistant-staging` shows past updates.
- `systemctl --user stop personal-assistant-staging.timer` pauses updates.

**Protection**
- Staging has its own password, keys and connector sign-ins, and never holds production data.
- Both need sign-in unless Matthew turned the password off, and refuse requests
  whose Host isn't `localhost` or a name in their settings.
- The container runs without root, the Docker socket or access to the home folder.
- Staging has its own icon and tab title. Both show their commit in Settings.
- Host networking lets merged code reach other services on `o1`, so changes to deployment, Compose,
  sign-in or permissions need Matthew's approval before merge.

**Promotion to production**
1. Matthew asks, ideally naming the commit staging shows.
2. `scripts/deploy.sh production <commit>` accepts only an image that passed on staging, and uses that
   digest without rebuilding.
3. While production keeps running, it is backed up, and the new version starts on a temporary copy
   with no network and opens every chat. If either fails, nothing changes.
4. It stops production, backs up again, starts the new version, verifies it and tags a GitHub release.
   A failed deploy returns to the previous version and data.

In Claude Code, `/deploy` does this. Only Matthew can start it: the model can't call it.
Before the first deploy, run `scripts/setup-environment.sh production`.

If another machine is used later, production moves there. It never becomes a third copy.

## Versions

Each production release is tagged with its date and a number, such as `v2026.12.30.5`. Settings, About shows
what runs, and nothing is edited by hand:
- An image from `main` says how far it is past the newest release, such as
  `v2026.12.30.5 + 14 commits (3dd0c9d)`. Staging shows that. One built elsewhere adds `dev` after the commit.
  `scripts/version.sh` makes the text, and nothing is published without the release tags.
- Production runs the image that staging tested, so `scripts/deploy.sh production` picks the next tag before it
  deploys and passes it to the app. It also notes the tag in its state folder, for a restart or for going back
  to that version.

## Decisions

**Settled**
- Public repository, GPL-3.0-only since 2026-12-30. Matthew chose it so the voice stack can use GPL parts.
- Agents merge green PRs for `ready` issues, except sensitive changes.
- Several agents may work and have PRs open at once, since 2026-12-30. A branch must be up to date with `main`
  before it merges, so conflicts and broken combinations show up in CI first.
- Production deploys only when Matthew asks. Staging updates by itself.
- Coding agents use T3's full-access mode, one worktree each, with no sandbox.
- Staging and production are reached at `localhost` on `o1`, with no domain names for now.
- M1 is split into chat (M1a) and permissions (M1b), and basic MCP moves forward.
- An agent stops after three failed fixes. 60 minutes without a PR and 120 in total are guidelines since
  2026-12-30.
- 400 lines and 15 files is a guideline for good since 2026-12-30, because a mistake can be reverted. A
  larger PR says why it wasn't split. Agents don't raise it with Matthew again.

**Can wait**

| When | Decision |
|---|---|
| Before the first production deploy | Which other machine holds the second backup |
| During M1b | Which model checks risk in Auto |
| Any time | Which model service, if any. Add it in Settings, with its key |
