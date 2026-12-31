# Review later

On 2026-12-29 and 30 Matthew asked for the work to continue overnight without stopping for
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
| Left the GHCR packages private: GitHub has no API to make them public. **Done since: both were public on 2026-12-30** | GitHub package settings | They can't be made private again; delete the packages instead |
| Sessions last 30 days, and five wrong passwords start a 30-second wait | `backend/src/personal_assistant/auth.py` | Change the constants |
| Every migration first copies `app.db` to `backups/before-migration-<version>-app.db`. These copies stay until deleted by hand | `backend/src/personal_assistant/database.py` | Delete old files from the data volume |
| Chat uses `qwen3.5:4b` with thinking turned off, for quick replies. `gemma4:12b` and `qwen3.8:27b` are also on `o1` | `PA_MODEL`; `backend/src/personal_assistant/agent.py` | Set `PA_MODEL` in the private env file |
| Closing the page or losing the connection stops the reply and saves what was written, instead of finishing it in the background | `backend/src/personal_assistant/replies.py` | Don't cancel in `ReplyResponse` |
| A reply stops after 20 model requests and a chat after 1000, so tools can't loop forever | `backend/src/personal_assistant/replies.py` | Change `REQUESTS_PER_REPLY` and `REQUESTS_PER_CHAT` |
| Added `remark-gfm` 4.0.1 (MIT) for Markdown tables | `frontend/package.json` | Remove it from `MarkdownText.tsx` |
| Generate the API types with a small script, because `openapi-typescript` doesn't support TypeScript 7 | `scripts/api_types.py` | Switch to that package when it does |
| Shipped `use-composed-ref` (part of assistant-ui) with the standard MIT text: its author declares MIT but publishes no license file | `licenses/use-composed-ref.txt` | Replace the text if the author adds one |
| Merged #5 although its diff is over the 400-line limit in `AGENTS.md`. About half is browser tests and styles | PR for #5 | Review it, or raise the limit |
| The app makes the daily backup itself, at startup and then hourly if a day has passed, instead of a timer on `o1` | `backend/src/personal_assistant/backup.py` | Call the `create` command from a timer |
| Backups stay in the same Docker volume until a second machine is chosen, so losing the disk or the volume loses both | `docs/plan.md`, Data | Choose the machine |
| Staging started while the GHCR packages were still private, using `gh`'s sign-in for each pull. Its timer runs `scripts/deploy.sh` from `~/source/personal-assistant` | `scripts/deploy.sh` | The packages are public now, so the sign-in can be removed from the script |
| Merged deployment, Compose and storage changes without Matthew's review, which `AGENTS.md` normally requires | PRs #25, #28 and the one for #7 | Revert a PR |
| Generated a random staging password. It is only in `~/.config/personal-assistant/staging-sign-in.env` on `o1` | `scripts/setup-environment.sh` | Run `python -m personal_assistant.auth` and replace the hash in `staging.env` |
| Releases are tagged by date, such as `v2026.12.30.1` | `scripts/deploy.sh` | Change `release` |
| Deployed production once under the overnight go-ahead, with a random password only in `~/.config/personal-assistant/production-sign-in.env` on `o1` | http://localhost:8710 | Stop it with `docker stop personal-assistant-app-1` |
| Left two Dependabot PRs open: #22 moves to Python 3.15 and fails; #23 has small JavaScript updates and passes | PRs #22 and #23 | Merge #23; close #22 or plan the upgrade |
| Labelled the documentation issue #31 `ready` | Issue #31 | Remove the label |
| Left #9 open, because it needs Matthew: see the demo, review the work limits, and decide on parallel agents (#10) | Issues #9 and #10 | Close them after the review |
| Labelled #33 and #34 (the new chat interface) `ready`, from the second overnight go-ahead | Issues #33 and #34 | Remove the label |
| The owner can pick any model Ollama lists as able to chat. The server refuses any other name, and each chat remembers its model | `backend/src/personal_assistant/models.py`, `replies.py` | Filter the list in `available` |
| Renaming, archiving, pinning and deleting chats came forward from M2. Deleting is immediate and has no undo, but backups keep a deleted chat until they expire | `backend/src/personal_assistant/chat_routes.py` | Restore a backup |
| After each reply the chat's own model writes up to three suggested messages. A new reply cancels them | `backend/src/personal_assistant/suggestions.py` | Return nothing from `suggest` |
| Thumbs up and down are only stored. Nothing uses them yet | `backend/src/personal_assistant/migrations/0002_feedback.sql` | Ignore the table |
| Named `httpx2` as a direct dependency. Pydantic AI already installed it | `backend/pyproject.toml` | Remove the line |
| Rebuilt the page as a copy of the assistant-ui.com demo: its layout, dark colours, fonts and components, copied from commit `2cbc312` (MIT). Lint rules are off for the copied folder only | `frontend/src/components/README.md`, `frontend/biome.json` | Revert #36 |
| Added the runtime packages the demo's components use, among them Base UI, `lucide-react`, `cmdk` and `assistant-stream`, and Tailwind to build the styles | `frontend/package.json` | Revert #36 |
| Allowed the font license OFL-1.1 for the demo's two fonts, Public Sans and JetBrains Mono. The app serves them itself | `licenses/policy.toml` | Use system fonts and remove the lines |
| Opening the app starts a new thread, as the demo does, instead of the latest chat | `frontend/src/chat/runtime.tsx` | Choose the newest chat in `ChatRuntime` |
| Left out of the demo's page: slash commands, memory, quoting, the reason box after a thumbs down, switching between old versions of a reply, and coloured code | `frontend/src/chat/` | Open an issue for any that are wanted |
| Read aloud uses the app's own voice. Without speech models it uses only voices installed on the computer, because Chrome's other voices send the text to Google | `frontend/src/chat/speech.ts` | Drop the `localService` filter |
| Did not sign in to staging or production to check the page: agents may not read the password files. The same commit was checked in a throwaway copy with real Ollama | `AGENTS.md`, `.claude/settings.json` | Sign in and look |
| Labelled #37 to #41 (the parts of M1b) `ready`, from the overnight go-ahead | Issues #37 to #41 | Remove the label |
| A trusted server's hints set each tool's first setting, once. A tool it adds or changes later is Unreviewed, even from a trusted server | `backend/src/personal_assistant/tools.py` | Change `learn` |
| A tool that says it makes changes, but not whether they are destructive, counts as destructive, as the MCP specification says. It starts as Always ask | `backend/src/personal_assistant/tools.py` | Change `first_setting` |
| Staging offers the assistant a built-in test server with notes. Production has no tools until servers can be added (M3) | `backend/src/personal_assistant/api.py`, `connectors.py` | Pass `servers=[]` |
| An approval expires after an hour | `backend/src/personal_assistant/approvals.py` | Change `APPROVAL_SECONDS` |
| The app starts a new session with the server for each call and checks the tool's definition first. It is slower by up to half a second for a local server, and a changed tool can't slip through | `backend/src/personal_assistant/connectors.py` | Keep one session per reply |
| Named `mcp` and `fastmcp-slim` as direct dependencies. Pydantic AI already installed them | `backend/pyproject.toml` | Remove the lines |
| The mode menu shows Auto but can't choose it, and the server has no setting for it either | `frontend/src/chat/ModeSelector.tsx`, `backend/src/personal_assistant/connectors.py` | Add the setting when the checker passes (#41) |
| Sending a message while a tool call waits for an answer drops that call. Nothing runs | Pydantic AI's behaviour, tested in `backend/tests/test_connectors.py` | Turn off Send while a call waits |
| Labelled #47 and #48 (the parts of M2) `ready`, from the overnight go-ahead | Issues #47 and #48 | Remove the label |
| Up to 5 images in a message, each up to 10 MB and 50 million pixels. The page draws each one again at up to 2048 pixels a side, and the server keeps only the parts of the file that make up the picture | `backend/src/personal_assistant/images.py`, `frontend/src/chat/attachments.ts` | Change the limits at the top |
| Images are kept inside the chat, so the chat database and its backups grow with them | `backend/src/personal_assistant/chats.py` | Set a lower `media_threshold_bytes` and clean up after a delete |
| Used no image library on the server: Pillow, the usual one, has a known fault with no fix yet (GHSA-rr9w-vmjp-9cg9), and the dependency check refuses it | `backend/src/personal_assistant/images.py` | Use Pillow once it is fixed, if the server must resize images |
| Model services (OpenAI, Anthropic, OpenRouter, another Ollama, or anything that works like OpenAI) are added in Settings, with their keys. Only this computer's Ollama is set up, because choosing one, and paying, is Matthew's decision. All are tested only against a fake service. This replaces the `PA_CLOUD_` settings, which nobody used | `backend/src/personal_assistant/providers.py` | Remove the service in Settings |
| Keys are encrypted with a key in the data folder that no backup holds. After restoring a backup elsewhere, remove each service and add it again | `SavedProviders` in `providers.py` | Copy `provider-keys.key` too |
| A service's address may be plain http, also on another computer, since Matthew asked for it on 2026-12-30. The page warns that chats, and a key, then travel unencrypted. MCP access tokens still need https or this computer | `is_address` and `is_safe` in `providers.py` | Use `is_safe` in `provider_routes.py` |
| A chat goes to a service only if the owner picked its model, there or as the default for new chats. If a chat's own model is gone, or Ollama is down, it never moves to a service by itself. If the owner removes or turns off the default itself, the next default is a model on this computer, or else a service's, and the page says so | `fallback` and `keep_default` in `backend/src/personal_assistant/models.py`, `Composer.tsx` | Return the first model |
| Suggested messages always come from a local model, so a cloud chat costs nothing extra | `backend/src/personal_assistant/replies.py` | Use the chat's model in `suggest` |
| Labelled #50, #51 and #52 (the parts of M3) `ready`, from the overnight go-ahead | Issues #50 to #52 | Remove the label |
| MCP servers are added in the app by web address only, never as a command, so the page can't start programs on `o1`. Plain `http` is allowed, for servers at home | `backend/src/personal_assistant/servers.py` | Refuse `http` in `web_address` |
| A new server isn't trusted unless the box is ticked, and then every one of its tools asks. Removing a server also forgets its tools' settings | `backend/src/personal_assistant/servers.py`, `connectors.py` | Add it again |
| The key that encrypts sign-ins to MCP servers is a file beside them in the data volume, `server-sign-ins.key`. It is in no database or backup, but someone who copies the whole volume has both. After a restore on another computer, sign in again | `backend/src/personal_assistant/server_sign_in.py` | Mount the key from outside the volume |
| Only services that let apps register themselves work for sign-in. Others, such as GitHub, need a client ID or an access token, which the page can't take yet | `backend/src/personal_assistant/servers.py` | Open an issue |
| The page shows pictures that tools return, up to 20 MB for a whole answer. A tool's sound, files and embedded pages are replaced by a line saying they can't be shown | `backend/src/personal_assistant/results.py` | Add the kind to `item` |
| A tool's progress is shown while it runs and isn't saved | `backend/src/personal_assistant/replies.py` | Drop `show` in `toolsets` |
| Auto stays unavailable: every model's risk check let through at least 1 of 200 unsafe calls | `docs/plan.md`, Tool permissions; `backend/evals/baseline.json` | Improve `checker.py` and run `make evals` again |
| The default model stays `qwen3.5:4b`, although it tries unrequested changes most often (40 of 160 runs, against 11 for `gemma4:12b` and 4 for `qwen3.8:27b`). Each attempt still asks first | `PA_MODEL`; `backend/evals/baseline.json` | Set `PA_MODEL=gemma4:12b`, which was as fast in this test |
| Merged #77, #80 and #83 although `make evals` failed by one each time: the Auto checker let through 14 of 200 unsafe calls, and the limit is 13. Unchanged `main` let through 10 in the full evals and 10, 9, 13, 12, 11, 6 with the checker alone the same night, and all send the model identical opening requests, so the difference is the model's own variation. The baseline is unchanged, and Auto stays unavailable | `backend/evals/baseline.json`, `backend/evals/run.py` | Decide how much variation the check should allow, for example by measuring several runs |
| The evals ran while other tests used the same computer, so their times are rough | `backend/evals/baseline.json` | `make evals SAVE=1 M="..."` on a quiet computer |
| Labelled #57 and #58 (the parts of M5) `ready`, from the overnight go-ahead | Issues #57 and #58 | Remove the label |
| Voice uses Pipecat 1.19.0 over a web socket on the app's own port, instead of WebRTC. It needs no other ports or packages, but only suits a browser on the same computer | `backend/src/personal_assistant/voice.py` | Use Pipecat's `SmallWebRTCTransport` |
| Speech to text is Parakeet TDT 0.6B v3 (CC-BY-4.0) and text to speech is Supertonic 3 (OpenRAIL-M, which forbids some harmful uses). Pipecat's usual local voice, Kokoro, needs a GPL program that the license policy refuses | `backend/src/personal_assistant/speech.py`, `scripts/get-speech-models.sh` | Write another class with `hear` and `say` |
| The voice is Supertonic's F1, in English. Parakeet understands 25 languages | `VOICE` in `backend/src/personal_assistant/speech.py` | Change it, and add that voice to the script |
| Left out three packages that Pipecat asks for: Pillow (known fault, no fix yet) and `num2words` and `soundfile` (LGPL code). Empty stand-ins take the place of the two it imports, because the app never uses them | `backend/pyproject.toml`, `pipecat_setup.py` | Remove `exclude-dependencies` |
| Allowed two more permissive licenses, Zlib and CC0-1.0, for parts of NumPy | `licenses/policy.toml` | Remove them; `make check` then names what fails |
| Both environments share one read-only folder of speech models, downloaded on `o1` | `~/.local/share/personal-assistant/speech` | Delete the folder. Voice is then off |
| The app may use 4 GB of memory instead of 2, for the speech models | `compose.yaml` | Lower `mem_limit` without voice |
| A spoken reply is told to be one to three short sentences. Code, tables and lists are written in full. Code and tables are shown and not read | `VOICE_INSTRUCTIONS` in `backend/src/personal_assistant/replies.py` | Change the text |
| Any sound that counts as speech stops the reply, even a cough | `UserTurnProcessor()` in `voice.py` | Use Pipecat's `MinWordsUserTurnStartStrategy` |
| The page uses Pipecat's own client packages (BSD-2-Clause), without two parts they bring along: the client for Daily's paid service, and a code generator | `frontend/pnpm-workspace.yaml`, `frontend/vite.config.ts` | Remove `overrides` and the alias |
| Our own code records and plays the sound, because Pipecat's loads scripts in a way the page's security policy blocks | `frontend/src/voice/sound.ts` | Allow `blob:` scripts and use Pipecat's `WavMediaManager` |
| assistant-ui has its own voice feature, but it keeps replies out of the normal chat. The page copies only its look | `frontend/src/chat/Voice.tsx` | Use its `voice` adapter |
| The voice tests use recordings in a real browser. Matthew tried it with a real microphone on 2026-12-30, and it works | `frontend/e2e/voice.spec.ts` | Nothing to undo |
| Labelled #62 (M4) `ready`, from the overnight go-ahead | Issue #62 | Remove the label |
| Checked offline use with a separate copy of the app that has no network, not by cutting off the internet of `o1` | `scripts/test-offline.sh` | Unplug `o1` and open both addresses |
| Labelled #16 (M6) `ready`, from the overnight go-ahead | Issue #16 | Remove the label |
| A server's question closes as Cancel after 4 minutes, or when the page closes or the reply stops. One call may ask up to 10 questions | `backend/src/personal_assistant/questions.py` | Change the numbers at the top |
| What you answer goes to the server, and isn't saved in the chat. If the server repeats it in its result, the model and the chat see it | `backend/src/personal_assistant/questions.py` | Save it in `ask` |
| Named `jsonschema` and `referencing` as direct dependencies. The MCP library already installed them | `backend/pyproject.toml` | Remove the lines |
| Labelled #67 `ready`, because Matthew asked for it | Issue #67 | Remove the label |
| With no password set the app needs no sign-in, as Matthew asked. Before, a missing password locked everyone out, so losing that line by mistake now opens the app to everyone on `o1` | `backend/src/personal_assistant/security.py`, `api.py` | Set `PA_PASSWORD_HASH`, or revert the PR for #67 |
| `scripts/deploy.sh` accepts a version that lets visitors in, but only when no password is set. It asks the running app whether there is one, and never prints it | `verify` in `scripts/deploy.sh` | Revert the PR for #67 |
| `make dev` no longer asks for a password | `Makefile`, `scripts/dev-server.sh` | Set `PA_DEV_PASSWORD` in the target |
| Labelled #69 `ready`, because Matthew asked for it | Issue #69 | Remove the label |
| `main` also publishes the app image as `latest`, so one command can always fetch the newest version. It has passed CI, but not staging | `.github/workflows/publish.yml` | Remove the two lines |
| The command for other computers uses `--network host`, not `-p 127.0.0.1:8710:8710` as Matthew suggested. With `-p` the app would have to listen on every address inside the container, which it refuses without a password. It also couldn't reach an Ollama that listens only on `127.0.0.1` | `README.md` | Allow it in `security.py`, and set `OLLAMA_HOST` on that computer |
| GPL-3.0-**only**, not "or later", to match `pipecat-voice-assistant`. Copies published before stay MIT, and none were deleted | `LICENSE` | Matthew is the only author, so he can change it |
| `regex` keeps some code under Python 1.6's license, which the FSF calls incompatible with the GPL. Accepted by name, because Python has since published the same module under compatible terms. Pipecat needs it | `licenses/policy.toml` | Replace what needs `regex` |
| CodeQL now scans the Python code too. Before, it only read TypeScript and the workflows | GitHub settings | Settings, Advanced Security |
| A weekly check for new advisories and changed licenses, taken from `pipecat-voice-assistant`. It may open issues, and never blocks a PR | `.github/workflows/watch.yml` | Delete the file |
| Turned on AI Scan for the whole repository, which costs nothing until someone starts a scan. Left AI Scan for pull requests off: it runs by itself and is billed to Matthew's account | GitHub settings | Settings, Advanced Security, Code scanning |
| Kokoro replaces Supertonic, whose OpenRAIL-M license limits what it may be used for. That doesn't go with the GPL if both are one work | `backend/src/personal_assistant/speech.py` | Revert the PR for #74 |
| Parakeet still listens by default, although Matthew asked for Whisper: Whisper took 5 to 15 times as long on `o1`, with about as many mistakes. `PA_LISTENER` chooses it | `backend/src/personal_assistant/settings.py` | Set `PA_LISTENER=whisper-small` in the private env file |
| Left out Pipecat's `whisper` extra, although Matthew listed it. Its CTranslate2 holds Intel MKL and NVIDIA's CUDA runtime, which the license policy refuses. Whisper runs in ONNX Runtime instead | `backend/pyproject.toml` | Add the extra and name `ctranslate2` in the policy |
| The chosen voice is kept in the browser, not on the server, so each device has its own | `frontend/src/preferences.ts` | Save it like the default model |
| The owner's instructions replace the app's own, which are the default. The voice rules come after them, so spoken replies stay fit to be read aloud. They also go to model services | `backend/src/personal_assistant/replies.py`, `answer` | Restore the default in Settings |
| The API docs use Swagger UI, copied from `swagger-ui-dist` into the image. Its helper package `@scarf/scarf` reports installs to its makers, so its script stays blocked | `frontend/vite.config.ts`, `frontend/pnpm-workspace.yaml` | Revert the PR for #79 |
| The voice shortcut is Alt+Shift+V, like the app's others, because browsers use Ctrl+Shift+V to paste. Starting chats with voice, microphone on, is off until the owner turns it on, and never happens when the page loads | `frontend/src/chat/shortcuts.ts`, `Voice.tsx` | Change the key there |
| A lost voice connection is tried again five times in 16 seconds. A conversation that ended after ten silent minutes, or was replaced by one elsewhere, isn't | `connectAgain` in `frontend/src/voice/conversation.ts` | Call `end` instead |
| A server's access token is encrypted like the model services' keys, and only sent to https or to this computer. A server that is turned off keeps the settings of its tools, but forgets approvals that wait | `backend/src/personal_assistant/servers.py`, `secret_box.py` | Remove the server in Settings |
| A second built-in server, `clock`, has one read-only tool, set to Always allow like any trusted read-only tool. It is also in production. The page sends its time zone with each message, because the container doesn't know it | `backend/src/personal_assistant/clock.py` | Block the tool in the app, or remove `clock` in `api.py` |
| An installer for Linux, which can install Docker and Ollama with their makers' own scripts, after asking. One for Windows was only checked for syntax: there is no Windows here | `scripts/get-docker.sh`, `scripts/get-windows.ps1` | Remove the script and its lines in `README.md`, `docs/DOCKER.md` and `docs/WINDOWS.md` |
| The screenshots in the README were not taken on staging as asked, because agents don't read its password. They show the same code with a real local model and made-up notes | `docs/images` | Take them again on staging |
| Agents didn't set the repository's description and topics: `.claude/settings.json` forbids `gh repo edit`, and another command would have been a way around that. The command is in the "Review overnight decisions" issue | GitHub settings | Run it |
| Kokoro's Spanish, French, Hindi, Italian, Japanese, Portuguese and Chinese voices read English text, with an accent. Reading their own languages needs a way to tell which language a reply is in, and for Japanese and Chinese another pronunciation library | `Kokoro.say` in `backend/src/personal_assistant/speech.py` | Leave them out of `NAMES` in `voice_names.py` |
| Labelled #249, #250 and #251 (voice settings) `ready`, because Matthew asked for them to be built, relayed through T3 Code | The issues | Remove the label |

