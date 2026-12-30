import json
import time
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic_ai.models.function import FunctionModel
from starlette.datastructures import Headers
from starlette.responses import Response
from starlette.types import Receive, Scope, Send

from personal_assistant import connectors
from personal_assistant.api import create_app
from personal_assistant.notes_server import notes_server
from personal_assistant.settings import Settings

from .fake_models import FakeModels
from .oauth_server import WebServer, running
from .test_connectors import obedient, tools
from .test_replies import body, client_for, user


@pytest.fixture
def web(tmp_path: Path) -> Iterator[WebServer]:
    app = notes_server(tmp_path / "web-notes.json").streamable_http_app()
    with running(lambda _: app) as server:
        yield server


def app_for(settings: Settings) -> FastAPI:
    models = FakeModels({"first": FunctionModel(stream_function=obedient)})
    return create_app(replace(settings, environment="production"), models, [])


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with client_for(app_for(settings)) as client:
        yield client


def add(client: TestClient, url: str, name: str = "notes", trusted: bool = False) -> Any:
    return client.post("/api/servers", json={"name": name, "url": url, "trusted": trusted})


def settings_of(client: TestClient) -> dict[str, tuple[str, bool]]:
    return {name: (tool["setting"], tool["reviewed"]) for name, tool in tools(client).items()}


def test_a_server_can_be_added_used_and_removed(client: TestClient, web: WebServer) -> None:
    assert client.get("/api/servers").json() == []
    added = add(client, f"{web.url}/mcp")
    expected = {"name": "notes", "url": f"{web.url}/mcp", "trusted": False}
    expected |= {"has_token": False, "state": "ready"}
    assert (added.status_code, added.json()) == (201, expected)
    # Nobody vouched for it, so even its read-only tools ask.
    assert settings_of(client)["read_note"] == ("needs_approval", False)
    assert (
        "tool-approval-request"
        in client.post("/api/chat", json=body(user('read_note {"name": "shopping"}'))).text
    )
    assert len(client.get("/api/chats/chat-1/approvals").json()) == 1
    assert client.delete("/api/servers/notes").status_code == 204
    assert client.get("/api/servers").json() == []
    assert tools(client) == {}
    assert client.get("/api/chats/chat-1/approvals").json() == []


def test_a_trusted_server_is_believed_once(client: TestClient, web: WebServer) -> None:
    add(client, f"{web.url}/mcp", trusted=True)
    assert settings_of(client)["read_note"] == ("always_allow", True)
    assert settings_of(client)["delete_note"] == ("always_ask", True)
    assert settings_of(client)["tidy_notes"] == ("needs_approval", False)
    reply = client.post("/api/chat", json=body(user('read_note {"name": "shopping"}')))
    assert "milk and eggs" in reply.text


def test_a_removed_server_leaves_no_settings_for_the_next_one(
    client: TestClient, web: WebServer
) -> None:
    add(client, f"{web.url}/mcp", trusted=True)
    assert settings_of(client)["read_note"] == ("always_allow", True)
    client.delete("/api/servers/notes")
    add(client, f"{web.url}/mcp")
    assert settings_of(client)["read_note"] == ("needs_approval", False)


def test_one_that_fails_does_not_stop_the_others(client: TestClient, web: WebServer) -> None:
    started = time.monotonic()
    broken = add(client, "http://127.0.0.1:9/mcp", "broken")
    assert (broken.status_code, broken.json()["state"]) == (201, "failing")
    assert add(client, f"{web.url}/mcp", trusted=True).json()["state"] == "ready"
    assert client.post("/api/servers/broken/check").json()["state"] == "failing"
    reply = client.post("/api/chat", json=body(user('read_note {"name": "shopping"}')))
    assert "milk and eggs" in reply.text
    assert time.monotonic() - started < 10


def test_servers_and_settings_survive_a_restart(settings: Settings, web: WebServer) -> None:
    with client_for(app_for(settings)) as client:
        add(client, f"{web.url}/mcp", trusted=True)
        before = settings_of(client)
    with client_for(app_for(settings)) as client:
        assert [server["name"] for server in client.get("/api/servers").json()] == ["notes"]
        assert client.post("/api/servers/notes/check").json()["state"] == "ready"
        assert settings_of(client) == before


