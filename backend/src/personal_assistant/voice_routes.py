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

MODELS = ("parakeet/encoder-model.int8.onnx", "supertonic/onnx/vocoder.onnx")


class VoiceState(BaseModel):
    available: bool


class Voices:
    def __init__(self, folder: Path | None, replies: Replies, speech: Speech | None) -> None:
        self.folder = folder
        self.replies = replies
        self.speech = speech
        self.loading = asyncio.Lock()
        self.session: VoiceSession | None = None

    @property
    def available(self) -> bool:
        if self.speech:
            return True
        return self.folder is not None and all((self.folder / name).is_file() for name in MODELS)

    async def ready(self) -> Speech:
        async with self.loading:
            if self.speech is None:
                assert self.folder  # noqa: S101
                self.speech = await run_sync(load, self.folder)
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


def load(folder: Path) -> Speech:
    from personal_assistant.speech import LocalSpeech

    return LocalSpeech(folder)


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
