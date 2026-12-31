# Changelog

Every commit on `main` is a version. This lists what changed for whoever uses the app.

## 2026-12-30

- **An external database** is possible: with `DATABASE_URL`, chats and settings are in PostgreSQL instead of SQLite.
  Without it nothing changes. Staging can use it; production can't yet. See `docs/EXTERNAL_DATABASE.md`.
- **Voice settings:** all 54 Kokoro voices, a blend of two, and the speed. Preview them with your own sentence, then
  **Save**. **Restore defaults** resets the section.
- **Background noise:** voice chats now ignore quieter and shorter sounds, and wait a little longer before they
  answer. Noise suppression, echo cancellation, gain, sensitivity and timing are in Settings, Voice.
- **Test your microphone** in Settings, Voice: see how loud it is, what counts as speech and what was understood, and
  compare a clip with and without the browser's clean-up. Changes count there before you save them.
- **Voices:** Kokoro speaks, with 28 voices to choose from and hear in Settings. Whisper can listen
  instead of Parakeet. **Before updating, run `scripts/get-speech-models.sh` again**, or voice is off.
- **Who listens** can be chosen in Settings: Parakeet or Whisper, on the CPU or an NVIDIA GPU, without a restart.
  For the GPU, run the installer with `--gpu`. See `docs/VOICE.md`.
- **The image with the tag `gpu` is gone.** NVIDIA's and Intel's libraries are not free software, so they are now
  added on your own computer. If you use the GPU, update with the installer.
- **Voice** no longer loses what was said when the model that listens is slow.
- **Versions** name the release first, such as `v2026.12.30.6 + 2 commits (2afb64f)`, everywhere one is shown.
- **Attached files** go along with what you say in a voice chat.
- **Starters**, the buttons on an empty chat, can be edited, added, removed and moved in Settings.
- **Start in voice mode**, in Settings, now also starts a voice chat when the page loads. If the browser holds sound
  back, it starts at the first click or key.
- **On your phone:** the app can be opened from other devices through an HTTPS proxy or Tailscale, with a
  password. It is off until you set it up. See `docs/REMOTE_ACCESS.md`.
- **Voice replies** keep their code, tables and lists in the chat. Code and tables are shown and not read out, also by
  **Read aloud**.
- **Text files** can be attached with **+**: Markdown, plain text, data and source files, for any model.
- **Settings** is one screen with sections: Models, Instructions, Starters, Voice, MCP connectors and About.
  A gear in the message box opens it too.
- **Settings** has its sections in a list on the left. On a phone it fills the screen: the list comes first, a tap opens
  a section, and the buttons are bigger.
- **After an update**, a page that was still open says so and offers to reload.
- **MCP connectors** is the new name of the Tools screen. Each server has its own box, can be turned off or
  deleted, built-in ones too, and has one setting for all its tools or for a group.
- **MCP connectors** shows each server closed at first, with its switch and the setting for all its tools. Open it for
  the tools one by one. A server with many tools has a filter. **Add server** is at the top. Tools that a server you
  don't trust calls read-only are **Unconfirmed tools**, no longer under "Write and delete tools".
- **MCP demo kit:** one command starts six small servers to try the connectors with. One runs commands
  inside its own container, and one has the coding agents OpenCode and Pi. See `docs/MCP_TOOL_SERVERS.md`.
  While they are connected, an empty chat has starters for them.
- **Voice chats** have a call bar with a live waveform, a timer, mute and hang up.
- **Read aloud** uses the app's own voice, the one chosen in Settings. It no longer needs a voice in the browser.
- **Voice controls:** Stop speaking and Esc, a keyboard shortcut, one switch to start chats with
  voice, and a lost connection comes back by itself.
- **Ollama** is now a service like the others in Settings, Models: choose which of its models to show, or remove it.
  Every service has a switch. Your Ollama models, chats and default stay as they were. A model you pull from now on
  has to be chosen there.
- **Model services:** add OpenAI, Anthropic, OpenRouter, another Ollama or a similar service in
  Settings, with its key encrypted. The `PA_CLOUD_` settings are gone.
- **Model services** can have a plain `http://` address, for example an Ollama on your network. The page
  warns that the connection isn't encrypted.
- **Instructions** in Settings are all the assistant is told: the default can be edited, replaced and restored.
  What you saved before is kept, below the default. The default now also has rules for using tools.
- **MCP servers** can have an access token, and can be turned off.
- **Chats:** deleting asks first, messages show their time, and replies their model. The assistant
  can tell the time.
- **API documentation** at `/api/docs`.
- **No password needed** on a computer of your own, and an installer for Linux; one for
  Windows is not tested yet.
- **License:** GPL-3.0-only, instead of MIT.

## 2026-12-29

- The first version: chat with local models in Ollama, pictures, MCP tools with approvals, voice,
  backups, staging and production.
