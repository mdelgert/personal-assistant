# personal-assistant

<p align="center">
  <img src="docs/images/banner.svg" width="100%" alt="Personal assistant. Your own local AI. Talk or type, on your own computer.">
</p>

<p align="center">
  <a href="https://github.com/mdelgert/personal-assistant/actions/workflows/ci.yml"><img src="https://github.com/mdelgert/personal-assistant/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPLv3-2456c7" alt="License: GPLv3"></a>
  <a href="https://github.com/mdelgert/personal-assistant/pkgs/container/personal-assistant"><img src="https://img.shields.io/badge/docker-ghcr.io-2456c7" alt="Docker image on ghcr.io"></a>
</p>

<p align="center">
  <b><a href="#install">Install</a></b> ·
  <b><a href="docs/QUICKSTART.md">Quick start</a></b> ·
  <b><a href="docs/DOCKER.md">Docker</a></b> ·
  <b><a href="docs/WINDOWS.md">Windows</a></b> ·
  <b><a href="docs/MCP.md">MCP tools</a></b> ·
  <b><a href="docs/T3_CODE.md">T3 Code</a></b> ·
  <b><a href="docs/REMOTE_ACCESS.md">On your phone</a></b> ·
  <b><a href="docs/STACK.md">Built with</a></b> ·
  <b><a href="CHANGELOG.md">What's new</a></b>
</p>

A **self-hosted, local AI assistant** for one person. Talk or type in the same chat, in your
browser, and let it use tools through [MCP](https://modelcontextprotocol.io). The language model,
speech recognition and speech all run on your own computer.

## Install

On Linux, this installs the app and offers to install what is missing: Docker, Ollama, the language
model and the speech models. It asks before each, and before it uses `sudo`. Run it again to update.

```sh
bash -c "$(curl -fsSL https://raw.githubusercontent.com/mdelgert/personal-assistant/main/scripts/get-docker.sh)"
```

Or do it yourself. You need an amd64 computer with [Docker](https://docs.docker.com/engine/install/) and
[Ollama](https://ollama.com/) with the default model: `ollama pull qwen3.5:4b`. Then:

```sh
docker run -d --name personal-assistant --pull always --network host -v personal-assistant-data:/data ghcr.io/mdelgert/personal-assistant:latest
```

Open http://localhost:8710. There is no password, so anyone who can use that computer can read the
chats and approve tool calls. Other computers can't reach the app.

Voice also needs its speech models, which the installer downloads. Options, updating and removing are
under [Docker](docs/DOCKER.md). [Which model for which graphics card](docs/LOCAL_MODELS.md) helps you choose a
larger one. Tested on Linux. On [Windows](docs/WINDOWS.md) and with Docker
Desktop it is not tested yet.

<table>
  <tr>
    <td width="33%" valign="top"><img src="docs/images/icons/voice.svg" width="40" alt=""><br><b>Talk or type</b><br>Voice and text in one chat. Switch whenever you like.</td>
    <td width="33%" valign="top"><img src="docs/images/icons/interrupt.svg" width="40" alt=""><br><b>Just interrupt it</b><br>Talk over a reply and it stops to listen.</td>
    <td width="33%" valign="top"><img src="docs/images/icons/private.svg" width="40" alt=""><br><b>Private by default</b><br>Local models, local speech, and chats saved on your computer.</td>
  </tr>
  <tr>
    <td valign="top"><img src="docs/images/icons/models.svg" width="40" alt=""><br><b>Choose the model</b><br>Any model in Ollama. OpenAI, Anthropic, OpenRouter and similar services if you add them.</td>
    <td valign="top"><img src="docs/images/icons/tools.svg" width="40" alt=""><br><b>Tools that ask first</b><br>Connect MCP servers. You decide which tools may run, and which ask every time.</td>
    <td valign="top"><img src="docs/images/icons/docker.svg" width="40" alt=""><br><b>One container</b><br>No graphics card is needed for speech. Updating keeps your chats.</td>
  </tr>
</table>

## See it in action

![A chat in which the assistant read a note with a tool](docs/images/chat.png)

<table>
  <tr>
    <td width="40%"><img src="docs/images/confirm.png" alt="A tool that deletes a note waits, with Deny and Allow once buttons"></td>
    <td width="40%"><img src="docs/images/settings.png" alt="Settings, with sections for models, instructions, voice, MCP connectors and about"></td>
    <td width="20%"><img src="docs/images/phone.png" alt="A voice conversation in a narrow window"></td>
  </tr>
  <tr>
    <td>A tool that deletes something waits for you</td>
    <td>All settings in one place</td>
    <td>A voice conversation</td>
  </tr>
</table>

The notes in these pictures come from the app's own test server.

## How it works

![The browser talks to the app, which uses Ollama, speech models, a database and MCP servers on your computer](docs/images/how-it-works.svg)

| Part | Made with |
|---|---|
| Page | [assistant-ui](https://www.assistant-ui.com/), React |
| Agent | [Pydantic AI](https://pydantic.dev/docs/ai/), FastAPI |
| Voice | [Pipecat](https://www.pipecat.ai/), [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M), and [Parakeet](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) or [Whisper](https://github.com/openai/whisper) |
| Tools | [MCP](https://modelcontextprotocol.io) |

[Everything it is built with](docs/STACK.md), with versions, licenses and links to the documentation.

The app describes its API at `/api/docs`, behind the same sign-in.

## Work on it

You need Docker, Git, Make and Ollama. Everything else is in the test container.

```sh
make dev     # throwaway run at http://localhost:5173, without a password
make check   # lint, types, tests and build
scripts/get-speech-models.sh   # once, for voice: 1 GB
make help    # everything else
```

The first run builds the test container, which takes a few minutes and about 3 GB. See the
[plan](docs/plan.md), [milestones](docs/milestones.md), [repository setup](docs/setup.md), [the two
images](docs/setup.md#the-two-images), [where the defaults are](docs/DEFAULTS.md), [how to test
voice](docs/VOICE-TESTS.md), [MCP servers to try](docs/MCP_TOOL_SERVERS.md), the [plan for sharing the voice
code](docs/VOICE_ADAPTER_PLAN.md) and the [rules for coding agents](AGENTS.md).

## Security

Report a vulnerability [privately](SECURITY.md).

## License

[GNU General Public License, version 3 only](LICENSE). Copies up to commit `7c6f27f` were published
under the MIT license and stay so. Other software in the image keeps its own license: see the
third-party notices under About in the app.
