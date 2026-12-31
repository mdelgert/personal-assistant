from typing import Any

import pytest
from fastapi.testclient import TestClient

from personal_assistant.api import create_app
from personal_assistant.settings import Settings

from .conftest import BASE_URL, PASSWORD

MINE = [{"label": "Time", "prompt": "What time is it?"}, {"label": "Bash", "prompt": "Write bash."}]


@pytest.fixture
def client(settings: Settings) -> TestClient:
    client = TestClient(create_app(settings), base_url=BASE_URL)
    assert client.get("/api/starters").status_code == 401
    assert client.put("/api/starters", json={"starters": MINE}).status_code == 401
    client.post("/api/sign-in", json={"password": PASSWORD})
    return client


def save(client: TestClient, starters: Any) -> Any:
    shown = client.put("/api/starters", json={"starters": starters}).json()
    assert shown == client.get("/api/starters").json()
    return shown["starters"]


def test_the_owners_starters_replace_the_default(client: TestClient) -> None:
    default = client.get("/api/starters").json()["default"]
    assert client.get("/api/starters").json() == {
        "starters": default,
        "default": default,
        "most": 12,
    }
    assert len(default) == 5
    assert save(client, MINE) == MINE
    assert save(client, MINE[::-1]) == MINE[::-1]
    assert save(client, []) == []
    assert save(client, default) == default


def test_the_default_is_never_saved_so_a_newer_one_is_used(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    default = client.get("/api/starters").json()["default"]
    save(client, MINE)
    save(client, default)
    monkeypatch.setattr("personal_assistant.starter_routes.STARTERS", [])
    assert client.get("/api/starters").json()["starters"] == []


@pytest.mark.parametrize(
    "starters",
    [
        MINE[:1] * 13,
        [{"label": " ", "prompt": "x"}],
        [{"label": "x", "prompt": ""}],
        [{"label": "x" * 41, "prompt": "x"}],
        [{"label": "x", "prompt": "x" * 4001}],
    ],
)
def test_too_many_empty_or_long_ones_are_refused(client: TestClient, starters: Any) -> None:
    before = client.get("/api/starters").json()
    assert client.put("/api/starters", json={"starters": starters}).status_code == 422
    assert client.get("/api/starters").json() == before
