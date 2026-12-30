# personal-assistant

[![License: GPL v3](https://img.shields.io/badge/license-GPLv3-blue.svg)](LICENSE)

A personal assistant for one owner: a FastAPI and
[Pydantic AI](https://pydantic.dev/docs/ai/) backend with an
[assistant-ui](https://www.assistant-ui.com/) front end.

**Status:** early. Chat with local Ollama models, images, MCP tools with approvals, and voice
work. Offline chat and a desktop client come later.

## Run it

You need Docker, Git, Make, and [Ollama](https://ollama.com/) with `qwen3.5:4b`. Everything else is in the test container.

```sh
make dev     # throwaway run at http://localhost:5173, without a password
make check   # lint, types, tests and build
scripts/get-speech-models.sh   # once, for voice: 1 GB
make help    # everything else
```

The first run pulls or builds the test container, which is several gigabytes.

## Try it on another machine

You need an amd64 computer with:

- **Docker.** Docker Desktop also needs Settings, Resources, Network, "Enable host networking".
- **[Ollama](https://ollama.com/)**, running, with the default model: `ollama pull qwen3.5:4b`

```sh
docker run -d --name personal-assistant --pull always --network host -v personal-assistant-data:/data ghcr.io/mdelgert/personal-assistant:latest
```

Tested on Linux; not yet on Docker Desktop. Then open http://localhost:8710. There is no password, so anyone who can use that computer can
read the chats and approve tool calls. Other computers can't reach the app: it listens on
`127.0.0.1` only, which is also why this uses `--network host` and not `-p`.

- **Update:** `docker rm -f personal-assistant`, then the same command. Chats stay in the volume.
- **Remove everything, chats included:** `docker rm -f personal-assistant && docker volume rm personal-assistant-data`
- **If it doesn't start:** `docker logs personal-assistant`
- **Options**, added before the image name:
  - Another port: `-e UVICORN_PORT=8720`
  - Ollama somewhere else: `-e PA_OLLAMA_URL=http://<address>:11434/v1`
  - Another model: `-e PA_MODEL=<name>`
  - Voice, which is off by default: run `scripts/get-speech-models.sh ~/speech` from this repository, then add
    `-v ~/speech:/speech:ro -e PA_SPEECH_DIR=/speech`

## Read more

- [Plan](docs/plan.md) and [milestones](docs/milestones.md)
- [Repository setup](docs/setup.md), and [the two published images](docs/setup.md#the-two-published-images)
- [Rules for coding agents](AGENTS.md)

## License

[GNU General Public License, version 3 only](LICENSE). Copies up to commit `7c6f27f` were
published under the MIT license and stay so. Other software in the image keeps its own license: see the third-party
notices under About in the app.
