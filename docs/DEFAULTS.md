# Where the defaults are

Every default in the app: its value, the file and line that sets it, and how to change it. Lines are as of
2026-12-30, so search for the name if one has moved. To see what they do, try the
[voice test guide](VOICE-TESTS.md).

**Kept in** says where your own choice goes: **SQLite** is the app's database, the same in every browser and in the
backups. **This browser** stays on one device. **Env file** is `~/.config/personal-assistant/<environment>.env`,
or `-e` with `docker run`. **Code** needs a change to the app.

## Should these be settings instead?

**Defaults belong in the code. Your changes belong in Settings, and the computer's facts in the environment.**

| What | Where | Why |
|---|---|---|
| Every default | Code | It is reviewed and tested, and an update can improve it for everyone who didn't change it |
| What you would change to your taste: instructions, starters, model, listener | Settings, kept in the database, with a way back to the default | No restart, the same in every browser, and in the backup |
| What fits one device: voice, Start in voice mode | Settings, kept in that browser | A phone and a desktop may differ |
| What the app must know before it starts: addresses, ports, folders, the password | Environment | It differs between computers, not between tastes |
| Limits for safety and memory | Code only | Changing one needs a look at what else depends on it |

Long prompts don't belong in an env file. It has no good way to write several lines, nobody reviews or tests it, and a
copy of the default there would stop later improvements from arriving. `PA_MODEL` and `PA_LISTENER` are fine: they only
give a new installation its first choice, and Settings wins.

## All defaults

### What the assistant is told

