"""Voice without a browser: recorded speech goes in, and the tests look at what comes back.

Voice detection and turn taking are the real ones. The two speech models are too large for the
test image, so fakes stand in for them. scripts/try-voice.sh uses the real ones.
"""

import asyncio
import io
import threading
import time
import wave
from collections.abc import AsyncIterator, Generator, Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import numpy as np
import pytest
from fastapi.testclient import TestClient
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel
from starlette.websockets import WebSocketDisconnect
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from personal_assistant.agent import INSTRUCTIONS
from personal_assistant.aloud import CODE, TABLE, Script
from personal_assistant.api import create_app
from personal_assistant.chats import keep_heard
from personal_assistant.connectors import Server
from personal_assistant.settings import Settings
from personal_assistant.speech import Kokoro, Pronunciation
from personal_assistant.tuning import Tuning
from personal_assistant.voice import Speaking, VoiceSession, detection
from personal_assistant.voice_names import DEFAULT_VOICE

from .caller import SOCKET_URL, Caller, call
from .conftest import BASE_URL, PASSWORD
from .fake_models import FakeModels
from .fake_speech import FakeSpeech
from .test_connectors import Notes, server, wait_for_tools, waiting
from .test_replies import client_for

__all__ = ["server"]

SENTENCES = [f"This is sentence number {number}. " for number in range(1, 9)]

EXAMPLE = "Here it is.\n\n```python\napp = FastAPI()\n```\n\n| a | b |\n| - | - |\n\nIt is short."


class Talker:
    """Writes the sentences one by one, and the last only when it may."""

    def __init__(self) -> None:
        self.finish = threading.Event()
        self.finish.set()
        self.instructions: list[str | None] = []

    async def __call__(
        self, messages: list[ModelMessage], info: AgentInfo
    ) -> AsyncIterator[str | DeltaToolCalls]:
        self.instructions.append(info.instructions)
        asked = str(messages[-1].parts[-1].content)  # type: ignore[union-attr]
        if asked.startswith("Delete"):
            yield {0: DeltaToolCall("notes_delete_note", '{"name": "garage"}', tool_call_id="1")}
            return
        if asked == "Code":
            for start in range(0, len(EXAMPLE), 7):
                yield EXAMPLE[start : start + 7]
            return
        if asked == "Fail":
            raise RuntimeError("the model is down")
        for sentence in SENTENCES[:-1]:
            yield sentence
        # Set from another thread.
        while not self.finish.is_set():  # noqa: ASYNC110
            await asyncio.sleep(0.01)
        yield SENTENCES[-1]


@pytest.fixture
def speech() -> FakeSpeech:
    return FakeSpeech()


@pytest.fixture
def talker() -> Talker:
    return Talker()


@pytest.fixture
def client(
    settings: Settings, server: Notes, speech: FakeSpeech, talker: Talker
) -> Iterator[TestClient]:
    models = FakeModels({"first": FunctionModel(stream_function=talker)})
    app = create_app(settings, models, [Server("notes", True, server.connect)], speech)
    with client_for(app) as client:
        wait_for_tools(client)
        yield client


@contextmanager
def conversation(client: TestClient) -> Generator[Caller]:
    connecting, voice = call(client)
    with connecting.connection:
        caller = Caller(client, connecting, voice)
        try:
            yield caller
        finally:
            caller.close()


def saved(client: TestClient) -> list[str]:
    messages: list[dict[str, Any]] = client.get("/api/chats/chat-1").json()["messages"]
    return ["".join(p.get("text", "") for p in message["parts"]) for message in messages]


def test_it_hears_a_question_and_starts_to_speak_before_the_reply_is_finished(
    client: TestClient, speech: FakeSpeech, talker: Talker
) -> None:
    talker.finish.clear()
    with conversation(client) as caller:
        caller.say("question")
        caller.wait(lambda: caller.said)
        assert set(caller.said[0].split()) == {"words"}
        asking = threading.Thread(target=caller.ask, args=(caller.said[0],))
        asking.start()
        caller.wait(lambda: caller.sound)
        assert asking.is_alive()
        talker.finish.set()
        asking.join()
        caller.wait(lambda: len(speech.spoken) == len(SENTENCES))
    assert speech.spoken == [sentence.strip() for sentence in SENTENCES]
    assert "read aloud" in str(talker.instructions[0])
    # Ending the conversation isn't an interruption. The whole reply stays.
    assert saved(client) == [caller.said[0], "".join(SENTENCES)]


