import json
import logging
from dataclasses import replace
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient

from personal_assistant.api import create_app
from personal_assistant.settings import Settings

from .conftest import BASE_URL, PASSWORD
from .fake_service import KEY, Service

ADDRESS = "https://models.example/v1"
ADDED = {"name": "work", "kind": "compatible", "url": ADDRESS, "key": KEY}


def client_for(settings: Settings, service: Service) -> TestClient:
    settings = replace(settings, model="z")
    app = create_app(settings, transport=httpx2.MockTransport(service))
    client = TestClient(app, base_url=BASE_URL)
    assert client.post("/api/sign-in", json={"password": PASSWORD}).status_code == 204
    return client


@pytest.fixture
def service() -> Service:
    return Service()


@pytest.fixture
def client(settings: Settings, service: Service) -> TestClient:
    return client_for(settings, service)


def add(client: TestClient, models: list[str], **changes: str) -> None:
    new = {**ADDED, **changes}
    assert client.post("/api/providers", json=new).status_code == 201
    chosen = client.put(f"/api/providers/{new['name']}/models", json={"models": models})
    assert chosen.json()["models"] == models


def ask(client: TestClient, model: str | None = None, chat: str = "a") -> Any:
    message = {"id": "m", "role": "user", "parts": [{"type": "text", "text": "Hello"}]}
    body = {"id": chat, "trigger": "submit-message", "messages": [message], "model": model}
    return client.post("/api/chat", json=body)


def names(client: TestClient) -> list[tuple[str, bool]]:
    return [(each["name"], each["cloud"]) for each in client.get("/api/models").json()]


@pytest.mark.parametrize(
    ("kind", "url", "asked"),
    [
        ("openai", "", "https://api.openai.com/v1/chat/completions"),
        ("anthropic", "", "https://api.anthropic.com/v1/messages"),
        ("openrouter", "", "https://openrouter.ai/api/v1/chat/completions"),
        ("ollama", "https://box.example", "https://box.example/v1/chat/completions"),
        ("ollama", "http://192.168.1.20:11434", "http://192.168.1.20:11434/v1/chat/completions"),
        ("compatible", "http://box.lan/v1", "http://box.lan/v1/chat/completions"),
        ("compatible", ADDRESS, f"{ADDRESS}/chat/completions"),
    ],
)
def test_each_kind_of_service_answers(
    client: TestClient, service: Service, kind: str, url: str, asked: str
) -> None:
    add(client, ["lab/big"], kind=kind, url=url)
    assert client.get("/api/providers/work/models").json() == ["lab/big", "small"]
    assert names(client) == [("z", False), ("work/lab/big", True)]
    assert "From afar" in ask(client, "work/lab/big").text
    [request] = service.asked
    assert str(request.url).split("?")[0] == asked
    assert json.loads(request.content)["model"] == "lab/big"
    assert client.get("/api/chats").json()[0]["model"] == "work/lab/big"
    # Suggestions come from a model on this computer.
    client.post("/api/chats/a/suggestions")
    assert len(service.asked) == 1


def test_a_key_is_encrypted_and_never_sent_to_the_page(
    client: TestClient, settings: Settings, service: Service
) -> None:
    added = client.post("/api/providers", json=ADDED)
    assert added.json() == {
        "name": "work",
        "kind": "compatible",
        "url": ADDRESS,
        "has_key": True,
        "models": [],
    }
    assert KEY not in client.get("/api/providers").text
    for file in settings.data_dir.rglob("*"):
        assert file.is_dir() or KEY.encode() not in file.read_bytes()
    secret = settings.data_dir / "provider-keys.key"
    assert secret.stat().st_mode & 0o777 == 0o600
    # It still works after a restart, but not with the database of a backup alone.
    assert client_for(settings, service).get("/api/providers/work/models").status_code == 200
    secret.unlink()
    refused = client_for(settings, service).get("/api/providers/work/models")
    assert refused.json() == {"detail": "The service didn't accept the key"}


@pytest.mark.parametrize(
    ("change", "status", "reason"),
    [
        ({"key": "wrong"}, 422, "The service didn't accept the key"),
        ({"key": "wrong", "kind": "openrouter"}, 422, "The service didn't accept the key"),
        ({"key": "", "kind": "openai"}, 422, "This service needs a key"),
        ({"url": "https://down.example/v1"}, 422, "The service can't be reached"),
        ({"url": "ftp://models.example/v1"}, 422, "This needs a web address"),
        ({"url": "http://me:secret@models.example"}, 422, "This needs a web address"),
        ({"url": ""}, 422, "This needs a web address"),
    ],
)
def test_a_service_that_does_not_work_is_not_saved(
    client: TestClient, change: dict[str, str], status: int, reason: str
) -> None:
    answer = client.post("/api/providers", json={**ADDED, **change})
    assert answer.status_code == status
    assert answer.json()["detail"].startswith(reason)
    assert client.get("/api/providers").json() == []


def test_a_name_is_used_once(client: TestClient) -> None:
    add(client, [])
    assert client.post("/api/providers", json=ADDED).status_code == 409
    assert client.post("/api/providers", json={**ADDED, "name": "a/b"}).status_code == 422


def test_a_failure_never_shows_the_key(
    client: TestClient, service: Service, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    add(client, ["small"])
    service.status = 401
    reply = ask(client, "work/small")
    assert "The model service answered with error 401" in reply.text
    assert KEY not in reply.text + caplog.text


def test_the_default_is_for_new_chats(client: TestClient, service: Service) -> None:
    add(client, ["small"])
    assert client.put("/api/default-model", json={"model": "gone"}).status_code == 422
    assert client.put("/api/default-model", json={"model": "work/small"}).status_code == 204
    assert names(client) == [("work/small", True), ("z", False)]
    assert "From afar" in ask(client).text
    # Without the service, the default is the local one again.
    assert client.delete("/api/providers/work").status_code == 204
    [local] = client.get("/api/models").json()
    assert (local["name"], local["default"]) == ("z", True)
    assert ask(client, "work/small").status_code == 422


def test_only_the_owner_moves_a_chat_to_the_cloud(client: TestClient, service: Service) -> None:
    # Ollama's part of this test only fails, but the chat remembers its model.
    ask(client, "z")
    add(client, ["small"])
    client.put("/api/default-model", json={"model": "work/small"})
    service.ollama = False
    assert names(client) == [("work/small", True)]
    ask(client)
    assert not service.asked
    ask(client, "work/small")
    assert len(service.asked) == 1


def test_a_new_chat_does_not_go_to_the_cloud_because_ollama_is_down(
    client: TestClient, service: Service
) -> None:
    add(client, ["small"])
    service.ollama = False
    ask(client)
    assert not service.asked


def test_only_the_owner_sees_or_changes_services(visitor: TestClient) -> None:
    assert visitor.get("/api/providers").status_code == 401
    assert visitor.post("/api/providers", json=ADDED).status_code == 401
    assert visitor.put("/api/default-model", json={"model": "z"}).status_code == 401