| Setting | Default | Where | Change it in | Kept in |
|---|---|---|---|---|
| Default instructions | Helpful and concise, says when it doesn't know, rules for tools | [`agent.py:10`](../backend/src/personal_assistant/agent.py#L10) | Settings, Instructions | SQLite, `preferences`. Never saved while it is the default |
| Longest instructions | 6000 characters | [`instruction_routes.py:15`](../backend/src/personal_assistant/instruction_routes.py#L15) | Code only | Code |
| Voice rules, added last in a call | One to three short, plain sentences. No lists, tables, code or links unless asked | [`replies.py:41`](../backend/src/personal_assistant/replies.py#L41) | Code only | Code |
| Follow-up suggestions, the prompt | Suggest what the owner may send next | [`suggestions.py:12`](../backend/src/personal_assistant/suggestions.py#L12) | Code only | Code |
| Follow-up suggestions, how many | 3, each up to 80 characters, within 20 s | [`suggestions.py:20`](../backend/src/personal_assistant/suggestions.py#L20) | Code only | Code |
| Safety check for Auto, the prompt | Allow only what was clearly asked for and is easy to undo. Not in use: Auto isn't available | [`checker.py:11`](../backend/src/personal_assistant/checker.py#L11) | Code only | Code |
| Spoken notices | "I need your approval for that. Please answer on the screen." and two more | [`voice.py:63`](../backend/src/personal_assistant/voice.py#L63) | Code only | Code |

### Chat

| Setting | Default | Where | Change it in | Kept in |
|---|---|---|---|---|
| Starters on an empty chat | Five: road trip, dinner party, Monty Hall, table, code | [`Suggestions.tsx:7`](../frontend/src/chat/Suggestions.tsx#L7) | Code only. Settings with [#135](https://github.com/mdelgert/personal-assistant/issues/135) | Code, then SQLite, `preferences` |
| Default model | `qwen3.5:4b` | [`settings.py:23`](../backend/src/personal_assistant/settings.py#L23) | Settings, Models, or `PA_MODEL` for before you choose | SQLite, `preferences`, or env file |
| Model of a chat | The default model | [`chats.py:173`](../backend/src/personal_assistant/chats.py#L173) | The menu under the message box | SQLite, with the chat |
| Thinking before a reply | Off for Ollama | [`agent.py:34`](../backend/src/personal_assistant/agent.py#L34) | Code only | Code |
| Longest reply, Anthropic | 8192 tokens | [`providers.py:39`](../backend/src/personal_assistant/providers.py#L39) | Code only | Code |
| Model requests in one reply | 20 | [`replies.py:37`](../backend/src/personal_assistant/replies.py#L37) | Code only | Code |
| Model requests in one chat | 1000 | [`replies.py:38`](../backend/src/personal_assistant/replies.py#L38) | Code only | Code |
| Longest chat title | 60 letters | [`chats.py:41`](../backend/src/personal_assistant/chats.py#L41) | Code only | Code |

### Attachments

| Setting | Default | Where | Change it in | Kept in |
|---|---|---|---|---|
| Text files | 256 KB each, 10 in a message | [`texts.py:7`](../backend/src/personal_assistant/texts.py#L7) | Code only | Code |
| Images | 10 MB each, 5 in a message, 50 million pixels | [`images.py:16`](../backend/src/personal_assistant/images.py#L16) | Code only | Code |
| The same limits in the page | 10 MB and 256 KB. Images are drawn again at up to 2048 pixels | [`attachments.ts:11`](../frontend/src/chat/attachments.ts#L11) | Code only | Code |
| Which files count as text | By ending, such as `.md`, `.csv` and `.py` | [`attachments.ts:74`](../frontend/src/chat/attachments.ts#L74) | Code only | Code |

### Voice

| Setting | Default | Where | Change it in | Kept in |
|---|---|---|---|---|
| Voice | `af_heart` | [`voice_names.py:16`](../backend/src/personal_assistant/voice_names.py#L16) | Settings, Voice | This browser, `localStorage` |
| Start in voice mode | Off | [`preferences.ts:7`](../frontend/src/preferences.ts#L7) | Settings, Voice | This browser, `localStorage` |
| Who listens | Whisper large-v3-turbo with a GPU and its files, otherwise Parakeet | [`voice_routes.py:31`](../backend/src/personal_assistant/voice_routes.py#L31) | Settings, Voice, or `PA_LISTENER` for before you choose | SQLite, `preferences`, or env file |
| GPU or CPU | GPU, if the model and the computer can | [`voice_routes.py:150`](../backend/src/personal_assistant/voice_routes.py#L150) | Settings, Voice | SQLite, `preferences` |
| When sound counts as speech | Pipecat's defaults: confidence 0.7, volume 0.6, 0.2 s to start and to stop | [`voice.py:294`](../backend/src/personal_assistant/voice.py#L294) | Code only | Code of Pipecat, `VADParams` |
| When your turn ends | Pipecat's defaults: its Smart Turn model says you are done, or 3 s of silence | [`voice.py:296`](../backend/src/personal_assistant/voice.py#L296) | Code only | Code of Pipecat, `SmartTurnParams` |
| Clean-up of the microphone's sound | Echo, noise and level: all on | [`sound.ts:24`](../frontend/src/voice/sound.ts#L24) | Code only | Code |
| A call ends after silence | 10 minutes | [`voice.py:60`](../backend/src/personal_assistant/voice.py#L60) | Code only | Code |
| Trying again after a lost connection | 5 times: after 0.5, 1, 2, 4 and 8 s | [`conversation.ts:59`](../frontend/src/voice/conversation.ts#L59) | Code only | Code |
| Processor threads for speech | 4 | [`speech.py:33`](../backend/src/personal_assistant/speech.py#L33) | Code only | Code |

### Tools

| Setting | Default | Where | Change it in | Kept in |
|---|---|---|---|---|
| Mode of a new chat | Manual | [`ModeSelector.tsx:6`](../frontend/src/chat/ModeSelector.tsx#L6) | Auto isn't available yet | Code |
| What a tool may do | Reading, on a server you trust: Always allow. Saving: Needs approval. Deleting: Always ask. New tools ask until you have looked at them | [`tools.py:67`](../backend/src/personal_assistant/tools.py#L67) | Settings, MCP connectors. The lock file `tools.json` wins | SQLite, and the lock file |
| An approval expires | 1 hour | [`approvals.py:11`](../backend/src/personal_assistant/approvals.py#L11) | Code only | Code |
| A tool may take | 2 minutes, and 4 to answer its question | [`connectors.py:45`](../backend/src/personal_assistant/connectors.py#L45) | Code only | Code |
| Built-in servers | The clock. Outside production also the notes test server | [`api.py:121`](../backend/src/personal_assistant/api.py#L121) | Settings, MCP connectors | SQLite, `built_in_servers` |

### Computer and deployment

| Setting | Default | Where | Change it in | Kept in |
|---|---|---|---|---|
| Ollama's address | `http://127.0.0.1:11434/v1` | [`settings.py:24`](../backend/src/personal_assistant/settings.py#L24) | `PA_OLLAMA_URL` | Env file |
| Port, production and by hand | 8710 | [`Dockerfile:54`](../Dockerfile#L54) | `UVICORN_PORT`, or `--port` of the installer | Image, or the container's options |
| Ports of both environments | 8710 production, 8711 staging | [`environment.sh:5`](../scripts/environment.sh#L5) | Code only | Code |
| Address it listens on | `127.0.0.1` | [`settings.py:15`](../backend/src/personal_assistant/settings.py#L15) | `UVICORN_HOST` | Set by `compose.yaml`, or the container's options |
| Password | None, so only this computer may use it | [`settings.py:13`](../backend/src/personal_assistant/settings.py#L13) | `PA_PASSWORD_HASH`, or `scripts/setup-environment.sh` | Env file |
| Shortest password | 12 characters | [`auth.py:17`](../backend/src/personal_assistant/auth.py#L17) | Code only | Code |
| A sign-in lasts | 30 days | [`auth.py:14`](../backend/src/personal_assistant/auth.py#L14) | Code only | Code |
| Data folder | `/data` | [`settings.py:32`](../backend/src/personal_assistant/settings.py#L32) | `PA_DATA_DIR` | Env file |
| Speech models | None, so voice is off | [`settings.py:30`](../backend/src/personal_assistant/settings.py#L30) | `PA_SPEECH_DIR` | Set by `compose.yaml`, or the container's options |
| Tool lock file | None | [`settings.py:29`](../backend/src/personal_assistant/settings.py#L29) | `PA_LOCK_FILE` | Set by `compose.yaml`, or the container's options |
| Kind of environment | `development` | [`settings.py:12`](../backend/src/personal_assistant/settings.py#L12) | `PA_ENVIRONMENT` | Set by `compose.yaml` |
| Backups kept | All of the last day, then 7 days and 4 weeks | [`backup.py:27`](../backend/src/personal_assistant/backup.py#L27) | Code only | Code |
| Staging looks for a new version | Every 5 minutes | [`personal-assistant-staging.timer:6`](../deploy/personal-assistant-staging.timer#L6) | That file | systemd |
| Memory of the container | 4 GB | [`compose.yaml:43`](../compose.yaml#L43) | That file | Code |

## What doesn't fit yet

Suggestions only. Nothing here has been changed.

1. **Starters** can only be changed in the code. [#135](https://github.com/mdelgert/personal-assistant/issues/135) adds them
   to Settings.
2. **The voice rules** are a matter of taste, but fixed. First decide their wording, after the
   [voice tests](VOICE-TESTS.md) and [#132](https://github.com/mdelgert/personal-assistant/issues/132), and then whether
   Settings should show them.
3. **When sound counts as speech** isn't written down in this app. It is whatever Pipecat's defaults are, so an update of
   Pipecat could change it without anyone noticing. Writing today's values in `voice.py` would prevent that.
4. **The same number in two places:** the limits for files are in the page and on the server, and the longest title too.
   The server's count, so a change in one place alone would only give a confusing message.
5. **Follow-up suggestions** can't be turned off. Each reply asks the model once more for them.