def test_a_slow_listener_loses_no_words(client: TestClient, speech: FakeSpeech) -> None:
    # Longer than the wait for the end of a turn, like Whisper on a busy CPU.
    speech.slowness = 3
    with conversation(client) as caller:
        for number in range(1, 4):
            caller.say("question")
            caller.wait(lambda wanted=number: len(caller.said) >= wanted, 10)
            assert set(caller.said[-1].split()) == {"words"}


@pytest.mark.parametrize("still_writing", [True, False])
def test_talking_over_a_reply_stops_it_and_keeps_only_what_was_heard(
    client: TestClient, talker: Talker, still_writing: bool
) -> None:
    if still_writing:
        talker.finish.clear()
    with conversation(client) as caller:
        asking = threading.Thread(target=caller.ask, args=("Go on",))
        asking.start()
        caller.wait(lambda: sum(seconds for _, seconds in caller.sound) > 1.5)
        caller.say("stop")
        caller.wait(lambda: caller.told("interrupted"))
        stopped = time.monotonic()
        played = sum(seconds for _, seconds in caller.sound)
        asking.join()
        _, reply = saved(client)
        caller.wait(lambda: caller.said)
    # A sentence takes a second, so this is how many were heard.
    assert SENTENCES[0] in reply
    assert "".join(SENTENCES).startswith(reply)
    assert abs(len(reply) / len(SENTENCES[0]) - played) < 0.5
    assert max(when for when, _ in caller.sound) < stopped + 0.1
    [told] = caller.told("interrupted")
    assert told["chat"] == "chat-1"


def test_a_tool_call_waits_for_the_screen_whatever_is_said(
    client: TestClient, server: Notes, speech: FakeSpeech
) -> None:
    speech.word = "yes"
    with conversation(client) as caller:
        caller.ask("Delete the garage note")
        caller.wait(lambda: speech.spoken)
        assert "answer on the screen" in speech.spoken[0]
        assert len(waiting(client)) == 1
        caller.say("question")
        caller.wait(lambda: caller.said)
        assert not server.path.exists()
        caller.ask(caller.said[0])
    assert not server.path.exists()


def test_a_failed_reply_is_not_silent(client: TestClient, speech: FakeSpeech) -> None:
    with conversation(client) as caller:
        caller.ask("Fail")
        caller.wait(lambda: speech.spoken)
        assert "went wrong" in speech.spoken[0]


def test_a_message_from_outside_the_conversation_is_not_read_aloud(
    client: TestClient, speech: FakeSpeech, talker: Talker
) -> None:
    with conversation(client) as caller:
        caller.voice = "another"
        caller.ask("Hello")
    assert speech.spoken == []
    assert "read aloud" not in str(talker.instructions[0])


def test_a_new_conversation_ends_the_one_before(client: TestClient) -> None:
    with conversation(client) as first:
        first.wait(lambda: first.messages)
        with conversation(client) as second:
            first.threads[1].join(5)
            assert not first.threads[1].is_alive()
            second.wait(lambda: second.messages)


@pytest.mark.parametrize("origin", [None, "http://evil.test", "http://localhost:9999"])
def test_another_site_cannot_open_a_conversation(client: TestClient, origin: str | None) -> None:
    headers = {"origin": origin} if origin else {}
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect(f"{SOCKET_URL}?id=a", headers=headers),
    ):
        pass


