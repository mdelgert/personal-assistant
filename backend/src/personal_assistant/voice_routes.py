"""Opens voice conversations. Everything heavy is loaded when the first one starts."""

import asyncio
import io
import wave
from collections.abc import AsyncIterator
from pathlib import Path
from typing import TYPE_CHECKING

from anyio.to_thread import run_sync
from fastapi import APIRouter, HTTPException, Response, WebSocket
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from personal_assistant.replies import Replies
from personal_assistant.voice_names import DEFAULT_VOICE, KINDS, PREVIEW, VOICES

if TYPE_CHECKING:
    from personal_assistant.speech import Speech
    from personal_assistant.voice import VoiceSession

VOICE_FILES = ("kokoro/kokoro-v1.0.onnx", "kokoro/voices-v1.0.bin")
LISTENERS = {"parakeet": "parakeet/encoder-model.int8.onnx"} | {
    name: f"{name}/onnx/encoder_model_int8.onnx"
    for name in ("whisper-base", "whisper-small", "whisper-large-v3-turbo")
}


class VoiceChoice(BaseModel):
    id: str
    name: str
    kind: str


class VoiceState(BaseModel):
    available: bool
    voices: list[VoiceChoice]
    default: str


class ReadAloud(BaseModel):
    text: str = Field(max_length=200_000)
    voice: str = DEFAULT_VOICE


class Voices:
    def __init__(
        self, folder: Path | None, listener: str, replies: Replies, speech: Speech | None
    ) -> None:
        if listener not in LISTENERS:
            raise SystemExit(f"PA_LISTENER must be one of: {', '.join(LISTENERS)}")
        self.folder = folder
        self.listener = listener
        self.replies = replies
        self.speech = speech
        self.loading = asyncio.Lock()
        self.session: VoiceSession | None = None
        self.id = ""
        """Which conversation the session is, as its page named it."""
        self.ended = ""
        """The last conversation that ended here, and not because the connection was lost."""

    @property
    def available(self) -> bool:
        if self.speech:
            return True
        files = (*VOICE_FILES, LISTENERS[self.listener])
        return self.folder is not None and all((self.folder / name).is_file() for name in files)

    async def ready(self) -> Speech:
        async with self.loading:
            if self.speech is None:
                assert self.folder  # noqa: S101
                self.speech = await run_sync(load, self.folder, self.listener)
            return self.speech

    async def talk(self, socket: WebSocket, voice_id: str, voice: str) -> None:
        speech = await self.ready()
        from personal_assistant.voice import VoiceSession

        # There is one owner, so a new conversation ends the one left open elsewhere.
        if self.session:
            # Before its connection closes, because its page then asks at once.
            self.ended = self.id
            await self.stop()
        self.session = session = VoiceSession(socket, speech, voice, self.replies)
        self.id = voice_id
        self.replies.voices[voice_id] = session.conversation
        try:
            await session.run()
        finally:
            del self.replies.voices[voice_id]
            if session.was_silent:
                self.ended = voice_id
            if self.session is session:
                self.session = None

    def is_over(self, voice_id: str) -> bool:
        silent = self.id == voice_id and self.session is not None and self.session.was_silent
        return silent or self.ended == voice_id

    async def stop(self) -> None:
        if self.session:
            await self.session.stop()


def load(folder: Path, listener: str) -> Speech:
    from personal_assistant.speech import LocalSpeech

    return LocalSpeech(folder, listener)


def as_wav(sound: bytes, rate: int) -> bytes:
    file = io.BytesIO()
    with wave.open(file, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(sound)
    return file.getvalue()


def voice_routes(voices: Voices) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/voice")
    def state() -> VoiceState:  # pyright: ignore[reportUnusedFunction]
        choices = [
            VoiceChoice(id=voice, name=voice[3:].title(), kind=KINDS[kind])
            for voice, kind in VOICES.items()
        ]
        return VoiceState(available=voices.available, voices=choices, default=DEFAULT_VOICE)

    @router.get("/voice/preview/{voice}")
    async def preview(voice: str) -> Response:  # pyright: ignore[reportUnusedFunction]
        if voice not in VOICES or not voices.available:
            raise HTTPException(404, "There is no such voice")
        speech = await voices.ready()
        sound = await run_sync(speech.say, PREVIEW, voice)
        return Response(as_wav(sound, speech.says_at), media_type="audio/wav")

    @router.post("/voice/read", response_class=StreamingResponse)
    async def read_aloud(request: ReadAloud) -> StreamingResponse:  # pyright: ignore[reportUnusedFunction]
        """One WAV file for each sentence, one after another, each sent as soon as it is ready."""
        if not voices.available:
            raise HTTPException(404, "Voice needs its speech models")
        # The page may remember a voice that is gone.
        voice = request.voice if request.voice in VOICES else DEFAULT_VOICE
        speech = await voices.ready()
        from personal_assistant.voice import aloud

        async def sentences() -> AsyncIterator[bytes]:
            for sentence in aloud(request.text):
                if sound := await run_sync(speech.say, sentence, voice):
                    yield as_wav(sound, speech.says_at)

        return StreamingResponse(sentences(), media_type="application/octet-stream")

    @router.get("/voice/ended/{id}")
    def ended(id: str) -> bool:  # pyright: ignore[reportUnusedFunction]
        """Whether the conversation is over. Otherwise the page may connect again."""
        return voices.is_over(id)

    @router.websocket("/voice")
    async def talk(  # pyright: ignore[reportUnusedFunction]
        socket: WebSocket, id: str, voice: str = DEFAULT_VOICE
    ) -> None:
        """`id` is made up by the page, which sends it along with each chat message."""
        if not voices.available or id in voices.replies.voices or voice not in VOICES:
            await socket.close(1008)
            return
        await socket.accept()
        await voices.talk(socket, id, voice)

    return router
