from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from personal_assistant.api import create_app
from personal_assistant.auth import (
    FREE_ATTEMPTS,
    SESSION_SECONDS,
    WAIT_SECONDS,
    Auth,
    hash_password,
)
from personal_assistant.auth import TooManyAttempts as Blocked
from personal_assistant.database import Database
from personal_assistant.security import PUBLIC_API
from personal_assistant.settings import Settings

from .conftest import BASE_URL, PASSWORD


def test_every_other_route_refuses_a_visitor(settings: Settings) -> None:
    app = create_app(settings)
    client = TestClient(app, base_url=BASE_URL)
    paths = app.openapi()["paths"]
    routes = {(method.upper(), path) for path, methods in paths.items() for method in methods}
    assert ("POST", "/api/sign-out") in routes
    for method, path in routes - PUBLIC_API:
        assert client.request(method, path).status_code == 401, (method, path)
    assert client.get("/api/not-a-route").status_code == 401


def test_sign_in_and_out(visitor: TestClient) -> None:
    assert visitor.post("/api/sign-in", json={"password": "wrong"}).status_code == 401
    assert visitor.get("/api/session").status_code == 401
    response = visitor.post("/api/sign-in", json={"password": PASSWORD})
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert visitor.get("/api/session").status_code == 204
    stolen = dict(visitor.cookies)
    assert visitor.post("/api/sign-out").status_code == 204
    visitor.cookies.update(stolen)
    assert visitor.get("/api/session").status_code == 401


def test_session_survives_a_restart(owner: TestClient, settings: Settings) -> None:
    restarted = TestClient(create_app(settings), base_url=BASE_URL, cookies=owner.cookies)
    assert restarted.get("/api/session").status_code == 204


def test_new_password_ends_old_sessions(owner: TestClient, settings: Settings) -> None:
    changed = replace(settings, password_hash=hash_password("a different password"))
    restarted = TestClient(create_app(changed), base_url=BASE_URL, cookies=owner.cookies)
    assert restarted.get("/api/session").status_code == 401


def test_session_expires_and_guessing_is_slowed(settings: Settings) -> None:
    now = 1000.0
    database = Database(settings.data_dir / "app.db")
    database.migrate()
    auth = Auth(database, settings.password_hash, clock=lambda: now)
    token = auth.sign_in(PASSWORD)
    assert auth.is_signed_in(token)
    for _ in range(FREE_ATTEMPTS):
        assert auth.sign_in("wrong") is None
    with pytest.raises(Blocked):
        auth.sign_in(PASSWORD)
    now += WAIT_SECONDS
    assert auth.sign_in(PASSWORD)
    now += SESSION_SECONDS
    assert not auth.is_signed_in(token)


def test_no_password_means_nobody_gets_in(settings: Settings) -> None:
    client = TestClient(create_app(replace(settings, password_hash="")), base_url=BASE_URL)
    assert client.post("/api/sign-in", json={"password": ""}).status_code == 503


def test_environments_do_not_share_a_session(settings: Settings) -> None:
    # One browser: cookies on localhost are shared between ports.
    folders = {name: settings.data_dir / name for name in ("staging", "production")}
    clients = {
        name: TestClient(
            create_app(replace(settings, environment=name, data_dir=folder)), base_url=BASE_URL
        )
        for name, folder in folders.items()
    }
    for client in clients.values():
        client.post("/api/sign-in", json={"password": PASSWORD})
    everything = {k: v for client in clients.values() for k, v in client.cookies.items()}
    assert len(everything) == 2
    for client in clients.values():
        client.cookies.update(everything)
        assert client.get("/api/session").status_code == 204


@pytest.mark.parametrize("origin", ["https://evil.example", "http://localhost:8710", "null"])
def test_other_sites_cannot_post(owner: TestClient, origin: str) -> None:
    assert owner.post("/api/sign-out", headers={"origin": origin}).status_code == 403
    assert owner.post("/api/sign-out", headers={"origin": BASE_URL}).status_code == 204


def test_unknown_host_is_refused(visitor: TestClient) -> None:
    assert visitor.get("/api/health", headers={"host": "evil.example:8711"}).status_code == 400


def test_security_headers(visitor: TestClient) -> None:
    for path in ("/api/health", "/api/session"):
        policy = visitor.get(path).headers["content-security-policy"]
        assert "default-src 'none'" in policy and "unsafe" not in policy