@pytest.mark.parametrize(
    ("sender", "origin", "opens"),
    [
        ("192.0.2.3", "https://pa.example", True),
        ("192.0.2.3", "https://evil.example", False),
        ("192.0.2.3", "http://pa.example", False),
        ("192.0.2.99", "https://pa.example", False),
    ],
)
def test_a_conversation_through_an_https_proxy(
    settings: Settings, speech: FakeSpeech, sender: str, origin: str, opens: bool
) -> None:
    app = create_app(replace(settings, allowed_hosts=frozenset({"pa.example"})), speech=speech)
    behind: Any = ProxyHeadersMiddleware(app, trusted_hosts="192.0.2.3")  # pyright: ignore[reportArgumentType]
    headers = {"x-forwarded-proto": "https"}
    with TestClient(
        behind, base_url="http://pa.example", client=(sender, 1), headers=headers
    ) as client:
        signed_in = client.post("/api/sign-in", json={"password": PASSWORD})
        cookie = signed_in.headers["set-cookie"].split(";")[0]
        connecting, voice = call(
            client, url="ws://pa.example/api/voice", headers={"origin": origin, "cookie": cookie}
        )
        if opens:
            with connecting.connection:
                caller = Caller(client, connecting, voice)
                caller.wait(lambda: caller.messages)
                caller.close()
        else:
            with pytest.raises(WebSocketDisconnect), connecting.connection:
                pass


def test_a_stranger_cannot_open_a_conversation(client: TestClient) -> None:
    client.cookies.clear()
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect(f"{SOCKET_URL}?id=a", headers={"origin": BASE_URL}),
    ):
        pass


def test_voice_is_off_without_the_speech_models(settings: Settings, tmp_path: Path) -> None:
    for folder in (None, tmp_path):
        with client_for(create_app(replace(settings, speech_dir=folder))) as client:
            assert client.get("/api/voice").json()["available"] is False
            with (
                pytest.raises(WebSocketDisconnect),
                client.websocket_connect(f"{SOCKET_URL}?id=a", headers={"origin": BASE_URL}),
            ):
                pass


def test_the_chosen_voice_speaks(client: TestClient, speech: FakeSpeech) -> None:
    connecting, voice = call(client, "&voice=bf_emma&second=af_sky&share=60&speed=1.5")
    with connecting.connection:
        caller = Caller(client, connecting, voice)
        caller.ask("Count")
        caller.wait(lambda: bool(caller.sound))
        chosen = Tuning(voice="bf_emma", second="af_sky", share=60, speed=1.5)
        assert speech.tuning.model_dump(include=set(Tuning.model_fields)) == chosen.model_dump()
        # Saved during the conversation. Something the server doesn't know changes nothing.
        caller.message("client-message", {"t": "tuning", "d": {"voice": "am_puck"}})
        caller.message("client-message", {"t": "tuning", "d": {"voice": "nobody"}})
        caller.wait(lambda: caller.ask("Go on") and speech.tuning == Tuning(voice="am_puck"))
        caller.close()
    for wrong in ("voice=nobody", "second=nobody", "speed=9", "share=101"):
        with (
            pytest.raises(WebSocketDisconnect),
            client.websocket_connect(f"{SOCKET_URL}?id=a&{wrong}", headers={"origin": BASE_URL}),
        ):
            pass


def test_quiet_voices_are_ignored_unless_it_is_more_sensitive(client: TestClient) -> None:
    def silent(caller: Caller) -> bool:
        caller.say("question", quieter=25)
        caller.say("question", quieter=100)
        caller.wait(lambda: not caller.waiting)
        return not caller.said

    with conversation(client) as caller:
        assert silent(caller)
        # Someone at the microphone is still heard, also when they speak softly.
        caller.say("question", quieter=10)
        caller.wait(lambda: caller.said)
        caller.said.clear()
        # Saved during the conversation.
        caller.message("client-message", {"t": "tuning", "d": {"sensitivity": 90}})
        caller.say("question", quieter=25)
        caller.wait(lambda: caller.said)
        caller.said.clear()
        caller.message("client-message", {"t": "tuning", "d": {"sensitivity": 10}})
        assert silent(caller)


