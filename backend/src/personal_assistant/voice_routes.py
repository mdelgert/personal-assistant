"""Opens voice conversations. Everything heavy is loaded when the first one starts."""

import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

from anyio.to_thread import run_sync
from fastapi import APIRouter, WebSocket
from pydantic import BaseModel

from personal_assistant.replies import Replies

if TYPE_CHECKING:
    from personal_assistant.speech import Speech
    from personal_assistant.voice import VoiceSession

VOICE_FILES = ("kokoro/kokoro-v1.0.onnx", "kokoro/voices-v1.0.bin")
LISTENERS = {"parakeet": "parakeet/encoder-model.int8.onnx"} | {
    name: f"{name}/onnx/encoder_model_int8.onnx"
    for name in ("whisper-base", "whisper-small", "whisper-large-v3-turbo")
}


class VoiceState(BaseModel):
    available: bool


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

    async def talk(self, socket: WebSocket, voice_id: str) -> None:
        speech = await self.ready()
        from personal_assistant.voice import VoiceSession

        # There is one owner, so a new conversation ends the one left open elsewhere.
        await self.stop()
        self.session = session = VoiceSession(socket, speech, self.replies)
        self.replies.voices[voice_id] = session.conversation
        try:
            await session.run()
        finally:
            del self.replies.voices[voice_id]
            if self.session is session:
                self.session = None

    async def stop(self) -> None:
        if self.session:
            await self.session.stop()


def load(folder: Path, listener: str) -> Speech:
    from personal_assistant.speech import LocalSpeech

    return LocalSpeech(folder, listener)


def voice_routes(voices: Voices) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/voice")
    def state() -> VoiceState:  # pyright: ignore[reportUnusedFunction]
        return VoiceState(available=voices.available)

    @router.websocket("/voice")
    async def talk(socket: WebSocket, id: str) -> None:  # pyright: ignore[reportUnusedFunction]
        """`id` is made up by the page, which sends it along with each chat message."""
        if not voices.available or id in voices.replies.voices:
            await socket.close(1008)
            return
        await socket.accept()
        await voices.talk(socket, id)

    return router
