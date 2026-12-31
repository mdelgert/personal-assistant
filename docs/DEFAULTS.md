# Where the defaults are

Every default in the app: its value, the file and line that sets it, and how to change it. Lines are as of
2026-12-30, so search for the name if one has moved. To see what they do, try the
[voice test guide](VOICE-TESTS.md).

**Kept in** says where your own choice goes: **SQLite** is the app's database, the same in every browser and in the
backups. **This browser** stays on one device. **Env file** is `~/.config/personal-assistant/<environment>.env`,
or `-e` with `docker run`. **Code** needs a change to the app.

## Where each kind should live

**Recommendation: leave them where they are.** Being hard-coded is right for nearly all of these. It isn't a shortcut:
a default in the code is reviewed, tested, and improved by an update. The question is only which ones also need a
place for your own choice.

| Kind | Best place | Why | Today |
|---|---|---|---|
| Default instructions, starters | Code, with your version in Settings | An update can improve the default, and yours stays | Right |
| Rules and prompts the app itself relies on: voice, follow-ups, safety check | Code | Each is tuned together with the code and tests around it, and a bad edit breaks a feature | Right |
| Default model, who listens, GPU or CPU | Settings, with an env var for the first choice | You change it by trying, without a restart. The installer needs a way to set the first one | Right |
| Voice, Start in voice mode | Settings, kept in the browser | A phone and a desktop may differ | Right |
| What each tool may do | Settings, kept in the database | It changes often, tool by tool | Right |
| Tool rules nobody may loosen in the app | Config file | The app can read it but never write it, which is its whole point | Right: `tools.json` |
| Addresses, ports, folders | Env var | They differ between computers, and are needed before the database opens | Right |
| Password hash | Env var, in a private file | It must not be in the code or in a backup of the database | Right |
| Limits: file sizes, requests, timeouts, lengths | Code | They protect memory and depend on each other. Nobody tunes them to taste | Right |
| Speech detection | Settings, with the defaults written out in the code | It depends on the room and the microphone | Right |
| The end of a turn | Code, written out | Today it is Pipecat's, so an update could change it unnoticed | Works, but not written down |

**No general config file.** One owner with a Settings screen would only get a second place to look, and a question of
which one wins. **No prompts in env files:** several lines are awkward there, nobody reviews them, and a copy of the
default would stop later improvements from arriving.

## All defaults

### What the assistant is told