def test_the_microphone_test_shows_what_counts_as_speech(
    client: TestClient, speech: FakeSpeech
) -> None:
    connecting, voice = call(client, url=f"{SOCKET_URL}/test")
    with connecting.connection:
        caller = Caller(client, connecting, voice)
        caller.say("question", quieter=25)
        caller.say("question", quieter=100)
        caller.wait(lambda: not caller.waiting)
        assert not caller.told("speech") and not caller.told("heard")
        faint = max(told["level"] for told in caller.told("level"))
        caller.message("client-message", {"t": "tuning", "d": {"sensitivity": 90}})
        caller.say("question", quieter=25)
        caller.wait(lambda: caller.told("heard"))
        assert [told["on"] for told in caller.told("speech")] == [True, False]
        assert caller.told("level")[-1]["limit"] == 0.45 < faint < 0.7
        # A noise that counted as speech, but holds no words.
        speech.word = ""
        caller.say("question")
        caller.wait(lambda: len(caller.told("heard")) > 1)
        assert [told["text"] for told in caller.told("heard")] == ["words", ""]
        assert not caller.said and not caller.sound
        caller.close()
    assert client.get("/api/chats").json() == []


def test_a_stranger_cannot_test_the_microphone(client: TestClient) -> None:
    client.cookies.clear()
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect(f"{SOCKET_URL}/test?id=a", headers={"origin": BASE_URL}),
    ):
        pass


def test_what_counts_as_speech_is_written_out() -> None:
    assert detection(Tuning()).model_dump() == {
        "confidence": 0.7,
        "min_volume": 0.7,
        "start_secs": 0.3,
        "stop_secs": 0.5,
    }


def test_kokoro_gets_the_blend_and_the_speed() -> None:
    asked: list[tuple[Any, float]] = []

    class Model:
        def get_voice_style(self, name: str) -> Any:
            return np.full(2, {"bf_emma": 10.0, "af_sky": 20.0}[name])

        def create(self, sounds: str, voice: Any, speed: float, **_: Any) -> Any:
            asked.append((voice.tolist(), speed))
            return np.zeros(1), 24000

    kokoro = Kokoro.__new__(Kokoro)
    kokoro.pronunciation = Pronunciation()
    kokoro.model = Model()
    kokoro.say("Hello", Tuning(voice="bf_emma", second="af_sky", share=70, speed=1.5))
    kokoro.say("Hello", Tuning(voice="bf_emma"))
    assert asked == [([13, 13], 1.5), ([10, 10], 1)]


def test_a_reply_is_read_aloud_by_the_sentence(client: TestClient, speech: FakeSpeech) -> None:
    text = "# Milk\n\nIt costs **3.5** dollars. See [the shop](https://shop.example).\n\n---\n\nBye"
    answer = client.post("/api/voice/read", json={"text": text, "voice": "bf_emma"})
    assert speech.spoken == ["Milk", "It costs 3.5 dollars.", "See the shop.", "Bye"]
    assert speech.tuning.voice == "bf_emma"
    files = [b"RIFF" + rest for rest in answer.content.split(b"RIFF")[1:]]
    assert len(files) == 4
    for file in files:
        # The page finds the end of each file with this.
        assert int.from_bytes(file[4:8], "little") + 8 == len(file)
        with wave.open(io.BytesIO(file)) as sound:
            assert (sound.getframerate(), sound.getnframes()) == (speech.says_at, speech.says_at)
    client.post("/api/voice/read", json={"text": "Hi", "voice": "old", "second": "old"})
    assert (speech.tuning.voice, speech.tuning.second) == (DEFAULT_VOICE, "")


def test_only_text_that_was_heard_is_kept() -> None:
    call = ToolCallPart("notes_read", {})
    before = ModelResponse([TextPart("Before")], run_id="other")
    messages: list[ModelMessage] = [
        before,
        ModelResponse([TextPart("Let me look."), call], run_id="reply"),
        ModelResponse([TextPart("You need milk and eggs.")], run_id="reply"),
    ]
    whole = keep_heard(messages, "reply", 1000)
    assert whole == messages
    some = keep_heard(messages, "reply", 13 + 8)
    assert [m.parts for m in some if isinstance(m, ModelResponse)] == [
        before.parts,
        [TextPart("Let me look."), call],
        [TextPart("You need")],
    ]
    none = keep_heard(messages, "reply", 0)
    assert [m.parts for m in none if isinstance(m, ModelResponse)] == [before.parts, [call]]


