"""Opens voice conversations. Everything heavy is loaded when the first one starts."""

import asyncio
import io
import logging
import wave
from collections.abc import AsyncIterator
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any

from anyio.to_thread import run_sync
from fastapi import APIRouter, HTTPException, Query, WebSocket
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, ValidationInfo, field_validator

from personal_assistant.ears import Ears, Listener
from personal_assistant.gpu import Gpu
from personal_assistant.listeners import FILES, NAMES, Choice, Device, Library, runs_on_gpu
from personal_assistant.preferences import Preferences
from personal_assistant.replies import Replies
from personal_assistant.settings import Settings
from personal_assistant.tuning import Tuning
from personal_assistant.voice_names import DEFAULT_VOICE, KINDS, SAMPLE, VOICES

if TYPE_CHECKING:
    from personal_assistant.speech import Speech
    from personal_assistant.voice import Session

log = logging.getLogger("uvicorn.error")

VOICE_FILES = ("kokoro/kokoro-v1.0.onnx", "kokoro/voices-v1.0.bin")
PARAKEET = Choice("parakeet", "cpu")
TURBO = Choice("whisper-large-v3-turbo", "gpu")


class VoiceChoice(BaseModel):
    id: str
    name: str
    kind: str


class ListenerChoice(BaseModel):
    id: str
    name: str
    gpu: bool
    """Whether it can run on the GPU."""
    download: int
    """How many bytes are missing before it can be used."""


class ListenerDownload(BaseModel):
    listener: str
    device: Device
    percent: int
    problem: str
    """Why it failed. Empty while it runs."""


class Listening(BaseModel):
    listener: str
    device: Device
    """The choice for the next voice session."""
    listeners: list[ListenerChoice]
    gpu_problem: str
    """Why the GPU can't be used. Empty if it can."""
    loaded: str
    """What is in memory now, such as "Parakeet on the CPU". Empty before the first session."""
    note: str
    """Why that isn't what was chosen."""
    download: ListenerDownload | None


class ListeningChange(BaseModel):
    listener: str | None = None
    device: Device | None = None


class VoiceState(BaseModel):
    available: bool
    """Whether a voice session can start."""
    speaks: bool
    """Whether it can read aloud."""
    voices: list[VoiceChoice]
    defaults: Tuning
    sample: str
    """What Preview says, unless the owner types something else."""
    listening: Listening


class ReadAloud(Tuning):
    text: str = Field(max_length=200_000)

    @field_validator("voice", "second", mode="before")
    @classmethod
    def still_there(cls, voice: str, about: ValidationInfo) -> str:
        """The page may remember a voice that is gone."""
        return voice if voice in VOICES else DEFAULT_VOICE if about.field_name == "voice" else ""


class Opening(Tuning):
    """How the page opens a voice session."""

    id: str
    """Made up by the page, which sends it along with each chat message."""