def test_a_server_that_comes_back_is_found(
    settings: Settings, web: WebServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(connectors, "RETRY_SECONDS", 0.01)
    monkeypatch.setattr(connectors, "REFRESH_SECONDS", 1000)
    working = connectors.StreamableHttpTransport

    def refuse(url: str) -> None:
        raise ConnectionError(url)

    monkeypatch.setattr(connectors, "StreamableHttpTransport", refuse)
    with client_for(app_for(settings)) as client:
        assert add(client, f"{web.url}/mcp").json()["state"] == "failing"
        monkeypatch.setattr(connectors, "StreamableHttpTransport", working)
        for _ in range(500):
            if client.get("/api/servers").json()[0]["state"] == "ready":
                return
            time.sleep(0.01)
    raise AssertionError("The server was never asked again")


@pytest.mark.parametrize(
    ("name", "url"),
    [
        ("notes", "file:///etc/passwd"),
        ("notes", "python -m http.server"),
        ("notes", "https://me:secret@example.com/mcp"),
        ("notes", "https:///mcp"),
        ("notes", "https://example.com:x/mcp"),
        ("My notes", "https://example.com/mcp"),
        ("a_b", "https://example.com/mcp"),
        ("", "https://example.com/mcp"),
    ],
)
def test_bad_names_and_addresses_are_refused(client: TestClient, name: str, url: str) -> None:
    refused = add(client, url, name)
    assert refused.status_code == 422
    assert "secret" not in json.dumps(refused.json()["detail"][0]["msg"])
    assert client.get("/api/servers").json() == []


def test_names_are_used_once_and_built_in_servers_stay(settings: Settings, web: WebServer) -> None:
    models = FakeModels({"first": FunctionModel(stream_function=obedient)})
    with client_for(create_app(settings, models)) as client:
        assert add(client, f"{web.url}/mcp").status_code == 409
        assert client.delete("/api/servers/notes").status_code == 404
        assert client.post("/api/servers/notes/check").status_code == 404
        assert [server["url"] for server in client.get("/api/servers").json()] == [None, None]


def test_visitors_get_nothing(visitor: TestClient) -> None:
    assert visitor.get("/api/servers").status_code == 401
    assert add(visitor, "https://example.com/mcp").status_code == 401
    assert visitor.delete("/api/servers/notes").status_code == 401


TOKEN = "secret-server-token"  # noqa: S105


@pytest.fixture
def guarded(tmp_path: Path) -> Iterator[WebServer]:
    """Lets in only requests with the token."""
    app = notes_server(tmp_path / "web-notes.json").streamable_http_app()

    async def door(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and Headers(scope=scope).get("authorization") != (
            f"Bearer {TOKEN}"
        ):
            return await Response(status_code=401)(scope, receive, send)
        await app(scope, receive, send)

    with running(lambda _: door) as server:
        yield server


def test_a_token_opens_a_server_and_stays_secret(settings: Settings, guarded: WebServer) -> None:
    url = f"{guarded.url}/mcp"
    new = {"name": "notes", "url": url, "trusted": True, "token": TOKEN}
    with client_for(app_for(settings)) as client:
        assert add(client, url, "without").json()["state"] != "ready"
        added = client.post("/api/servers", json=new)
        assert (added.json()["state"], added.json()["has_token"]) == ("ready", True)
        assert TOKEN not in added.text + client.get("/api/servers").text
    for file in settings.data_dir.rglob("*"):
        assert file.is_dir() or TOKEN.encode() not in file.read_bytes()
    with client_for(app_for(settings)) as client:
        assert client.post("/api/servers/notes/check").json()["state"] == "ready"
        reply = client.post("/api/chat", json=body(user('read_note {"name": "shopping"}')))
        assert "milk and eggs" in reply.text


def test_a_token_is_not_sent_unencrypted(client: TestClient) -> None:
    new = {"name": "far", "url": "http://example.com/mcp", "token": TOKEN}
    refused = client.post("/api/servers", json=new)
    assert refused.status_code == 422
    assert client.get("/api/servers").json() == []


def test_a_server_can_be_turned_off_and_on(settings: Settings, web: WebServer) -> None:
    def switch(client: TestClient, on: bool) -> str:
        return client.put("/api/servers/notes/switch", json={"on": on}).json()["state"]

    ask = body(user('delete_note {"name": "garage"}'))
    with client_for(app_for(settings)) as client:
        add(client, f"{web.url}/mcp", trusted=True)
        before = settings_of(client)
        assert "tool-approval-request" in client.post("/api/chat", json=ask).text
        assert switch(client, False) == "off"
        assert tools(client) == {}
        assert client.get("/api/chats/chat-1/approvals").json() == []
        assert client.post("/api/servers/notes/check").json()["state"] == "off"
    with client_for(app_for(settings)) as client:
        assert client.get("/api/servers").json()[0]["state"] == "off"
        assert switch(client, True) == "ready"
        assert settings_of(client) == before


def test_turning_a_server_off_needs_the_owner(visitor: TestClient) -> None:
    assert visitor.put("/api/servers/notes/switch", json={"on": False}).status_code == 401
