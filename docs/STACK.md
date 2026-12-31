# Built with

Every major part of the app, what it does here, and where to read about it. `make check` compares the
versions with the pinned ones, and `make stack` corrects them. The finished image lists all of its
software and licenses under **About**, **Third-party notices**.

## Server

| Part | Used for | Version | License |
|---|---|---|---|
| [Python](https://docs.python.org/3/) | The language of the server | `python` 3.14.11 | PSF-2.0 |
| [FastAPI](https://fastapi.tiangolo.com/) | The web server's API | `fastapi` 0.168.4 | MIT |
| [Uvicorn](https://uvicorn.dev/) | Runs the web server | `uvicorn` 0.58.0 | BSD-3-Clause |
| [Pydantic](https://pydantic.dev/docs/validation/latest/get-started/) | Checks the data that comes in | `pydantic` 2.14.4 | MIT |
| [SQLite](https://www.sqlite.org/docs.html) | Saves chats and settings | comes with Python | Public domain |
| [SQLAlchemy](https://docs.sqlalchemy.org/en/21/) | Reads and writes the app's own tables | `sqlalchemy` 2.1.10 | MIT |
| [pg8000](https://github.com/tlocke/pg8000) | Talks to PostgreSQL, if you use that instead of SQLite | `pg8000` 1.31.8 | BSD-3-Clause |
| [Alembic](https://alembic.sqlalchemy.org/) | Changes those tables when an update needs it | `alembic` 1.20.1 | MIT |

## Agent and tools

| Part | Used for | Version | License |
|---|---|---|---|
| [Pydantic AI](https://pydantic.dev/docs/ai/) | Runs the assistant: models, tools and replies | `pydantic-ai-slim` 2.84.0 | MIT |
| [Pydantic AI Harness](https://pydantic.dev/docs/ai/harness/) | Its companion. It saves the conversations | `pydantic-ai-harness` 1.0.0 | MIT |
| [MCP Python SDK](https://py.sdk.modelcontextprotocol.io/) | The [MCP](https://modelcontextprotocol.io) standard for tools | `mcp` 2.4.1 | MIT |
| [FastMCP](https://gofastmcp.com) | The client that connects to MCP servers | `fastmcp-slim` 4.2.11 | Apache-2.0 |

## Language model

| Part | Used for | Version | License |
|---|---|---|---|
| [Ollama](https://docs.ollama.com/) | Runs language models on your computer | yours | MIT |
| [Qwen3.5 4B](https://huggingface.co/Qwen/Qwen3.5-4B) | The default model | [`qwen3.5:4b`](https://ollama.com/library/qwen3.5) | Apache-2.0 |

## Voice

| Part | Used for | Version | License |
|---|---|---|---|
| [Pipecat](https://docs.pipecat.ai/) | Runs the conversation: listening, replying, being interrupted | `pipecat-ai` 1.19.0 | BSD-2-Clause |
| [Pipecat's web client](https://github.com/pipecat-ai/pipecat-client-web) | The microphone, sound and waveform in the browser | `@pipecat-ai/client-js` 1.20.0 | BSD-2-Clause |
| [Parakeet TDT 0.6B v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) | Turns speech into text | [ONNX files](https://huggingface.co/istupakov/parakeet-tdt-0.6b-v3-onnx) | CC-BY-4.0 |
| [Whisper](https://github.com/openai/whisper) | Can do that instead: base, small or large-v3-turbo | [ONNX files](https://huggingface.co/onnx-community/whisper-large-v3-turbo) for the CPU, [CTranslate2 files](https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo) for the GPU | MIT |
| [onnx-asr](https://istupakov.github.io/onnx-asr/) | Loads Parakeet and Whisper on the CPU | `onnx-asr` 0.13.0 | MIT |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | Runs Whisper on an NVIDIA GPU. Added only on a computer with one | `faster-whisper` 1.2.1 | MIT |
| [CTranslate2](https://opennmt.net/CTranslate2/) | What faster-whisper is made with. Same image | `ctranslate2` 4.9.4 | MIT, with Intel's MKL inside |
| [cuBLAS](https://docs.nvidia.com/cuda/cublas/) and [cuDNN](https://docs.nvidia.com/deeplearning/cudnn/) | NVIDIA's libraries for it. Same image | `nvidia-cublas-cu12` 12.9.3.13, `nvidia-cudnn-cu12` 9.29.0.40 | NVIDIA's own |
| [Kokoro 82M](https://huggingface.co/hexgrad/Kokoro-82M) | Turns text into speech | v1.0 | Apache-2.0 |
| [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx) | Loads Kokoro | `kokoro-onnx` 0.6.1 | MIT |
| [eSpeak NG](https://github.com/espeak-ng/espeak-ng) | Works out how words sound | `espeakng-loader` 0.2.4 | GPL-3.0-or-later |
| [ONNX Runtime](https://onnxruntime.ai/docs/) | Runs the speech models on the processor | `onnxruntime` 1.32.0 | MIT |

The speech models are pinned by checksum in `scripts/get-speech-models.sh`. [Who listens](VOICE.md) compares the
engines, with measurements.

## Page

| Part | Used for | Version | License |
|---|---|---|---|
| [React](https://react.dev/) | The page | `react` 19.3.1 | MIT |
| [assistant-ui](https://www.assistant-ui.com/docs) | The chat: messages, message box, list of chats | `@assistant-ui/react` 0.15.45 | MIT |
| [AI SDK](https://ai-sdk.dev/docs) | Streams replies from the server to the chat | `ai` 7.1.18 | Apache-2.0 |
| [shadcn/ui](https://ui.shadcn.com/docs) | Buttons, dialogs and other parts, copied into the code | [as copied](../frontend/src/components/README.md) | MIT |
| [Base UI](https://base-ui.com) | What those parts are made of | `@base-ui/react` 1.10.0 | MIT |
| [Tailwind CSS](https://tailwindcss.com/docs) | Styles | `tailwindcss` 4.3.5 | MIT |
| [TypeScript](https://www.typescriptlang.org/docs/) | The language of the page | `typescript` 7.1.2 | Apache-2.0 |
| [Vite](https://vite.dev/guide/) | Builds the page | `vite` 8.4.5 | MIT |

## Tests and tools

| Part | Used for | Version | License |
|---|---|---|---|
| [uv](https://docs.astral.sh/uv/) | Installs and locks the Python packages | `uv` 0.14.0 | MIT OR Apache-2.0 |
| [pnpm](https://pnpm.io/) | Installs and locks the page's packages | `pnpm` 12.30.1 | MIT |
| [Node.js](https://nodejs.org/docs/latest/api/) | Runs the build. It isn't in the finished image | `node` 26.15.1 | MIT |
| [pytest](https://docs.pytest.org/) | Tests the server | `pytest` 9.2.0 | MIT |
| [Vitest](https://vitest.dev/guide/) | Tests parts of the page | `vitest` 5.1.2 | MIT |
| [Playwright](https://playwright.dev/docs/intro) | Tests the whole app in a browser | `@playwright/test` 1.66.1 | Apache-2.0 |
| [Ruff](https://docs.astral.sh/ruff/) | Formats and checks the Python code | `ruff` 0.17.8 | MIT |
| [Pyright](https://microsoft.github.io/pyright/) | Checks the Python types | `pyright` 1.1.414 | MIT |
| [Biome](https://biomejs.dev/) | Formats and checks the page's code | `@biomejs/biome` 2.6.12 | MIT OR Apache-2.0 |
| [gitleaks](https://github.com/gitleaks/gitleaks) | Looks for secrets in the code | `gitleaks` 8.30.1 | MIT |
| [Syft](https://github.com/anchore/syft) | Lists the software in the finished image | `syft` 1.58.0 | Apache-2.0 |

## Building and publishing

| Part | Used for | Version | License |
|---|---|---|---|
| [Docker](https://docs.docker.com/engine/) | Runs the app, and the tests | yours | Apache-2.0 |
| [GitHub Container Registry](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry) | Holds the [published image](setup.md#the-two-images) | a service | GitHub's terms |
| [GitHub Actions](https://docs.github.com/en/actions) | Runs every check before a merge | a service | GitHub's terms |
| [CodeQL](https://codeql.github.com/docs/) | Looks for security faults in the code | a service | [Its own terms](https://github.com/github/codeql-cli-binaries/blob/main/LICENSE.md) |
| [Dependabot](https://docs.github.com/en/code-security/dependabot) | Proposes updates once a month | a service | GitHub's terms |
