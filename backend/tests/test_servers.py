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
from personal_assistant.backup import Backups
from personal_assistant.notes_server import notes_server
from personal_assistant.settings import Settings
from personal_assistant.starter_routes import DEMO_STARTERS, MOST_STARTERS, STARTERS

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
    expected |= {"has_token": False, "about": "", "state": "ready"}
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


@pytest.mark.parametrize("setting", ["always_allow", "needs_approval", "always_ask", "blocked"])
@pytest.mark.parametrize("trusted", [True, False])
def test_only_the_owner_changes_a_setting(
    settings: Settings, web: WebServer, setting: str, trusted: bool
) -> None:
    def check(client: TestClient) -> None:
        assert client.post("/api/servers/notes/check").json()["state"] == "ready"
        assert set(settings_of(client).values()) == {(setting, True)}

    with client_for(app_for(settings)) as client:
        add(client, f"{web.url}/mcp", trusted=trusted)
        choices = [
            {key: tool[key] for key in ("server", "name", "fingerprint")}
            | {"was": tool["setting"], "setting": setting}
            for tool in tools(client).values()
        ]
        assert client.put("/api/tools", json=choices).status_code == 204
        check(client)
        # Another server with the same tools comes and goes.
        add(client, f"{web.url}/mcp", "other", trusted=True)
        client.delete("/api/servers/other")
        client.put("/api/servers/notes/switch", json={"on": False})
        client.put("/api/servers/notes/switch", json={"on": True})
        check(client)
    # What a deploy does, and then going back to the backup it made.
    if settings.database_url:
        return
    backups = Backups(settings.data_dir)
    name = backups.create()
    with client_for(app_for(settings)) as client:
        check(client)
    backups.restore(name)
    with client_for(app_for(settings)) as client:
        check(client)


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


def test_only_a_trusted_server_has_read_only_tools(client: TestClient, web: WebServer) -> None:
    def read_only() -> set[str]:
        return {name for name, tool in tools(client).items() if tool["read_only"]}

    add(client, f"{web.url}/mcp")
    assert read_only() == set()
    client.delete("/api/servers/notes")
    add(client, f"{web.url}/mcp", trusted=True)
    assert read_only() == {"list_notes", "read_note", "draw_notes", "count_notes", "print_note"}


def test_built_in_servers_can_be_turned_off_removed_and_brought_back(
    settings: Settings, web: WebServer
) -> None:
    def start() -> TestClient:
        models = FakeModels({"first": FunctionModel(stream_function=obedient)})
        return client_for(create_app(settings, models))

    def states(client: TestClient) -> dict[str, str]:
        client.post("/api/servers/notes/check")
        return {server["name"]: server["state"] for server in client.get("/api/servers").json()}

    with start() as client:
        assert states(client)["notes"] == "ready"
        assert add(client, f"{web.url}/mcp").status_code == 409
        client.put("/api/servers/notes/switch", json={"on": False})
        assert "read_note" not in tools(client)
    with start() as client:
        assert states(client)["notes"] == "off"
        client.put("/api/servers/notes/switch", json={"on": True})
        assert "read_note" in tools(client)
        choice = {k: tools(client)["read_note"][k] for k in ("server", "name", "fingerprint")}
        choice |= {"was": "always_allow", "setting": "blocked"}
        assert client.put("/api/tools", json=[choice]).status_code == 204
        assert client.delete("/api/servers/notes").status_code == 204
    with start() as client:
        assert "notes" not in states(client)
        assert client.get("/api/servers/removed").json() == ["notes"]
        # Its name stays taken, or it could not come back.
        assert add(client, f"{web.url}/mcp").status_code == 409
        assert client.post("/api/servers/notes/restore").json()["state"] == "ready"
        assert settings_of(client)["read_note"] == ("always_allow", True)
        assert client.post("/api/servers/notes/restore").status_code == 404
        assert client.get("/api/servers/removed").json() == []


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
    assert visitor.post("/api/servers/notes/restore").status_code == 401


def test_the_demo_kits_starters_are_there_while_their_servers_are(
    client: TestClient, web: WebServer
) -> None:
    def labels(which: str = "starters") -> list[str]:
        return [starter["label"] for starter in client.get("/api/starters").json()[which]]

    always = labels()
    assert len(always) == 5
    add(client, f"{web.url}/mcp", "files")
    assert labels() == [*always, "Read my trip file"]
    add(client, "http://127.0.0.1:9/mcp", "time")
    add(client, f"{web.url}/mcp", "search")
    both = [*always, "Search the web", "Read my trip file", "Search and save"]
    assert labels() == both
    # Saving the default as it is now isn't a choice of the owner's own, so it still follows.
    default = client.get("/api/starters").json()["default"]
    assert client.put("/api/starters", json={"starters": default}).status_code == 200
    client.put("/api/servers/search/switch", json={"on": False})
    assert labels() == [*always, "Read my trip file"]
    # The owner's own are left alone, with or without the servers.
    client.put("/api/starters", json={"starters": default[:6]})
    client.delete("/api/servers/files")
    assert labels() == both[:6]
    assert labels("default") == always


def test_every_default_starter_fits_and_is_in_the_guide() -> None:
    assert len(STARTERS) + len(DEMO_STARTERS) <= MOST_STARTERS
    guide = (Path(__file__).parents[2] / "docs/MCP_TOOL_SERVERS.md").read_text()
    assert [s.prompt for _, s in DEMO_STARTERS if f'"{s.prompt}"' not in guide] == []
