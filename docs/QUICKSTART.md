# Quick start

[Install the app](../README.md#install), then open http://localhost:8710.

## Chat

- Type and press Enter. Shift+Enter starts a new line.
- The menu under the message box picks the model for this chat. The default needs about 4 GB of
  memory on a graphics card, and also runs without one, slowly.
- Add a text file with **+**, by pasting or by dragging, such as `.md`, `.txt`, `.csv` or source code, up to
  256 KB. Pictures too, if the model can see them.
- Chats are saved on the server. Rename, pin, archive or delete them in the sidebar.

## Talk

Voice needs [its speech models](DOCKER.md#voice). Then press the round button with the waveform.
A bar shows the call: mute the microphone or hang up there, and keep typing if you like.

- Just speak. A pause ends your turn, and the reply is shown and spoken. Code and tables are only shown.
- Files added with **+** go with the next thing you say. Text typed in the box stays there.
- Talk over a reply and it stops to listen. **Esc** or **Stop speaking** silences it but keeps the
  text.
- A headset stops the assistant from hearing itself.
- Choose one of 54 voices under **Account**, **Settings**, **Voice**, and [who listens](VOICE.md): Parakeet or
  Whisper, on the CPU or an NVIDIA GPU.

## Keyboard

| Keys | Do |
|---|---|
| Alt+Shift+O | New chat |
| Alt+Shift+V | Start or end voice |
| Alt+Shift+C | Go to the message box |
| Alt+Up, Alt+Down | Previous or next chat |

The menu at the top right of a chat has the rest.

## Settings

**Account**, at the bottom of the sidebar, has **Settings**, and **Sign out** if there is a password.
The gear in the message box opens Settings too. It has these sections:

- **Models**: the model for new chats, and model services.
- **Instructions**: all the assistant is told in every chat. Edit it, or restore the default.
- **Starters**: up to 12 buttons on an empty chat, each with a name and the prompt it sends.
- **Voice**: its voice, a second voice to blend in, the speed, and **Start in voice mode**: new chats and page loads
  start a voice chat. **Preview** speaks with what is on the screen; nothing else changes until **Save**.
  **Restore defaults** resets this section only.
  If it hears [other people or noise](VOICE.md#background-noise), lower **Sensitivity**.
  **Test your microphone** shows what it picks up.
- **MCP connectors**: [MCP servers](MCP.md), and what each tool may do.
- **About**: the version, the API's documentation and the licenses.

## Models from a service

**Settings**, **Models**, **Add a service** takes OpenAI, Anthropic, OpenRouter, Ollama,
or anything that works like OpenAI's API. Enter its key, then choose which of its models to show.

The Ollama on this computer is there from the start, with every model it had when the app first saw it.
A model you pull later has to be chosen there. If you remove this Ollama, add it back with the address left
empty. The switch of a service hides its models and keeps its settings. If that takes away the model for new
chats, another one takes its place, on this computer if there is one, and the page says so.

- What you send in a chat with such a model leaves your computer, and the service may charge you.
  The page says so for as long as that model is chosen.
- A saved chat never moves from a local model to a service by itself.
- The key is encrypted on the server and never shown again. A backup doesn't hold what opens it.
- Ollama's address is `http://<host>:11434/v1`: 11434 is its usual port, and `/v1` is always the end.
- Use an `https://` address if you can. Plain `http://` works too, also on your own network, such as
  `http://192.168.1.20:11434/v1` for Ollama. Your chats and the key then travel unencrypted, and the page
  warns you. An SSH tunnel is safer: `ssh -N -L 11435:localhost:11434 user@host`, and the address
  `http://localhost:11435/v1`.
- So far this is tested against a stand-in, not against the real services.
