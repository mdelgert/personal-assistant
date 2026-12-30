import logging
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from personal_assistant.settings import Settings

from .conftest import BASE_URL, PASSWORD
from .oauth_server import OAuthServer, running
from .test_connectors import tools
from .test_replies import body, client_for, user
from .test_servers import app_for

ASK = "who_am_i {}"


@pytest.fixture
def service() -> Iterator[OAuthServer]:
    made: list[OAuthServer] = []

    def make(url: str) -> OAuthServer:
        made.append(OAuthServer(url))
        return made[0]

    with running(make):
        yield made[0]


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with client_for(app_for(settings)) as client:
        yield client


def add(client: TestClient, service: OAuthServer, name: str = "notes") -> Any:
    new = {"name": name, "url": f"{service.base}/mcp", "trusted": True}
    return client.post("/api/servers", json=new).json()


def browse(client: TestClient, name: str = "notes") -> str:
    """Go where the app sends the browser, and return the address it comes back to."""
    url = client.post(f"/api/servers/{name}/sign-in").json()["url"]
    return httpx.get(url).headers["location"]


def finish(client: TestClient, address: str) -> Any:
    return client.post("/api/servers/sign-in", json={"url": address})


def ask(client: TestClient) -> str:
    return client.post("/api/chat", json=body(user(ASK, ASK))).text


def state(client: TestClient) -> str:
    return client.get("/api/servers").json()[0]["state"]


def files_with(folder: Path, *secrets: str) -> list[str]:
    files = [path for path in folder.rglob("*") if path.is_file()]
    return [p.name for p in files if any(s.encode() in p.read_bytes() for s in secrets)]


def test_signing_in_makes_the_tools_work(client: TestClient, service: OAuthServer) -> None:
    assert add(client, service)["state"] == "sign_in"
    assert tools(client) == {}
    back = browse(client)
    assert back.startswith(f"{BASE_URL}/connected/")
    done = finish(client, back)
    assert (done.status_code, done.json()["state"]) == (200, "ready")
    assert "You are the test user." in ask(client)


def test_it_survives_a_restart_encrypted(
    settings: Settings, service: OAuthServer, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    with client_for(app_for(settings)) as client:
        add(client, service)
        shown = finish(client, browse(client)).text + client.get("/api/servers").text + ask(client)
    held = [*service.access, *service.refresh]
    assert len(held) == 2
    assert not any(token in shown + caplog.text for token in held)
    assert files_with(settings.data_dir, *held) == []
    key = settings.data_dir / "server-sign-ins.key"
    assert key.stat().st_mode & 0o777 == 0o600
    # Backups hold only the databases, and the key is in none of them.
    assert files_with(settings.data_dir, key.read_text()) == [key.name]
    with client_for(app_for(settings)) as client:
        assert client.post("/api/servers/notes/check").json()["state"] == "ready"
        assert "You are the test user." in ask(client)
    # With another key the tokens are useless, and the owner signs in again.
    key.unlink()
    with client_for(app_for(settings)) as client:
        assert client.post("/api/servers/notes/check").json()["state"] == "sign_in"


def test_an_old_token_is_renewed_and_a_refused_one_asks_again(
    client: TestClient, service: OAuthServer
) -> None:
    add(client, service)
    finish(client, browse(client))
    service.access.clear()
    assert "You are the test user." in ask(client)
    assert service.refreshed == 1
    service.access.clear()
    service.refresh.clear()
    assert "The owner has to sign in to this server first" in ask(client)
    assert state(client) == "sign_in"
    assert finish(client, browse(client)).json()["state"] == "ready"


def test_removing_a_server_signs_out(client: TestClient, service: OAuthServer) -> None:
    add(client, service)
    finish(client, browse(client))
    assert client.delete("/api/servers/notes").status_code == 204
    assert not service.access | service.refresh
    assert add(client, service)["state"] == "sign_in"


def test_only_the_browser_that_started_can_finish(client: TestClient, service: OAuthServer) -> None:
    add(client, service)
    back = browse(client)
    client.cookies.clear()
    assert finish(client, back).status_code == 401
    client.post("/api/sign-in", json={"password": PASSWORD})
    assert finish(client, back).status_code == 422
    assert state(client) == "sign_in"
    # An address made up by another site.
    assert finish(client, f"{BASE_URL}/connected/x?code=1&state=2").status_code == 422
    assert finish(client, "nonsense").status_code == 422


def test_it_comes_back_to_the_address_the_page_is_at(
    settings: Settings, service: OAuthServer
) -> None:
    app = app_for(replace(settings, allowed_hosts=frozenset({"pa.example"})))
    with TestClient(app, base_url="https://pa.example") as client:
        client.post("/api/sign-in", json={"password": PASSWORD})
        add(client, service)
        assert browse(client).startswith("https://pa.example/")


def test_what_can_go_wrong(client: TestClient, service: OAuthServer) -> None:
    assert add(client, service)["state"] == "sign_in"
    service.denies = True
    refused = finish(client, browse(client))
    assert (refused.status_code, refused.json()["detail"]) == (422, "You didn't allow it")
    service.registration = False
    client.delete("/api/servers/notes")
    add(client, service, "other")
    refused = client.post("/api/servers/other/sign-in")
    assert refused.status_code == 422
    assert "already knows" in refused.json()["detail"]
    assert client.post("/api/servers/none/sign-in").status_code == 404


def test_a_server_that_asks_for_nothing_has_no_sign_in(
    client: TestClient, service: OAuthServer
) -> None:
    add(client, service)
    finish(client, browse(client))
    assert client.post("/api/servers/notes/sign-in").status_code == 409


def test_the_page_answers_where_the_service_sends_the_browser(
    settings: Settings, tmp_path: Path
) -> None:
    (tmp_path / "index.html").write_text("the page")
    client = TestClient(app_for(replace(settings, static_dir=tmp_path)), base_url=BASE_URL)
    assert client.get("/connected/abc?code=1").text == "the page"
