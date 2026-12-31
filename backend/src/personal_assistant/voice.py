"""A conversation by voice: Pipecat listens, and speaks the chat's own replies.

    microphone -> voice detection -> speech to text -> Conversation -> text to speech -> speaker

What was said goes to the page, which sends it like any typed message. So there is one agent, one
set of permissions and one saved chat, and nothing said aloud can answer an approval.
"""

# Pipecat leaves the types of some arguments out.
# pyright: reportUnknownMemberType=false

import logging
from collections.abc import AsyncGenerator, Sequence
from contextlib import suppress
from dataclasses import dataclass, field
from typing import Any

from personal_assistant import pipecat_setup  # isort: skip

from anyio.to_thread import run_sync
from fastapi import WebSocket
from pipecat.audio.utils import exp_smoothing
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.audio.vad.vad_analyzer import VADParams
from pipecat.audio.volume import AudioVolumeTracker
from pipecat.frames.frames import (
    ErrorFrame,
    Frame,
    InputAudioRawFrame,
    InterruptionFrame,
    OutputAudioRawFrame,
    TranscriptionFrame,
    TTSAudioRawFrame,
    TTSSpeakFrame,
    UserStartedSpeakingFrame,
    UserStoppedSpeakingFrame,
    VADParamsUpdateFrame,
    VADUserStartedSpeakingFrame,
    VADUserStoppedSpeakingFrame,
)
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineParams, PipelineWorker
from pipecat.processors.audio.vad_processor import VADProcessor
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.processors.frameworks.rtvi.frames import (
    RTVIClientMessageFrame,
    RTVIServerMessageFrame,
)
from pipecat.serializers.protobuf import ProtobufFrameSerializer
from pipecat.services.settings import STTSettings, TTSSettings
from pipecat.services.stt_service import SegmentedSTTService
from pipecat.services.tts_service import TTSService
from pipecat.transports.websocket.fastapi import FastAPIWebsocketParams, FastAPIWebsocketTransport
from pipecat.turns.user_turn_processor import UserTurnProcessor
from pipecat.utils.time import time_now_iso8601
from pipecat.workers.runner import WorkerRunner
from pydantic import ValidationError

from personal_assistant.aloud import Script, Sentence
from personal_assistant.replies import Replies, Reply
from personal_assistant.speech import HEARS_AT, Speech
from personal_assistant.tuning import Tuning

assert pipecat_setup  # noqa: S101
log = logging.getLogger(__name__)

PAGE_RATE = 24000
"""Pipecat's client for the page doesn't pass on the rate of the sound. It expects this one."""
IDLE_SECONDS = 600
"""The conversation ends after this long without a word."""

ASK_ON_SCREEN = "I need your approval for that. Please answer on the screen."
ANSWER_ON_SCREEN = "There is a question for you. Please answer on the screen."
WENT_WRONG = "Sorry, something went wrong. The details are on the screen."


def detection(tuning: Tuning) -> VADParams:
    """When sound counts as speech. Written out, so that an update of Pipecat can't change it."""
    return VADParams(
        confidence=0.7,
        min_volume=tuning.quietest,
        start_secs=tuning.shortest,
        stop_secs=tuning.pause,
    )


class Ears(SegmentedSTTService):
    def __init__(self, speech: Speech) -> None:
        super().__init__(sample_rate=HEARS_AT, settings=STTSettings(model="local", language=None))
        self.speech = speech

    @property
    def wants_wav_segments(self) -> bool:
        return False

    async def run_stt(self, audio: bytes) -> AsyncGenerator[Frame | None]:
        if text := await run_sync(self.speech.hear, audio):
            yield TranscriptionFrame(text, "owner", time_now_iso8601())


@dataclass
class Speaking:
    """One reply being read aloud."""

    chat_id: str
    reply: Reply
    script: Script = field(default_factory=Script)
    sentences: list[Sentence] = field(default_factory=list[Sentence])
    played: float = 0

    def heard(self) -> int:
        """How much of the text has been said aloud, in whole words."""
        left = self.played
        for sentence in self.sentences:
            if sentence.seconds is None:
                return sentence.start
            if left < sentence.seconds:
                if sentence.shown and left:
                    # The owner sees what this points at, so keep all of the code or table.
                    left = 0
                    continue
                size = sentence.end - sentence.start
                near = sentence.start + int(size * left / sentence.seconds)
                words = self.script.text[sentence.start : near + 1]
                return sentence.start + max(words.rfind(" "), words.rfind("\n"), 0)
            left -= sentence.seconds
        return self.sentences[-1].end if self.sentences else 0