class Voices:
    def __init__(
        self,
        settings: Settings,
        preferences: Preferences,
        replies: Replies,
        fake: Any = None,
        transport: Any = None,
    ) -> None:
        """`fake` both listens and speaks, for the tests."""
        if settings.listener and settings.listener not in NAMES:
            raise SystemExit(f"PA_LISTENER must be one of: {', '.join(NAMES)}")
        self.folder = settings.speech_dir
        self.library = Library(settings.speech_dir, settings.data_dir / "speech", transport)
        self.gpu = Gpu()
        self.default = settings.listener
        self.preferences = preferences
        self.replies = replies
        self.fake = fake
        self.ears = Ears(self.load)
        self.speech: Speech | None = None
        self.loading = asyncio.Lock()
        self.starting = asyncio.Lock()
        self.session: Session | None = None
        self.id = ""
        """Which conversation the session is, as its page named it."""
        self.ended = ""
        """The last conversation that ended here, and not because the connection was lost."""

    def load(self, choice: Choice, folder: Path) -> Listener:
        if self.fake:
            return self.fake
        from personal_assistant.speech import load_listener

        return load_listener(choice, folder)

    def find(self, choice: Choice) -> Path | None:
        if self.fake and choice == PARAKEET:
            return Path()
        folder = self.library.find(choice)
        if (
            folder is None
            and runs_on_gpu(choice.listener)
            and self.gpu.installed
            and self.gpu.problem
        ):
            # The GPU is gone. faster-whisper also runs its files on the CPU, so voice stays on.
            folder = self.library.find(Choice(choice.listener, "gpu"))
        return folder

    @property
    def choice(self) -> Choice:
        listener = self.preferences.get("listener") or self.default
        if not listener:
            turbo = not self.gpu.problem and self.find(TURBO)
            listener = (TURBO if turbo else PARAKEET).listener
        return self.on_device(listener, self.preferences.get("listening device"))

    def on_device(self, listener: str, wish: str) -> Choice:
        """On the GPU, unless the owner wants the CPU or the GPU can't be used."""
        gpu = wish != "cpu" and runs_on_gpu(listener) and not self.gpu.problem
        return Choice(listener, "gpu" if gpu else "cpu")

    def choose(self, change: ListeningChange) -> None:
        """Counts from the next session. A model that is missing is downloaded first."""
        listener = change.listener or self.choice.listener
        wish = change.device or self.preferences.get("listening device")
        choice = self.on_device(listener, wish)

        def save() -> None:
            self.preferences.set("listener", listener)
            if change.device:
                self.preferences.set("listening device", change.device)
            self.make_room(choice)

        if self.find(choice):
            self.library.cancel()
            save()
        else:
            self.library.get(choice, save)

    def forget_choice(self) -> None:
        self.library.cancel()
        self.preferences.set("listener", "")
        self.preferences.set("listening device", "")
        self.make_room(self.choice)

    def make_room(self, choice: Choice) -> None:
        """The old one would only take up room. During a session it goes when the next begins."""
        if not self.session and self.ears.using != choice:
            self.ears.unload()

    @property
    def speaks(self) -> bool:
        if self.fake:
            return True
        folder = self.folder
        return folder is not None and all((folder / name).is_file() for name in VOICE_FILES)

    @property
    def available(self) -> bool:
        return self.speaks and self.find(self.choice) is not None

    async def speaker(self) -> Speech:
        """Only what speaks. Reading aloud needs nobody who listens."""
        async with self.loading:
            if self.speech is None:
                self.speech = await run_sync(load_speech, self.ears, self.folder, self.fake)
            return self.speech

    async def ready(self) -> Speech:
        speech = await self.speaker()
        choice = self.choice
        if self.gpu.installed and self.gpu.problem:
            log.warning("Speech runs on the CPU. %s", self.gpu.problem)
        folder = self.find(choice)
        assert folder is not None  # noqa: S101
        await run_sync(self.ears.use, choice, folder)
        return speech

    def listening(self) -> Listening:
        choice, wish = self.choice, self.preferences.get("listening device")
        listeners: list[ListenerChoice] = []
        for listener, name in NAMES.items():
            each = self.on_device(listener, wish)
            size = 0 if self.find(each) else FILES[each.folder].size
            gpu = runs_on_gpu(listener)
            listeners.append(ListenerChoice(id=listener, name=name, gpu=gpu, download=size))
        running = self.library.download
        return Listening(
            listener=choice.listener,
            device=choice.device,
            listeners=listeners,
            gpu_problem=self.gpu.problem,
            loaded=str(self.ears.using or ""),
            note=self.ears.note,
            download=running
            and ListenerDownload(
                listener=running.choice.listener,
                device=running.choice.device,
                percent=min(100, 100 * running.done // running.size),
                problem=running.problem,
            ),
        )

    async def talk(
        self, socket: WebSocket, voice_id: str, tuning: Tuning, testing: bool = False
    ) -> None:
        async with self.starting:
            # There is one owner, so a new conversation ends the one left open elsewhere. That comes
            # first, because the next one may need another model.
            if self.session:
                # Before its connection closes, because its page then asks at once.
                self.ended = self.id
                await self.stop()
            speech = await self.ready()
            from personal_assistant.voice import MicrophoneTest, VoiceSession

            if testing:
                session = MicrophoneTest(socket, speech, tuning)
            else:
                session = VoiceSession(socket, speech, tuning, self.replies)
                self.replies.voices[voice_id] = session.conversation
            self.session = session
        self.id = voice_id
        try:
            await session.run()
        finally:
            self.replies.voices.pop(voice_id, None)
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


def load_speech(ears: Ears, folder: Path | None, fake: Any) -> Speech:
    from personal_assistant.speech import Kokoro, Speech

    if fake:
        return Speech(ears, fake)
    assert folder  # noqa: S101
    return Speech(ears, Kokoro(folder / "kokoro"))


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
        return VoiceState(
            available=voices.available,
            speaks=voices.speaks,
            voices=choices,
            defaults=Tuning(),
            sample=SAMPLE,
            listening=voices.listening(),
        )

    @router.put("/voice/listening")
    def choose(change: ListeningChange) -> Listening:  # pyright: ignore[reportUnusedFunction]
        if change.listener and change.listener not in NAMES:
            raise HTTPException(404, "There is no such listener")
        voices.choose(change)
        return voices.listening()

    @router.delete("/voice/listening")
    def forget() -> Listening:  # pyright: ignore[reportUnusedFunction]
        """Back to the listener that fits this computer."""
        voices.forget_choice()
        return voices.listening()

    @router.post("/voice/read", response_class=StreamingResponse)
    async def read_aloud(request: ReadAloud) -> StreamingResponse:  # pyright: ignore[reportUnusedFunction]
        """One WAV file for each sentence, one after another, each sent as soon as it is ready."""
        if not voices.speaks:
            raise HTTPException(404, "Voice needs its speech models")
        speech = await voices.speaker()
        from personal_assistant.aloud import aloud

        async def sentences() -> AsyncIterator[bytes]:
            for sentence in aloud(request.text):
                if sound := await run_sync(speech.say, sentence, request):
                    yield as_wav(sound, speech.says_at)

        return StreamingResponse(sentences(), media_type="application/octet-stream")

    @router.get("/voice/ended/{id}")
    def ended(id: str) -> bool:  # pyright: ignore[reportUnusedFunction]
        """Whether the conversation is over. Otherwise the page may connect again."""
        return voices.is_over(id)

    @router.websocket("/voice")
    async def talk(  # pyright: ignore[reportUnusedFunction]
        socket: WebSocket, opening: Annotated[Opening, Query()]
    ) -> None:
        if not voices.available or opening.id in voices.replies.voices:
            await socket.close(1008)
            return
        await socket.accept()
        await voices.talk(socket, opening.id, opening)

    @router.websocket("/voice/test")
    async def test(  # pyright: ignore[reportUnusedFunction]
        socket: WebSocket, opening: Annotated[Opening, Query()]
    ) -> None:
        """Tells the page what the microphone picks up. It ends a voice session, like a new one."""
        if not voices.available:
            await socket.close(1008)
            return
        await socket.accept()
        await voices.talk(socket, opening.id, opening, testing=True)

    return router
