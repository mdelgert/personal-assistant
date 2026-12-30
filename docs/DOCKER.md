# Docker

The image is `ghcr.io/mdelgert/personal-assistant`, for amd64. `latest` is the newest commit on
`main` that passed the tests; every commit also has a tag of its own.

## The installer

```sh
bash -c "$(curl -fsSL https://raw.githubusercontent.com/mdelgert/personal-assistant/main/scripts/get-docker.sh)"
```

It asks before it installs anything or uses `sudo`. What it can do, added after ` -- `:

| Add | To |
|---|---|
| nothing | Install, or update and keep the chats and options |
| `stop`, `start` | Stop or start the app |
| `uninstall` | Remove the app. It asks separately before deleting the chats |
| `--port 8720`, `--model <name>`, `--ollama <address>` | Choose these. They are remembered |
| `--gpu`, `--no-gpu` | Let Whisper [listen on an NVIDIA GPU](VOICE.md), or not. It is remembered |
| `--no-voice`, `--no-open`, `--yes` | Skip the speech models, don't open the page, don't ask |

If an update doesn't start, the version from before is started again. The app starts with the
computer. The rest of this page is for doing it by hand.

## By hand

```sh
docker run -d --name personal-assistant --pull always --network host -v personal-assistant-data:/data ghcr.io/mdelgert/personal-assistant:latest
```

It uses `--network host`, and not `-p`, because it listens on `127.0.0.1` only and expects Ollama
there too. Docker Desktop needs **Settings, Resources, Network, Enable host networking**; that is
not tested yet.

## Everyday

| To | Run |
|---|---|
| Update | `docker rm -f personal-assistant`, then the command above. Chats stay in the volume |
| Stop, start | `docker stop personal-assistant`, `docker start personal-assistant` |
| Start with the computer | Add `--restart unless-stopped` |
| See the log | `docker logs personal-assistant` |
| Remove it, **with all chats** | `docker rm -f personal-assistant && docker volume rm personal-assistant-data` |

## Options

Add them before the image's name.

| Option | For |
|---|---|
| `-e UVICORN_PORT=8720` | Another port |
| `-e PA_MODEL=<name>` | Another model in Ollama. You can also choose one in Settings |
| `-e PA_OLLAMA_URL=http://<address>:11434/v1` | Ollama somewhere else. Chats then cross your network unencrypted |
| `-e 'PA_PASSWORD_HASH=<hash>'` | A sign-in, see below |

## Voice

Download the speech models once, about 1 GB:

```sh
curl -fsSL https://raw.githubusercontent.com/mdelgert/personal-assistant/main/scripts/get-speech-models.sh | bash -s -- ~/speech
```

Then add `-v ~/speech:/speech:ro -e PA_SPEECH_DIR=/speech`. Speech needs about 2 GB of memory.

Parakeet listens. To use Whisper instead, choose it under **Settings**, **Voice**, which also downloads it.
[Who listens](VOICE.md) compares them.

### An NVIDIA GPU

Whisper can listen on it. Download what that needs once, about 1.5 GB, and again after an update if
Settings asks for it:

```sh
mkdir -p ~/speech-gpu
docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -v ~/speech-gpu:/gpu ghcr.io/mdelgert/personal-assistant:latest python -m personal_assistant.gpu /gpu
```

Then add `--gpus all -v ~/speech-gpu:/gpu:ro -e PA_GPU_DIR=/gpu`, and choose the model and **GPU** in Settings.

## A password

Without one, everyone who can use this computer is the owner. To make one:

```sh
docker run --rm -it --entrypoint python ghcr.io/mdelgert/personal-assistant:latest -m personal_assistant.auth
```

It prints `PA_PASSWORD_HASH=` and a hash. Add all of it after `-e`, in single quotes, because the hash
contains `$`.

## Backups

The app backs up its databases every day, inside the volume. The keys of model services and MCP
servers are encrypted, and what opens them is left out of the backups.
