# personal-assistant

A personal assistant for one owner: a FastAPI and
[Pydantic AI](https://pydantic.dev/docs/ai/) backend with an
[assistant-ui](https://www.assistant-ui.com/) front end.

**Status:** early. Typed chat with a local Ollama model works. Tools, images and voice come later.

## Run it

You need Docker, Git, Make, and [Ollama](https://ollama.com/) with `qwen3.5:4b`. Everything else is in the test container.

```sh
make dev     # throwaway run at http://localhost:5173, password "development"
make check   # lint, types, tests and build
make help    # everything else
```

The first run pulls or builds the test container, which is several gigabytes.

## Read more

- [Plan](docs/plan.md) and [milestones](docs/milestones.md)
- [Repository setup](docs/setup.md)
- [Rules for coding agents](AGENTS.md)

[MIT license](LICENSE)
