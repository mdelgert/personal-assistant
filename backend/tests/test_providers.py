import asyncio
import json
import logging
from dataclasses import replace
from pathlib import Path
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert, select

from personal_assistant.api import create_app
from personal_assistant.chats import OWNER, open_store
<<<<<<< HEAD
from personal_assistant.database import MIGRATIONS, Database, run_numbered_sql
=======
from personal_assistant.database import MIGRATIONS, Database
>>>>>>> origin/main
from personal_assistant.preferences import Preferences
from personal_assistant.secret_box import SecretBox
from personal_assistant.settings import Settings
from personal_assistant.tables import providers

from .conftest import BASE_URL, PASSWORD
from .fake_service import KEY, Service
from .test_storage import save_chat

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


def turn(client: TestClient, name: str, on: bool) -> None:
    changed = client.patch(f"/api/providers/{name}", json={"enabled": on})
    assert changed.json()["enabled"] is on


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
    assert names(client) == [("ollama/z", False), ("work/lab/big", True)]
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
        "enabled": True,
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
    assert [each["name"] for each in client.get("/api/providers").json()] == ["ollama"]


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
    assert names(client) == [("work/small", True), ("ollama/z", False)]
    assert "From afar" in ask(client).text
    # Without the service, the default is the local one again.
    assert client.delete("/api/providers/work").status_code == 204
    [local] = client.get("/api/models").json()
    assert (local["name"], local["default"]) == ("ollama/z", True)
    assert ask(client, "work/small").status_code == 422


def test_only_the_owner_moves_a_chat_to_the_cloud(client: TestClient, service: Service) -> None:
    # Ollama's part of this test only fails, but the chat remembers its model.
    ask(client, "z")
    add(client, ["small"])
    client.put("/api/default-model", json={"model": "work/small"})
    service.ollama = False
    assert "The model service can't be reached" in ask(client).text
    # Also not if Ollama is turned off or removed.
    turn(client, "ollama", on=False)
    assert names(client) == [("work/small", True)]
    assert ask(client).status_code == 422
    client.delete("/api/providers/ollama")
    assert ask(client).status_code == 422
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


def test_ollama_is_a_service_like_the_others(client: TestClient, service: Service) -> None:
    [ollama] = client.get("/api/providers").json()
    assert ollama == {
        "name": "ollama",
        "kind": "ollama",
        "url": "http://127.0.0.1:11434/v1",
        "has_key": False,
        "models": ["z"],
        "enabled": True,
    }
    assert client.get("/api/providers/ollama/models").json() == ["z"]
    client.put("/api/providers/ollama/models", json={"models": []})
    assert client.get("/api/models").json() == []
    assert client.delete("/api/providers/ollama").status_code == 204
    assert client.get("/api/providers").json() == []
    assert ask(client).status_code == 422
    # Without an address it is the one here.
    new = {"name": "mine", "kind": "ollama"}
    assert client.post("/api/providers", json=new).json()["url"] == ollama["url"]
    client.put("/api/providers/mine/models", json={"models": ["z"]})
    [model] = client.get("/api/models").json()
    assert (model["name"], model["context"], model["default"]) == ("mine/z", 9000, True)


def test_the_models_ollama_has_are_chosen_once_it_answers(
    client: TestClient, service: Service
) -> None:
    service.ollama = False
    assert client.get("/api/providers").json()[0]["models"] == []
    assert client.get("/api/models").status_code == 503
    service.ollama = True
    assert names(client) == [("ollama/z", False)]
    # From then on they are the owner's choice, whether it answers or not.
    service.ollama = False
    assert names(client) == [("ollama/z", False)]


def test_a_service_can_be_turned_off(client: TestClient, settings: Settings) -> None:
    add(client, ["small"])
    client.put("/api/default-model", json={"model": "work/small"})
    turn(client, "work", on=False)
    # Another model is the default then, and stays so.
    assert names(client) == [("ollama/z", False)]
    assert client.get("/api/models").json()[0]["default"]
    assert ask(client, "work/small").status_code == 422
    client = client_for(settings, Service())
    turn(client, "work", on=True)
    assert names(client) == [("ollama/z", False), ("work/small", True)]


def test_the_next_default_is_on_this_computer_if_there_is_one(client: TestClient) -> None:
    add(client, ["small", "lab/big"])
    client.put("/api/default-model", json={"model": "work/small"})
    client.put("/api/providers/work/models", json={"models": ["lab/big"]})
    assert client.get("/api/models").json()[0]["name"] == "ollama/z"
    # The owner turned off the last one here, and the page says what is used instead.
    turn(client, "ollama", on=False)
    [model] = client.get("/api/models").json()
    assert (model["name"], model["default"]) == ("work/lab/big", True)


def test_ollama_moves_when_its_setting_changes(settings: Settings, service: Service) -> None:
    client_for(settings, service)
    moved = replace(settings, ollama_url="http://localhost:9/v1")
    [ollama] = client_for(moved, service).get("/api/providers").json()
    assert ollama["url"] == "http://localhost:9/v1"


@pytest.mark.parametrize("named", ["work", "ollama"])
def test_an_older_database_keeps_its_models(
    settings: Settings, service: Service, tmp_path: Path, named: str
) -> None:
    """From before Ollama was a service. `named` is what the owner called their own one."""
    folder, database = tmp_path / "sql", Database(settings.data_dir / "app.db")
    folder.mkdir()
    for file in sorted(MIGRATIONS.glob("*.sql")):
        if file.name < "0010":
            (folder / file.name).write_text(file.read_text())
<<<<<<< HEAD
    settings.data_dir.mkdir()
    run_numbered_sql(database.path, folder)
    key = SecretBox(settings.data_dir).close(KEY)
    row = (named, "compatible", ADDRESS, key, '["small"]')
    with database.connect() as connection:
        connection.execute(insert(providers).values(row))
=======
    database.migrate(folder)
    key = SecretBox(settings.data_dir).close(KEY)
    row = (named, "compatible", ADDRESS, key, '["small"]')
    with database.connect() as connection:
        connection.execute("INSERT INTO providers VALUES (?, ?, ?, ?, ?)", row)
>>>>>>> origin/main
    Preferences(database).set("model", "z")
    asyncio.run(save_chat(settings, OWNER))
    store = open_store(settings.data_dir)
    asyncio.run(store.update("chat-owner", metadata={"model": "z"}, scope=OWNER))

    client = client_for(settings, service)
    ollama = "ollama-here" if named == "ollama" else "ollama"
    listed = client.get("/api/models").json()
    assert [(m["name"], m["default"]) for m in listed] == [
        (f"{ollama}/z", True),
        (f"{named}/small", False),
    ]
    assert client.get("/api/chats").json()[0]["model"] == f"{ollama}/z"
    assert "From afar" in ask(client, f"{named}/small").text
    # The version before it reads this table as it is.
    with database.connect() as connection:
<<<<<<< HEAD
        rows = dict((each[0], each[1:]) for each in connection.execute(select(providers)))
=======
        rows = dict((each[0], each[1:]) for each in connection.execute("SELECT * FROM providers"))
>>>>>>> origin/main
    assert rows[named] == row[1:]
    assert rows[ollama] == ("ollama", "http://127.0.0.1:11434/v1", "", '["z"]')


def test_only_the_owner_sees_or_changes_services(visitor: TestClient) -> None:
    assert visitor.get("/api/providers").status_code == 401
    assert visitor.post("/api/providers", json=ADDED).status_code == 401
    assert visitor.put("/api/default-model", json={"model": "z"}).status_code == 401
    assert visitor.patch("/api/providers/ollama", json={"enabled": False}).status_code == 401
