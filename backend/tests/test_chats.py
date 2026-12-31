import asyncio
import json
import sqlite3
import threading
from collections.abc import AsyncIterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel

from personal_assistant.api import create_app
from personal_assistant.chats import browser_messages
from personal_assistant.models import ModelInfo, ModelsUnavailable, OllamaModels
from personal_assistant.providers import Provider
from personal_assistant.settings import Settings

from .fake_models import FakeModels
from .test_replies import body, client_for, events, reply_in, user


def follow_ups(_: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    messages = ["More?", " Why  so? ", "More?", "", "x" * 200, "How?", "When?"]
    return ModelResponse(parts=[TextPart(json.dumps({"messages": messages}))])


def model(name: str) -> Model:
    async def answer(_: list[ModelMessage], __: AgentInfo) -> AsyncIterator[str]:
        yield f"from {name}"

    return FunctionModel(follow_ups, stream_function=answer)


@pytest.fixture
def client(settings: Settings) -> TestClient:
    models = {name: model(name) for name in ("first", "second")}
    return client_for(create_app(settings, FakeModels(models)))


def ask(client: TestClient, text: str = "one", **extra: Any) -> str:
    return client.post("/api/chat", json={**body(user(text)), **extra}).text


def only_chat(client: TestClient) -> dict[str, Any]:
    [chat] = client.get("/api/chats").json()
    return chat


def messages(client: TestClient) -> list[dict[str, Any]]:
    return client.get("/api/chats/chat-1").json()["messages"]


def test_chat_is_renamed_pinned_and_archived_separately(client: TestClient) -> None:
    ask(client)
    assert only_chat(client).items() >= {"title": "one", "pinned": False, "archived": False}.items()
    client.patch("/api/chats/chat-1", json={"title": "  Lunch "})
    client.patch("/api/chats/chat-1", json={"pinned": True})
    client.patch("/api/chats/chat-1", json={"archived": True})
    # A later reply changes none of it.
    ask(client, "two")
    expected = {"title": "Lunch", "pinned": True, "archived": True, "model": "ollama/first"}
    assert only_chat(client).items() >= expected.items()
    assert client.patch("/api/chats/chat-1", json={"title": " "}).status_code == 422


def test_deleting_a_chat_removes_its_messages(settings: Settings, client: TestClient) -> None:
    ask(client)
    ask(client, "two")
    # Asking again keeps the replaced answer as a branch, which has to go too.
    ask(client, "two", trigger="regenerate-message", messageId="any")
    client.put(
        "/api/chats/chat-1/feedback",
        json={"reply_id": messages(client)[1]["id"], "rating": "positive"},
    )
    assert client.delete("/api/chats/chat-1").status_code == 204
    assert client.get("/api/chats/chat-1").status_code == 404
    assert client.get("/api/chats").json() == []
    for name in ("conversations.db", "app.db"):
        with closing(sqlite3.connect(settings.data_dir / name)) as connection:
            tables = [t for (t,) in connection.execute("SELECT name FROM sqlite_schema")]
            for table in tables:
                if table.startswith("conversation") or table == "feedback":
                    kind = "SELECT type FROM sqlite_schema WHERE name = ?"
                    if connection.execute(kind, (table,)).fetchone() == ("table",):
                        count = connection.execute(f"SELECT count(*) FROM {table}")  # noqa: S608
                        assert count.fetchone() == (0,), table


@pytest.mark.parametrize(
    ("method", "path", "sent"),
    [
        ("PATCH", "", {"title": "x"}),
        ("DELETE", "", None),
        ("PUT", "/feedback", {"reply_id": "x", "rating": "positive"}),
    ],
)
def test_unknown_chat(client: TestClient, method: str, path: str, sent: object) -> None:
    assert client.request(method, f"/api/chats/none{path}", json=sent).status_code == 404


def test_a_chat_keeps_the_model_it_was_given(client: TestClient) -> None:
    assert [m["name"] for m in client.get("/api/models").json()] == [
        "ollama/first",
        "ollama/second",
    ]
    assert reply_in(ask(client)) == "from first"
    # A page from before Ollama was a service still asks for the short name.
    assert reply_in(ask(client, "two", model="second")) == "from second"
    assert only_chat(client)["model"] == "ollama/second"
    assert reply_in(ask(client, "three")) == "from second"
    refused = client.post("/api/chat", json={**body(user("four")), "model": "gpt-cloud"})
    assert refused.status_code == 422
    assert len(messages(client)) == 6


def test_reply_has_the_same_id_and_usage_live_and_after_a_reload(client: TestClient) -> None:
    live = events(ask(client))
    [start] = [e["messageId"] for e in live if e["type"] == "start"]
    metadata: dict[str, Any] = {}
    for event in live:
        if event["type"] == "message-metadata":
            metadata |= event["messageMetadata"]
    reply = messages(client)[1]
    assert reply["id"] == start
    assert metadata["usage"]["totalTokens"] > metadata["usage"]["outputTokens"] > 0
    assert reply["metadata"]["usage"] == metadata["usage"]
    assert reply["metadata"]["custom"] == metadata["custom"]
    assert reply["metadata"]["custom"]["model"].startswith("function:")
    asked = messages(client)[0]["metadata"]["custom"]["at"]
    assert asked <= reply["metadata"]["custom"]["at"]


def test_feedback_is_kept(client: TestClient) -> None:
    ask(client)
    reply = messages(client)[1]["id"]
    path = "/api/chats/chat-1/feedback"
    for rating in ("positive", "negative"):
        sent = {"reply_id": reply, "rating": rating}
        assert client.put(path, json=sent).status_code == 204
        assert messages(client)[1]["metadata"]["submittedFeedback"] == {"type": rating}
    assert client.put(path, json={"reply_id": "x", "rating": "positive"}).status_code == 404


def test_suggestions_are_cleaned(client: TestClient) -> None:
    ask(client)
    found = client.post("/api/chats/chat-1/suggestions").json()
    assert found == {"suggestions": ["More?", "Why so?", "How?"]}
    assert client.post("/api/chats/none/suggestions").json() == {"suggestions": []}


def test_a_reply_in_any_chat_goes_before_suggestions(settings: Settings) -> None:
    thinking, stopped = threading.Event(), threading.Event()

    async def slow(_: list[ModelMessage], __: AgentInfo) -> ModelResponse:
        thinking.set()
        try:
            await asyncio.sleep(10)
        finally:
            stopped.set()
        raise AssertionError("nothing stopped it")

    async def answer(_: list[ModelMessage], __: AgentInfo) -> AsyncIterator[str]:
        yield "fine"

    models = FakeModels({"first": FunctionModel(slow, stream_function=answer)})
    with client_for(create_app(settings, models)) as client, ThreadPoolExecutor() as pool:
        ask(client)
        waiting = pool.submit(client.post, "/api/chats/chat-1/suggestions")
        assert thinking.wait(5)
        assert "fine" in ask(client, "two", id="chat-2")
        assert stopped.is_set()
        assert waiting.result(5).json() == {"suggestions": []}


def test_failed_suggestions_give_none(settings: Settings) -> None:
    async def answer(_: list[ModelMessage], __: AgentInfo) -> AsyncIterator[str]:
        yield "fine"

    def broken(_: list[ModelMessage], __: AgentInfo) -> ModelResponse:
        raise RuntimeError("the model is down")

    models = FakeModels({"first": FunctionModel(broken, stream_function=answer)})
    client = client_for(create_app(settings, models))
    ask(client)
    assert client.post("/api/chats/chat-1/suggestions").json() == {"suggestions": []}


def test_a_reply_with_tool_calls_is_one_message() -> None:
    call = ToolCallPart("clock", {}, tool_call_id="c1")
    returned = ToolReturnPart("clock", "noon", tool_call_id="c1")
    shown = browser_messages(
        [
            ModelResponse(parts=[TextPart("Looking"), call], run_id="r1"),
            ModelRequest(parts=[returned], run_id="r1"),
            # The owner had to allow the call, which started another run.
            ModelResponse(parts=[TextPart("Noon")], run_id="r2"),
            ModelRequest(parts=[UserPromptPart("And now?")], run_id="r3"),
            ModelResponse(parts=[TextPart("Next")], run_id="r3"),
        ]
    )
    assert [(m.role, m.id) for m in shown if m.role == "assistant"] == [
        ("assistant", "r2"),
        ("assistant", "r3"),
    ]
    kinds = [part.type for part in shown[0].parts]
    assert kinds == ["text", "tool-clock", "step-start", "text"]


INSTALLED = {
    "models": [
        {"name": "z", "details": {"context_length": 9000}, "capabilities": ["completion"]},
        {"name": "a", "details": {"context_length": 8000}, "capabilities": ["completion"]},
        {"name": "embed", "details": {"context_length": 1}, "capabilities": ["embedding"]},
    ]
}


def ollama(transport: httpx2.MockTransport) -> OllamaModels:
    service = Provider("ollama", "ollama", "http://ollama/v1")
    return OllamaModels(service, httpx2.AsyncClient(transport=transport))


def test_ollama_models_are_listed_with_the_context_in_use() -> None:
    running = [[{"name": "a", "context_length": 100}], []]

    def answer(request: httpx2.Request) -> httpx2.Response:
        assert request.url.host == "ollama"
        if request.url.path == "/api/tags":
            return httpx2.Response(200, json=INSTALLED)
        return httpx2.Response(200, json={"models": running.pop(0)})

    models = ollama(httpx2.MockTransport(answer))
    expected = [ModelInfo(name="z", context=9000), ModelInfo(name="a", context=100)]
    # Ollama unloads a model after a few minutes. Its context is still known.
    for _ in range(2):
        assert asyncio.run(models.available()) == expected


@pytest.mark.parametrize("answer", [httpx2.Response(500), httpx2.Response(200, json={})])
def test_ollama_that_fails_is_reported(answer: httpx2.Response, settings: Settings) -> None:
    transport = httpx2.MockTransport(lambda _: answer)
    models = ollama(transport)
    with pytest.raises(ModelsUnavailable):
        asyncio.run(models.available())
    client = client_for(create_app(settings, models))
    assert client.get("/api/models").status_code == 503
    assert client.post("/api/chat", json=body(user("one"))).status_code == 503