def test_the_owners_instructions_replace_the_default(
    client: TestClient, talker: Talker, visitor: TestClient
) -> None:
    default = INSTRUCTIONS

    def saved(text: str) -> str:
        shown = client.put("/api/instructions", json={"text": text}).json()
        assert shown == client.get("/api/instructions").json()
        assert shown["default"] == default
        return shown["text"]

    def told() -> str:
        with conversation(client) as caller:
            caller.say("question")
            caller.wait(lambda: caller.said)
            caller.ask(caller.said[0])
        return str(talker.instructions[-1])

    assert client.get("/api/instructions").json() == {"text": default, "default": default}
    assert saved(" Use metric units. ") == "Use metric units."
    spoken = told()
    assert "helpful" not in spoken
    assert spoken.index("Use metric units.") < spoken.index("read aloud")
    assert saved("  ") == default
    spoken = told()
    assert "metric" not in spoken
    assert spoken.index(default) < spoken.index("read aloud")
    assert client.put("/api/instructions", json={"text": "x" * 6001}).status_code == 422
    assert visitor.get("/api/instructions").status_code == 401
    assert visitor.put("/api/instructions", json={"text": "x"}).status_code == 401


def test_code_and_tables_are_shown_and_not_read(client: TestClient, speech: FakeSpeech) -> None:
    said = ["Here it is.", CODE, TABLE, "It is short."]
    with conversation(client) as caller:
        caller.ask("Code")
        caller.wait(lambda: len(speech.spoken) == len(said))
    assert speech.spoken == said
    assert saved(client) == ["Code", EXAMPLE]
    speech.spoken.clear()
    client.post("/api/voice/read", json={"text": EXAMPLE})
    assert speech.spoken == said


def test_talking_over_the_line_about_code_keeps_the_code() -> None:
    script = Script(EXAMPLE)
    speaking = Speaking("chat", cast(Any, None), script)
    while sentence := script.next(done=True):
        sentence.seconds = 1 if sentence.words else 0
        speaking.sentences.append(sentence)
    speaking.played = 1.5
    assert EXAMPLE[: speaking.heard()].endswith("app = FastAPI()\n```\n")


def test_hush_silences_the_reply_but_keeps_all_of_it(
    client: TestClient, speech: FakeSpeech, talker: Talker
) -> None:
    talker.finish.clear()
    with conversation(client) as caller:
        caller.say("question")
        caller.wait(lambda: caller.said)
        asking = threading.Thread(target=caller.ask, args=(caller.said[0],))
        asking.start()
        caller.wait(lambda: caller.sound)
        caller.message("client-message", {"t": "hush"})
        caller.wait(lambda: any(m["type"] == "bot-stopped-speaking" for m in caller.messages))
        spoken = len(speech.spoken)
        talker.finish.set()
        asking.join()
        time.sleep(0.5)
        assert len(speech.spoken) == spoken < len(SENTENCES)
        # The next reply is spoken again.
        caller.ask("And now?")
        caller.wait(lambda: len(speech.spoken) == spoken + len(SENTENCES))
    assert saved(client)[:2] == [caller.said[0], "".join(SENTENCES)]


def test_the_page_knows_whether_it_may_connect_again(client: TestClient) -> None:
    def over(caller: Caller) -> bool:
        return client.get(f"/api/voice/ended/{caller.voice}").json()

    with conversation(client) as lost:
        pass
    assert not over(lost)
    with conversation(client) as first, conversation(client) as second:
        assert first.ended.wait(10)
        assert over(first) and not over(second)


def test_a_conversation_is_over_before_its_connection_closes(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The page asks at once. Told otherwise, it would take the conversation back."""
    run = VoiceSession.run

    async def slow_to_clean_up(self: VoiceSession) -> None:
        await run(self)
        await asyncio.sleep(1)

    monkeypatch.setattr(VoiceSession, "run", slow_to_clean_up)
    with conversation(client) as first, conversation(client):
        assert first.closed.wait(10)
        assert not first.ended.is_set()
        assert client.get(f"/api/voice/ended/{first.voice}").json()
