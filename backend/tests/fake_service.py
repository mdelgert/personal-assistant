"""Ollama and model services, by address, for httpx2.MockTransport."""

import json
import time
from collections.abc import Iterator
from typing import Any

import httpx2

KEY = "secret-service-key"
LOCAL = {"name": "z", "details": {"context_length": 9000}, "capabilities": ["completion"]}
STREAM = {"content-type": "text/event-stream"}


def openai_stream(text: str) -> str:
    def chunk(delta: dict[str, Any], finish: str | None = None) -> str:
        data = {
            "id": "1",
            "object": "chat.completion.chunk",
            "created": 1,
            "model": "big",
            "provider": "someone",
            "choices": [{"index": 0, "delta": delta, "finish_reason": finish}],
        }
        return f"data: {json.dumps(data)}\n\n"

    said = chunk({"role": "assistant", "content": text}) + chunk({}, "stop")
    return said + "data: [DONE]\n\n"


def anthropic_stream(text: str) -> str:
    message: dict[str, Any] = {
        "id": "1",
        "type": "message",
        "role": "assistant",
        "model": "big",
        "content": [],
        "stop_reason": None,
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }
    events: list[dict[str, Any]] = [
        {"type": "message_start", "message": message},
        {
            "type": "content_block_start",
            "index": 0,
            "content_block": {"type": "text", "text": ""},
        },
        {
            "type": "content_block_delta",
            "index": 0,
            "delta": {"type": "text_delta", "text": text},
        },
        {"type": "content_block_stop", "index": 0},
        {
            "type": "message_delta",
            "delta": {"stop_reason": "end_turn", "stop_sequence": None},
            "usage": {"output_tokens": 2},
        },
        {"type": "message_stop"},
    ]
    return "".join(f"event: {each['type']}\ndata: {json.dumps(each)}\n\n" for each in events)


SMALL_MODEL = b"model " * 1000


class SlowModel(httpx2.SyncByteStream):
    """Takes long enough to see how far it is."""

    def __iter__(self) -> Iterator[bytes]:
        for piece in range(3):
            time.sleep(0.7)
            yield SMALL_MODEL[piece * 2000 : (piece + 1) * 2000]


class Service:
    def __init__(self) -> None:
        self.status = 200
        """Of an answer to a chat."""
        self.ollama = True
        self.asked: list[httpx2.Request] = []
        """The chats."""

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        if request.url.host == "127.0.0.1":
            if not self.ollama:
                raise httpx2.ConnectError("Nobody there")
            models = [LOCAL] if request.url.path == "/api/tags" else []
            return httpx2.Response(200, json={"models": models})
        if request.url.host == "huggingface.co":
            return httpx2.Response(200, stream=SlowModel())
        if request.url.host == "down.example":
            raise httpx2.ConnectError(f"No route for {KEY}")
        sent = request.headers.get("x-api-key") or request.headers.get("authorization", "")
        path = request.url.path
        # OpenRouter shows its models to anyone.
        if sent.removeprefix("Bearer ") != KEY and path != "/api/v1/models":
            return httpx2.Response(401, json={"error": {"message": f"Bad key {sent}"}})
        if path in {"/api/tags", "/api/ps"}:
            # A proxy can show only the part of Ollama that works like OpenAI.
            return httpx2.Response(404)
        if path.endswith("/key"):
            return httpx2.Response(200, json={"data": {}})
        if path.endswith("/models"):
            return httpx2.Response(200, json={"data": [{"id": "small"}, {"id": "lab/big"}]})
        self.asked.append(request)
        if self.status != 200:
            return httpx2.Response(self.status, json={"error": {"message": f"Bad key {KEY}"}})
        speak = anthropic_stream if path == "/v1/messages" else openai_stream
        return httpx2.Response(200, text=speak("From afar"), headers=STREAM)