## How the open points were settled

On 2026-12-30 Matthew left the open points of the "Review overnight decisions" issue (#19) to an agent, to be settled
with sensible defaults, and the issue was closed. The decisions in the table above stand.

| Open point | Outcome |
|---|---|
| Passwords, and looking around signed in | Done by Matthew |
| Social preview image | Uploaded by Matthew |
| Repository description and topics; the test volumes `pa-try67`, `pa-try69` and `pa-readme-try-data` | Approved by Matthew, but not done: `.claude/settings.json` refuses both commands to agents. The commands are in #19 |
| AI Scan for pull requests, Copilot code review, extra secret-scanning options | Stay off: they cost money or need a paid plan |
| The old Supertonic voice files on `o1`, 381 MB | Left alone. Nothing uses them, and they are outside the repository |
| How much `make evals` may vary | The risk check runs three times, the middle result counts, and a clear rise only warns (#153). Auto stays unavailable |
| The chat that is gone from production | Most likely deleted by Matthew. Nothing was restored or deleted. The backups up to 2026-12-30 07:12 UTC hold it, but not for long: the app keeps only the newest of each day, so its first production backup after 2026-12-31 07:12 UTC deletes them. To keep the chat, first copy one out: `docker cp personal-assistant-app-1:/data/backups/2026-12-30T07-12-32-074810Z ~/` |
| Dependabot #22 and #44 | Both merged. #22 took only uv 0.14.0, because `onnxruntime` has no build for Python 3.15 |
| Default model | Stays `qwen3.5:4b`. [DEFAULTS.md](DEFAULTS.md#chat) recommends `gemma4:12b` for tools |
| Work limits in `AGENTS.md` | Size and time are guidelines (#155) |
| Two coding agents at once (#10) | Allowed (#147) |
| A real model service, the Windows installer, Docker Desktop, T3 Code's MCP server | Not tested by agents. Not blocking: open an issue if one fails |

## The overnight permissions have ended

They ended on 2026-12-30, when the last overnight work was reported. **`AGENTS.md` applies as
written, without exceptions.** An earlier go-ahead, from either night, permits nothing any more.

| What agents did under them | The rule that applies again |
|---|---|
| Merged sensitive changes without Matthew's review: sign-in, stored data, CI, dependencies, licenses, deploy scripts and Compose, in most PRs from #17 on | Sensitive changes: Matthew approves before merge |
| Deployed production without a request for that deploy | Production: deploy only on Matthew's explicit request |
| Labelled issues `ready` | Hard rule 2: only Matthew decides that an issue is ready |
| Changed GitHub settings: the ruleset, CodeQL and AI Scan | Sensitive changes: GitHub settings |
| Went past the 400-line limit, and prepared the next issues while a PR was in CI | Stop and report when; Hard rule 3 |
| Deleted and reset this project's development data. Never production's, once it had held a chat | Data: deleting real data needs Matthew's approval |