class Tuned(FrameProcessor):
    """Knows the owner's settings, and follows them when the page sends new ones."""

    def __init__(self, tuning: Tuning) -> None:
        super().__init__()
        self.tuning = tuning

    async def tell_page(self, **message: Any) -> None:
        await self.push_frame(RTVIServerMessageFrame(message))

    async def tune(self, wanted: Any) -> None:
        """The voice counts from the next sentence."""
        with suppress(ValidationError):
            before, self.tuning = self.tuning, Tuning.model_validate(wanted)
            if detection(before) != (now := detection(self.tuning)):
                # It also forgets that someone is speaking, so only if something changed.
                await self.push_frame(VADParamsUpdateFrame(now), FrameDirection.UPSTREAM)


class Conversation(Tuned):
    def __init__(self, replies: Replies, tuning: Tuning) -> None:
        super().__init__(tuning)
        self.replies = replies
        self.words: list[str] = []
        self.listening = False
        """Whether the owner's turn goes on, so more words may come."""
        self.speaking: Speaking | None = None

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)
        match frame:
            case TranscriptionFrame():
                self.words.append(frame.text)
                # The end of the turn waits for a slow listener, and can then overtake its words.
                if not self.listening:
                    await self.pass_on()
            case UserStartedSpeakingFrame():
                self.listening = True
            case InterruptionFrame():
                await self.push_frame(frame, direction)
                await self.cut_off()
                return
            case RTVIClientMessageFrame(type="hush") if self.speaking:
                # The reply goes on, and stays whole: the owner reads the rest.
                self.speaking = None
                await self.broadcast_interruption()
            case RTVIClientMessageFrame(type="tuning"):
                await self.tune(frame.data)
            case UserStoppedSpeakingFrame():
                self.listening = False
                await self.pass_on()
            case _:
                pass
        await self.push_frame(frame, direction)

    async def pass_on(self) -> None:
        if self.words:
            text, self.words = " ".join(self.words), []
            await self.tell_page(type="said", text=text)

    async def cut_off(self) -> None:
        """The owner spoke over the reply. Stop it, and keep only what they heard."""
        speaking, self.speaking = self.speaking, None
        if speaking is None:
            return
        heard = speaking.heard()
        if speaking.reply.finished and heard >= len(speaking.script.text.rstrip()):
            return
        await self.replies.cut(speaking.chat_id, speaking.reply, heard)
        await self.tell_page(type="interrupted", chat=speaking.chat_id, reply=speaking.reply.id)

    # The reply calls these.

    async def begin(self, chat_id: str, reply: Reply) -> None:
        if self.speaking:
            # The owner typed or clicked instead, so they were reading. Only stop the sound.
            await self.broadcast_interruption()
        self.speaking = Speaking(chat_id, reply)

    async def written(self, reply: Reply, chunk: dict[str, Any]) -> None:
        speaking = self.speaking
        if speaking is None or speaking.reply is not reply:
            return
        match chunk["type"]:
            case "text-delta":
                speaking.script.text += chunk["delta"]
                await self.speak(speaking)
            case "text-end":
                speaking.script.text += "\n"
                await self.speak(speaking, done=True)
            case "tool-approval-request":
                await self.announce(speaking, ASK_ON_SCREEN)
            case "data-question":
                await self.announce(speaking, ANSWER_ON_SCREEN)
            case "error":
                await self.announce(speaking, WENT_WRONG)
            case _:
                pass

    async def speak(self, speaking: Speaking, done: bool = False) -> None:
        while sentence := speaking.script.next(done):
            speaking.sentences.append(sentence)
            if sentence.words:
                await self.push_frame(TTSSpeakFrame(sentence.words, append_to_context=False))
            else:
                sentence.seconds = 0

    async def announce(self, speaking: Speaking, text: str) -> None:
        end = speaking.script.at = len(speaking.script.text)
        speaking.sentences.append(Sentence(end, end, text))
        await self.push_frame(TTSSpeakFrame(text, append_to_context=False))


class Mouth(TTSService):
    def __init__(self, speech: Speech, conversation: Conversation) -> None:
        super().__init__(
            sample_rate=speech.says_at,
            push_start_frame=True,
            push_stop_frames=True,
            settings=TTSSettings(model="local", voice="local", language=None),
        )
        self.speech = speech
        self.conversation = conversation

    async def run_tts(self, text: str, context_id: str) -> AsyncGenerator[Frame | None]:
        speaking = self.conversation.speaking
        sound = await run_sync(self.speech.say, text, self.conversation.tuning)
        if speaking is None or speaking is not self.conversation.speaking:
            return
        # Sentences are made into sound one at a time and in order.
        waiting = next(each for each in speaking.sentences if each.seconds is None)
        waiting.seconds = len(sound) / 2 / self.speech.says_at
        if sound:
            yield TTSAudioRawFrame(sound, self.speech.says_at, 1, context_id=context_id)