| Setting | Default | Where | Change it in | Kept in |
|---|---|---|---|---|
| Default instructions | Helpful and concise, says when it doesn't know, rules for tools | [`agent.py:10`](../backend/src/personal_assistant/agent.py#L10) | Settings, Instructions | SQLite, `preferences`. Never saved while it is the default |
| Longest instructions | 6000 characters | [`instruction_routes.py:15`](../backend/src/personal_assistant/instruction_routes.py#L15) | Code only | Code |
| Voice rules, added last in a call | One to three short, spoken sentences. Code, tables and lists asked for are written in full | [`replies.py:41`](../backend/src/personal_assistant/replies.py#L41) | Code only | Code |
| Follow-up suggestions, the prompt | Suggest what the owner may send next | [`suggestions.py:12`](../backend/src/personal_assistant/suggestions.py#L12) | Code only | Code |
| Follow-up suggestions, how many | 3, each up to 80 characters, within 20 s | [`suggestions.py:20`](../backend/src/personal_assistant/suggestions.py#L20) | Code only | Code |
| Safety check for Auto, the prompt | Allow only what was clearly asked for and is easy to undo. Not in use: Auto isn't available | [`checker.py:11`](../backend/src/personal_assistant/checker.py#L11) | Code only | Code |
| Spoken notices | "I need your approval for that. Please answer on the screen." and two more | [`voice.py:67`](../backend/src/personal_assistant/voice.py#L67) | Code only | Code |

### Chat

| Setting | Default | Where | Change it in | Kept in |
|---|---|---|---|---|
| Starters on an empty chat | Five: road trip, dinner party, Monty Hall, table, code. More while servers of the [demo kit](MCP_TOOL_SERVERS.md#demo-kit) are connected. At most 16 | [`starter_routes.py:21`](../backend/src/personal_assistant/starter_routes.py#L21) | Settings, Starters | SQLite, `preferences`. Never saved while they are the default |
| Default model | `qwen3.5:4b` | [`settings.py:28`](../backend/src/personal_assistant/settings.py#L28) | Settings, Models, or `PA_MODEL` for before you choose | SQLite, `preferences`, or env file |
| Model of a chat | The default model | [`chats.py:173`](../backend/src/personal_assistant/chats.py#L173) | The menu under the message box | SQLite, with the chat |
| Thinking before a reply | Off for Ollama | [`agent.py:31`](../backend/src/personal_assistant/agent.py#L31) | Code only | Code |
| Longest reply, Anthropic | 8192 tokens | [`providers.py:39`](../backend/src/personal_assistant/providers.py#L39) | Code only | Code |
| Model requests in one reply | 20 | [`replies.py:37`](../backend/src/personal_assistant/replies.py#L37) | Code only | Code |
| Model requests in one chat | 1000 | [`replies.py:38`](../backend/src/personal_assistant/replies.py#L38) | Code only | Code |
| Longest chat title | 60 letters | [`chats.py:41`](../backend/src/personal_assistant/chats.py#L41) | Code only | Code |

**A larger model for tools: `gemma4:12b`.** The default stays `qwen3.5:4b`, because it is small, local and quick.
If you use tools a lot, choose `gemma4:12b` in Settings, Models. In this app's [evals](plan.md#evals) it tried a change
nobody asked for in 11 of 160 runs, against 40, and was about as fast on `o1`. It needs an 8 GB download, against
3.3 GB, and more of the graphics card's memory, which speech on the GPU also uses. Either way, a change asks
first unless you set its tool to Always allow.

### Attachments

| Setting | Default | Where | Change it in | Kept in |
|---|---|---|---|---|
| Text files | 256 KB each, 10 in a message | [`texts.py:7`](../backend/src/personal_assistant/texts.py#L7) | Code only | Code |
| Images | 10 MB each, 5 in a message, 50 million pixels | [`images.py:16`](../backend/src/personal_assistant/images.py#L16) | Code only | Code |
| The same limits in the page | 10 MB and 256 KB. Images are drawn again at up to 2048 pixels | [`attachments.ts:14`](../frontend/src/chat/attachments.ts#L14) | Code only | Code |
| Which files count as text | By ending, such as `.md`, `.csv` and `.py` | [`attachments.ts:77`](../frontend/src/chat/attachments.ts#L77) | Code only | Code |

### Voice

| Setting | Default | Where | Change it in | Kept in |
|---|---|---|---|---|
| Voice, second voice, share, speed | `af_heart`, none, 70%, 1 | [`tuning.py:19`](../backend/src/personal_assistant/tuning.py#L19) | Settings, Voice | This browser, `localStorage` |
| Start in voice mode | Off | [`preferences.ts:12`](../frontend/src/preferences.ts#L12) | Settings, Voice | This browser, `localStorage` |
| Who listens | Whisper large-v3-turbo with a GPU and its files, otherwise Parakeet | [`voice_routes.py:32`](../backend/src/personal_assistant/voice_routes.py#L32) | Settings, Voice, or `PA_LISTENER` for before you choose | SQLite, `preferences`, or env file |
| GPU or CPU | GPU, if the model and the computer can | [`voice_routes.py:165`](../backend/src/personal_assistant/voice_routes.py#L165) | Settings, Voice | SQLite, `preferences` |
| When sound counts as speech | Sensitivity 40%, which is volume 0.7 for Pipecat, for at least 0.3 s, until 0.5 s of silence. Pipecat's own are 0.6, 0.2 s and 0.2 s | [`tuning.py:31`](../backend/src/personal_assistant/tuning.py#L31) | Settings, Voice | This browser, `localStorage` |
| How sure it must be that it is speech | 0.7 | [`voice.py:72`](../backend/src/personal_assistant/voice.py#L72) | Code only | Code |
| When your turn ends | Pipecat's defaults: its Smart Turn model says you are done, or 3 s of silence | [`voice.py:284`](../backend/src/personal_assistant/voice.py#L284) | Code only | Code of Pipecat, `SmartTurnParams` |
| Clean-up of the microphone's sound | Echo, noise and level: all on | [`tuning.py:26`](../backend/src/personal_assistant/tuning.py#L26) | Settings, Voice | This browser, `localStorage` |
| A call ends after silence | 10 minutes | [`voice.py:64`](../backend/src/personal_assistant/voice.py#L64) | Code only | Code |
| Trying again after a lost connection | 5 times: after 0.5, 1, 2, 4 and 8 s | [`conversation.ts:59`](../frontend/src/voice/conversation.ts#L59) | Code only | Code |
| Processor threads for speech | 4 | [`speech.py:34`](../backend/src/personal_assistant/speech.py#L34) | Code only | Code |

### Tools

| Setting | Default | Where | Change it in | Kept in |
|---|---|---|---|---|
| Mode of a new chat | Manual | [`ModeSelector.tsx:6`](../frontend/src/chat/ModeSelector.tsx#L6) | Auto isn't available yet | Code |
| What a tool may do | Reading, on a server you trust: Always allow. Saving: Needs approval. Deleting: Always ask. New tools ask until you have looked at them | [`tools.py:67`](../backend/src/personal_assistant/tools.py#L67) | Settings, MCP connectors. The lock file `tools.json` wins | SQLite, and the lock file |
| An approval expires | 1 hour | [`approvals.py:11`](../backend/src/personal_assistant/approvals.py#L11) | Code only | Code |
| A tool may take | 2 minutes, and 4 to answer its question | [`connectors.py:45`](../backend/src/personal_assistant/connectors.py#L45) | Code only | Code |
| Built-in servers | The clock. Outside production also the notes test server | [`api.py:134`](../backend/src/personal_assistant/api.py#L134) | Settings, MCP connectors | SQLite, `built_in_servers` |

### Computer and deployment

| Setting | Default | Where | Change it in | Kept in |
|---|---|---|---|---|
| Ollama's address | `http://127.0.0.1:11434/v1` | [`settings.py:29`](../backend/src/personal_assistant/settings.py#L29) | `PA_OLLAMA_URL`. For another one, Settings, Models | Env file |
| Port, production and by hand | 8710 | [`Dockerfile:55`](../Dockerfile#L55) | `UVICORN_PORT`, or `--port` of the installer | Image, or the container's options |
| Ports of both environments | 8710 production, 8711 staging | [`environment.sh:5`](../scripts/environment.sh#L5) | Code only | Code |
| Address it listens on | `127.0.0.1` | [`settings.py:15`](../backend/src/personal_assistant/settings.py#L15) | `UVICORN_HOST` | Env file, or the container's options. See [Remote access](REMOTE_ACCESS.md) |
| Names it may be opened at, besides `localhost` | None | [`settings.py:17`](../backend/src/personal_assistant/settings.py#L17) | `PA_ALLOWED_HOSTS` | Env file |
| Password | None, so only this computer may use it | [`settings.py:13`](../backend/src/personal_assistant/settings.py#L13) | `PA_PASSWORD_HASH`, or `scripts/setup-environment.sh` | Env file |
| Shortest password | 12 characters | [`auth.py:17`](../backend/src/personal_assistant/auth.py#L17) | `--set-password` takes any length | Code |
| A sign-in lasts | 30 days | [`auth.py:14`](../backend/src/personal_assistant/auth.py#L14) | Code only | Code |
| Data folder | `/data` | [`settings.py:38`](../backend/src/personal_assistant/settings.py#L38) | `PA_DATA_DIR` | Env file |
| Speech models | None, so voice is off | [`settings.py:35`](../backend/src/personal_assistant/settings.py#L35) | `PA_SPEECH_DIR` | Set by `compose.yaml`, or the container's options |
| Tool lock file | None | [`settings.py:34`](../backend/src/personal_assistant/settings.py#L34) | `PA_LOCK_FILE` | Set by `compose.yaml`, or the container's options |
| Kind of environment | `development` | [`settings.py:12`](../backend/src/personal_assistant/settings.py#L12) | `PA_ENVIRONMENT` | Set by `compose.yaml` |
| Backups kept | All of the last day, then 7 days and 4 weeks | [`backup.py:27`](../backend/src/personal_assistant/backup.py#L27) | Code only | Code |
| Staging looks for a new version | Every 5 minutes | [`personal-assistant-staging.timer:6`](../deploy/personal-assistant-staging.timer#L6) | That file | systemd |
| Memory of the container | 4 GB | [`compose.yaml:46`](../compose.yaml#L46) | That file | Code |

## Possible changes

Suggestions only, the most useful first. Nothing here has been changed, and none is urgent.

1. **Write down how the end of a turn is found** in `voice.py`, as it is today, so that an update of Pipecat can't
   change it unnoticed.
2. **Tie the double limits together.** File sizes and the title length are set in the page and on the server. A test
   that compares them is enough. The server's count, so a mismatch only gives a confusing message.
3. **A switch for follow-up suggestions**, if they are ever in the way. Each set asks the model once more.
4. **The voice rules in Settings**, only if the [voice tests](VOICE-TESTS.md) show that no single wording suits. First see
   [#132](https://github.com/mdelgert/personal-assistant/issues/132).
