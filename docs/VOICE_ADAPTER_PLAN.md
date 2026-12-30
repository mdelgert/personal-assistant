# Sharing the local voice code

Matthew decided this on 2026-12-30. Nothing here has been started.

## Decision

1. Ship personal-assistant first.
2. Then move the local voice code (Pipecat, Whisper or Parakeet, and Kokoro) into a new repository of its
   own. The name is open, for example `assistant-ui-local-voice`. The adapter and protocol are MIT. The
   server that comes with it isn't: see [licensing](#licensing).
3. personal-assistant then depends on that repository for the shared parts: the microphone, playback, and
   the engines that hear and speak.
4. personal-assistant keeps its own call bar and its own way of making a call. What you say goes through
   `/api/chat`, so tools, approvals and saved history work as they do when you type.

**Why not use assistant-ui's voice session in this app:** its `RealtimeVoiceAdapter` expects the voice provider
to write the replies, and refuses normal runs during a call. That would go around our agent, its
permissions and the saved chats. For a voice server that also runs the model, it fits well.

## Order

1. Finish voice and the rest of the first version here.
2. Upgrade assistant-ui to 0.16.x, on or after 2027-01-05.
3. Move the voice code out.
4. Upstream: the issue first, then a pull request if they want one.

## Upstream

Open a feature issue on [assistant-ui](https://github.com/assistant-ui/assistant-ui) before writing any code
meant for them. Their `CONTRIBUTING.md` asks for an issue first for anything that isn't trivial. We found no
contributor agreement (CLA) to sign.

The issue should ask:
- Would they link to the adapter in their voice guide, or want it as a package of theirs?
- Would they let a voice session start a normal chat run? That is what stops this app from using their
  voice session.

It should also say which AI tools helped write the code. They ask for that in pull requests.

Issue: not filed yet. Add the link here.

## Shape

**Adapters**, in TypeScript, with no dependency except assistant-ui:

| Adapter | For | assistant-ui's interface |
|---|---|---|
| `LocalVoiceAdapter` | A whole call | `RealtimeVoiceAdapter` |
| `LocalSpeechAdapter` | Read aloud | `SpeechSynthesisAdapter` |
| `LocalDictationAdapter` | Speaking a message | `DictationAdapter` |

**Protocol**, with a version number, over one WebSocket. Control messages are JSON. Sound is raw 16-bit mono
PCM, 16 kHz from the page and 24 kHz to it.

| Direction | Messages |
|---|---|
| Page to server | `start`, `text`, `interrupt`, `stop`, and sound |
| Server to page | `ready`, `transcript`, `speaking`, `audio.clear`, `text.accepted`, `error`, `ended`, and sound |

**Reference server**: a small Pipecat server, not this app's backend. By default it listens on `127.0.0.1` only
and checks which site the page came from.

## What can be reused

Checked on 2026-12-30. Paths are in this repository.

**As it is, or nearly**

| Code | Change needed |
|---|---|
| `frontend/src/voice/microphone.js` | None |
| `frontend/src/voice/sound.ts` | Add a volume level. Drop the methods only Pipecat's client needs |
| `frontend/src/chat/speech.ts`: `utterance`, `files`, `browserSpeech` | None |
| `frontend/src/chat/useStartWithVoice.ts`: `soundAllowed`, `until` | None |
| `backend/src/personal_assistant/ears.py`, `speech.py`, `gpu.py` | Imports |
| `backend/src/personal_assistant/voice.py`: `Ears`, `Sentence`, `Speaking`, `Mouth`, `Played` | Small |

**Refactor first**

| Code | Why |
|---|---|
| `frontend/src/voice/conversation.ts` | One global call, with our addresses and preferences built in |
| `frontend/src/chat/speech.ts`: `askServer`, `serverSpeech` | Our addresses and preferences |
| `backend/src/personal_assistant/listeners.py`, `listeners.json` | The list of models and the download folders |
| `backend/src/personal_assistant/voice.py`: `Conversation` | Uses our replies, and reads our chat stream with its approvals |
| `backend/src/personal_assistant/voice.py`: `VoiceSession` | Must be given the conversation and message format |

**Tied to this app, so it stays here**

| Code | Why |
|---|---|
| `frontend/src/chat/Voice.tsx` | The button and call bar, our chat and its saved history |
| `frontend/src/chat/useStartWithVoice.ts`: the hook itself | Our chat and preferences |
| `frontend/src/chat/Waveform.tsx` | Needs Pipecat's client |
| `frontend/src/chat/VoiceSettings.tsx`, `ListenerSettings.tsx` | Our Settings |
| `backend/src/personal_assistant/voice_routes.py` | Our API, settings and single owner. How it streams WAV files can be reused |

Sign-in and the check of the page's origin are in `security.py`, apart from the voice code.

## Effort

A rough estimate: about 9 pull requests and 6 to 10 hours of a coding agent's time.

| Part | Pull requests |
|---|---|
| Refactor in this repository | 3 |
| Move out the adapters, protocol and server | 4 |
| Documentation and an example | 2 |

Matthew's approvals and testing with real microphones come on top. Echo and interrupting are the likeliest to take
longer.

## Licensing

This is our reading, not legal advice.

- **Adapter and protocol: MIT**, like assistant-ui, which can't take GPL-3.0-only code. Matthew is the only human author
  in the git history, so he can release his own code under both licenses. A first check of the voice files found
  no other author and no copied blocks. Matthew still has to confirm it, including that no employer or contract has a
  claim.
- **Reference server: GPL-3.0**, because `espeakng-loader` includes eSpeak NG, which is GPL-3.0-or-later.
- **Also GPL:** `phonemizer`, which `kokoro-onnx` always loads, and the x264 and x265 libraries inside `av`, which
  `faster-whisper` needs. Leaving out eSpeak NG alone would not make the server MIT.
- **Parakeet's model is CC-BY-4.0**, so it needs attribution.
- personal-assistant stays GPL-3.0-only. It can use an MIT package.

## The old repository

The plan is to archive `mdelgert/pipecat-voice-assistant`, with a pointer in its README to personal-assistant. This
waits for Matthew's go-ahead.