class Played(FrameProcessor):
    """Comes after the speaker, which passes sound on once it has been sent."""

    def __init__(self, conversation: Conversation) -> None:
        super().__init__()
        self.conversation = conversation

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)
        if isinstance(frame, OutputAudioRawFrame) and (speaking := self.conversation.speaking):
            speaking.played += len(frame.audio) / 2 / frame.sample_rate
        await self.push_frame(frame, direction)


class HeardInTest(Ears):
    async def run_stt(self, audio: bytes) -> AsyncGenerator[Frame | None]:
        # Also without words: then a noise was taken for speech.
        text = await run_sync(self.speech.hear, audio)
        yield RTVIServerMessageFrame({"type": "heard", "text": text})


class Meter(Tuned):
    """Shows the page how loud it is and what counts as speech, the way voice detection sees it."""

    EVERY = 5
    """Pieces of sound, of 20 ms each."""
    SMOOTHING = 0.13
    """Voice detection has 0.2 for each 32 ms."""

    def __init__(self, tuning: Tuning) -> None:
        super().__init__(tuning)
        self.volume = AudioVolumeTracker()
        self.level = 0.0
        self.pieces = 0

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)
        match frame:
            case InputAudioRawFrame():
                self.volume.update(frame.audio, frame.sample_rate)
                self.level = exp_smoothing(self.volume.volume, self.level, self.SMOOTHING)
                self.pieces += 1
                if self.pieces % self.EVERY == 0:
                    level = round(self.level, 3)
                    await self.tell_page(type="level", level=level, limit=self.tuning.quietest)
            case VADUserStartedSpeakingFrame():
                await self.tell_page(type="speech", on=True)
            case VADUserStoppedSpeakingFrame():
                await self.tell_page(type="speech", on=False)
            case RTVIClientMessageFrame(type="tuning"):
                await self.tune(frame.data)
            case _:
                pass
        await self.push_frame(frame, direction)


class Session:
    """Sound from the page, through voice detection, to whatever is done with it."""

    def __init__(
        self,
        socket: WebSocket,
        tuning: Tuning,
        parts: Sequence[FrameProcessor],
        after_speaker: Sequence[FrameProcessor],
    ) -> None:
        transport = FastAPIWebsocketTransport(
            socket,
            FastAPIWebsocketParams(
                serializer=ProtobufFrameSerializer(),
                audio_in_enabled=True,
                audio_out_enabled=True,
                # security.py has checked where the request comes from.
                allowed_origins=[],
            ),
        )
        self.was_silent = False
        pipeline = Pipeline(
            [
                transport.input(),
                VADProcessor(vad_analyzer=SileroVADAnalyzer(params=detection(tuning))),
                *parts,
                transport.output(),
                *after_speaker,
            ]
        )
        self.worker = PipelineWorker(
            pipeline,
            params=PipelineParams(audio_in_sample_rate=HEARS_AT, audio_out_sample_rate=PAGE_RATE),
            enable_rtvi=True,
            idle_timeout_secs=IDLE_SECONDS,
        )

        @transport.event_handler("on_client_disconnected")
        async def left(*_: Any) -> None:  # pyright: ignore[reportUnusedFunction]
            await self.stop()

        @self.worker.event_handler("on_idle_timeout")
        async def silent(*_: Any) -> None:  # pyright: ignore[reportUnusedFunction]
            self.was_silent = True

        @self.worker.event_handler("on_pipeline_error")
        async def failed(_: Any, error: ErrorFrame) -> None:  # pyright: ignore[reportUnusedFunction]
            # Its message can hold what was said.
            log.warning("Voice failed: %s", type(error.exception).__name__)

    async def run(self) -> None:
        runner = WorkerRunner(handle_sigint=False)
        await runner.add_workers(self.worker)
        await runner.run()

    async def stop(self) -> None:
        await self.worker.cancel()


class VoiceSession(Session):
    def __init__(self, socket: WebSocket, speech: Speech, tuning: Tuning, replies: Replies) -> None:
        self.conversation = conversation = Conversation(replies, tuning)
        parts = [Ears(speech), UserTurnProcessor(), conversation, Mouth(speech, conversation)]
        super().__init__(socket, tuning, parts, [Played(conversation)])


class MicrophoneTest(Session):
    """Only listens. Nothing reaches a chat, and nothing is kept."""

    def __init__(self, socket: WebSocket, speech: Speech, tuning: Tuning) -> None:
        super().__init__(socket, tuning, [HeardInTest(speech), Meter(tuning)], [])
