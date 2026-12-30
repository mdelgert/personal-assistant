import subprocess
import sys
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from starlette.types import Message, Scope
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from personal_assistant.api import create_app
from personal_assistant.auth import (
    FREE_ATTEMPTS,
    SESSION_SECONDS,
    WAIT_SECONDS,
    Auth,
    hash_password,
    verify_password,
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
    for hidden in ["/api/docs", "/api/openapi.json"]:
        assert client.get(hidden).status_code == 401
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


@pytest.fixture
def open_settings(settings: Settings) -> Settings:
    return replace(settings, password_hash="")


def test_without_a_password_everyone_on_this_computer_is_the_owner(open_settings: Settings) -> None:
    client = TestClient(create_app(open_settings), base_url=BASE_URL)
    assert client.get("/api/health").json()["sign_in"] is False
    assert client.get("/api/session").status_code == 204
    assert client.get("/api/chats").json() == []
    # There is no password to guess.
    assert client.post("/api/sign-in", json={"password": ""}).status_code == 503


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.168.1.5", "o1.example"])  # noqa: S104
def test_without_a_password_it_starts_only_on_this_computer(
    settings: Settings, open_settings: Settings, host: str
) -> None:
    with pytest.raises(SystemExit, match="PA_PASSWORD_HASH"):
        create_app(replace(open_settings, host=host))
    create_app(replace(settings, host=host))
    for safe in ("127.0.0.1", "localhost", "::1"):
        create_app(replace(open_settings, host=safe))


def test_the_address_comes_from_uvicorns_own_setting() -> None:
    assert Settings.from_env({}).host == "127.0.0.1"
    assert Settings.from_env({"UVICORN_HOST": "0.0.0.0"}).host == "0.0.0.0"  # noqa: S104


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("server", "status"), [("127.0.0.1", 204), ("::1", 204), ("192.168.1.5", 403), (None, 403)]
)
async def test_without_a_password_other_addresses_are_refused(
    open_settings: Settings, server: str | None, status: int
) -> None:
    """In case uvicorn was given another address in a way the app can't see."""
    app = create_app(open_settings)
    sent: list[Message] = []

    async def receive() -> Message:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: Message) -> None:
        sent.append(message)

    scope: Scope = {
        "type": "http",
        "method": "GET",
        "path": "/api/session",
        "raw_path": b"/api/session",
        "query_string": b"",
        "headers": [(b"host", b"localhost:8711")],
        "server": (server, 8711) if server else None,
    }
    await app(scope, receive, send)
    assert sent[0]["status"] == status


def test_without_a_password_other_sites_are_still_refused(open_settings: Settings) -> None:
    client = TestClient(create_app(open_settings), base_url=BASE_URL)
    for headers in ({"origin": "https://evil.example"}, {"sec-fetch-site": "cross-site"}):
        assert client.post("/api/sign-out", headers=headers).status_code == 403
    assert client.get("/api/chats", headers={"sec-fetch-site": "cross-site"}).status_code == 403
    assert client.get("/api/chats", headers={"host": "evil.example:8711"}).status_code == 400
    assert client.get("/api/chats", headers={"sec-fetch-site": "same-origin"}).status_code == 200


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


PROXY = "192.0.2.3"
NAME = "pa.example"


def through(settings: Settings, sender: str = PROXY, scheme: str = "https") -> TestClient:
    """A browser at the proxy's name. The proxy passes plain http on, as uvicorn would see it."""
    app = create_app(replace(settings, allowed_hosts=frozenset({NAME})))
    return TestClient(
        ProxyHeadersMiddleware(app, trusted_hosts=PROXY),  # pyright: ignore[reportArgumentType]
        base_url=f"http://{NAME}",
        client=(sender, 1234),
        headers={"x-forwarded-proto": scheme, "x-forwarded-for": "198.51.100.7"},
    )


def test_names_come_from_the_settings() -> None:
    assert Settings.from_env({}).allowed_hosts == frozenset()
    names = Settings.from_env({"PA_ALLOWED_HOSTS": "pa.example, 192.168.1.40,,Other.Example"})
    assert names.allowed_hosts == {"pa.example", "192.168.1.40", "other.example"}


def sign_in_from(client: TestClient, origin: str) -> Response:
    return client.post("/api/sign-in", json={"password": PASSWORD}, headers={"origin": origin})


def test_https_through_the_trusted_proxy(settings: Settings) -> None:
    client = through(settings)
    response = sign_in_from(client, f"https://{NAME}")
    assert response.status_code == 204
    assert "; secure" in response.headers["set-cookie"].lower()
    # Not the plain page, another site or another port.
    for origin in (f"http://{NAME}", "https://evil.example", f"https://{NAME}:8443", "null"):
        assert sign_in_from(client, origin).status_code == 403, origin


def test_only_the_trusted_proxy_can_say_it_is_https(settings: Settings) -> None:
    client = through(settings, sender="192.0.2.99")
    assert sign_in_from(client, f"https://{NAME}").status_code == 403
    response = sign_in_from(client, f"http://{NAME}")
    assert response.status_code == 204
    assert "secure" not in response.headers["set-cookie"].lower()


def test_other_names_are_still_refused_through_the_proxy(settings: Settings) -> None:
    client = through(settings)
    for host in ("evil.example", f"{NAME}.evil.example", f"evil.{NAME}", ""):
        assert client.get("/api/health", headers={"host": host}).status_code == 400, host
    # X-Forwarded-Host can't bring a name in either.
    headers = {"host": "evil.example", "x-forwarded-host": NAME}
    assert client.get("/api/health", headers=headers).status_code == 400
    for host in (NAME.upper(), f"{NAME}:8711"):
        assert client.get("/api/health", headers={"host": host}).status_code == 200


def test_without_a_password_no_other_name_is_allowed(open_settings: Settings) -> None:
    with pytest.raises(SystemExit, match="PA_ALLOWED_HOSTS"):
        create_app(replace(open_settings, allowed_hosts=frozenset({NAME})))


@pytest.mark.parametrize("header", ["x-forwarded-for", "x-real-ip", "forwarded"])
def test_without_a_password_nothing_comes_through_a_proxy(
    open_settings: Settings, header: str
) -> None:
    """A proxy on this computer that calls the app localhost would let everyone in."""
    client = TestClient(create_app(open_settings), base_url=BASE_URL)
    assert client.get("/api/chats", headers={header: "198.51.100.7"}).status_code == 403


@pytest.mark.parametrize(
    ("options", "password", "accepted"),
    [([], "short", False), (["--any-length"], "a b ", True), (["--any-length"], "", False)],
)
def test_a_short_password_must_be_asked_for(
    options: list[str], password: str, accepted: bool
) -> None:
    done = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "personal_assistant.auth", *options],
        input=f"{password}\n",
        capture_output=True,
        text=True,
        check=False,
    )
    assert (done.returncode == 0) is accepted
    if accepted:
        assert verify_password(password, done.stdout.strip().removeprefix("PA_PASSWORD_HASH="))
