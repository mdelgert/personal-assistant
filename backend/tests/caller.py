"""The page's side of a voice conversation, without a browser or a microphone."""

import json
import threading
import time
import wave
from collections.abc import Callable
from concurrent.futures import CancelledError
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

from personal_assistant import pipecat_setup  # isort: skip

import numpy as np
from anyio import ClosedResourceError, EndOfStream
from fastapi.testclient import TestClient
from pipecat.frames.protobufs import frames_pb2
from starlette.testclient import WebSocketTestSession
from starlette.types import Receive, Scope, Send

from .conftest import BASE_URL
from .test_replies import body, user

assert pipecat_setup
protocol: Any = frames_pb2
RECORDINGS = Path(__file__).parent / "recordings"
RATE = 16000
SOCKET_URL = BASE_URL.replace("http", "ws") + "/api/voice"
PIECE = RATE // 50 * 2
OVER = "test.over"


def recording(name: str) -> bytes:
    with wave.open(str(RECORDINGS / f"{name}.wav")) as file:
        return file.readframes(file.getnframes())


@dataclass
class Call:
    connection: WebSocketTestSession
    ended: threading.Event


class Caller:
    """Sends sound as fast as a microphone would, silence included, and notes what comes back."""

    def __init__(self, client: TestClient, call: Call, voice: str) -> None:
        self.client = client
        self.socket = call.connection
        self.ended = call.ended
        self.voice = voice
        self.said: list[str] = []
        """What the server says it heard."""
        self.messages: list[dict[str, Any]] = []
        self.sound: list[tuple[float, float]] = []
        """When each piece of sound arrived, and how long it is."""
        self.pieces: list[bytes] = []
        self.waiting = b""
        self.lock = threading.Lock()
        self.over = threading.Event()
        self.closed = threading.Event()
        """The server closed the connection. It may still be cleaning up, until `ended`."""
        self.threads = [
            threading.Thread(target=run, daemon=True) for run in (self.send, self.receive)
        ]
        for thread in self.threads:
            thread.start()

    def message(self, kind: str, data: Any) -> None:
        frame = protocol.Frame()
        text = {"id": str(uuid4()), "label": "rtvi-ai", "type": kind, "data": data}
        frame.message.data = json.dumps(text)
        self.socket.send_bytes(frame.SerializeToString())

    def send(self) -> None:
        about = {"library": "test"}
        self.message("client-ready", {"version": "2.0.0", "about": about})
        start, sent = time.monotonic(), 0
        while not self.over.is_set():
            with self.lock:
                piece, self.waiting = self.waiting[:PIECE], self.waiting[PIECE:]
            frame = protocol.Frame()
            frame.audio.audio = piece.ljust(PIECE, b"\0")
            frame.audio.sample_rate = RATE
            frame.audio.num_channels = 1
            self.socket.send_bytes(frame.SerializeToString())
            sent += 1
            time.sleep(max(0, start + sent * PIECE / 2 / RATE - time.monotonic()))

    def receive(self) -> None:
        while True:
            try:
                message = self.socket.receive()
            except ClosedResourceError, EndOfStream, CancelledError:
                return
            if message["type"] == OVER:
                return
            if message["type"] != "websocket.send":
                self.closed.set()
                return
            frame = protocol.Frame.FromString(message["bytes"])
            if frame.WhichOneof("frame") == "audio":
                assert frame.audio.sample_rate == 24000
                seconds = len(frame.audio.audio) / 2 / frame.audio.sample_rate
                self.pieces.append(frame.audio.audio)
                self.sound.append((time.monotonic(), seconds))
            elif frame.WhichOneof("frame") == "message":
                message = json.loads(frame.message.data)
                self.messages.append(message)
                data: dict[str, Any] = message.get("data") or {}
                if message["type"] == "server-message" and data["type"] == "said":
                    self.said.append(data["text"])

    def say(self, name: str, quieter: float = 0) -> None:
        """`quieter` is in decibels."""
        sound = np.frombuffer(recording(name), "<i2") * 10 ** (-quieter / 20)
        with self.lock:
            self.waiting += sound.astype("<i2").tobytes()

    def wait(self, for_what: Callable[[], object], seconds: float = 15) -> None:
        until = time.monotonic() + seconds
        while not for_what():
            assert time.monotonic() < until, (self.said, [m["type"] for m in self.messages])
            time.sleep(0.01)

    def told(self, kind: str) -> list[dict[str, Any]]:
        sent = [m["data"] for m in self.messages if m["type"] == "server-message"]
        return [data for data in sent if data["type"] == kind]

    def ask(self, text: str, model: str | None = None) -> str:
        """What the page does with the words it is given."""
        message = body(user(text, str(uuid4()))) | {"voice": self.voice}
        return self.client.post(
            "/api/chat", json=message | ({"model": model} if model else {})
        ).text

    def close(self) -> None:
        self.over.set()
        self.threads[0].join()
        self.socket.close(1000)
        # The test client would cancel the app part-way through, which a real server never does.
        assert self.ended.wait(10)
        # It must not ask for more once the test client is gone.
        self.threads[1].join(10)
        assert not self.threads[1].is_alive()


def call(
    client: TestClient, more: str = "", url: str = SOCKET_URL, headers: dict[str, str] | None = None
) -> tuple[Call, str]:
    voice = str(uuid4())
    address = f"{url}?id={voice}{more}"
    connection = client.websocket_connect(address, headers=headers or {"origin": BASE_URL})
    app, ended = connection.app, threading.Event()

    async def noted(scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await app(scope, receive, send)
        finally:
            ended.set()
            await send({"type": OVER})

    connection.app = noted
    return Call(connection, ended), voice
