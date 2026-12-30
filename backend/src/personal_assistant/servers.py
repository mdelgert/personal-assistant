"""The MCP servers the owner added. Only web addresses: a server never starts a program here."""

import asyncio
import hashlib
from typing import Annotated, Literal, Self
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request
from mcp.client.oauth import OAuthError, PreRegistrationRequiredError
from pydantic import AfterValidator, BaseModel, StringConstraints, model_validator

from personal_assistant.connectors import Connectors, Server, web
from personal_assistant.database import Database
from personal_assistant.providers import is_safe
from personal_assistant.secret_box import SecretBox
from personal_assistant.security import session_token
from personal_assistant.server_sign_in import SignIns

NOT_FOUND = "This server isn't in the list"
SIGN_OUT_SECONDS = 5

type ServerState = Literal["ready", "failing", "sign_in", "off"]


def web_address(url: str) -> str:
    try:
        parts = urlsplit(url)
        valid = parts.scheme in {"http", "https"} and bool(parts.hostname) and parts.port != 0
    except ValueError:
        valid = False
    else:
        # A password in the address would be shown in the page and saved as plain text.
        valid = valid and parts.username is None and parts.password is None and not parts.fragment
    if not valid or any(letter.isspace() for letter in url):
        raise ValueError("not a web address")
    return url


class NewServer(BaseModel):
    name: Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{1,20}$")]
    url: Annotated[str, StringConstraints(max_length=2000), AfterValidator(web_address)]
    trusted: bool = False
    token: Annotated[
        str, StringConstraints(max_length=4000, strip_whitespace=True, pattern=r"^[!-~]*$")
    ] = ""
    """Sent with every request, instead of a sign-in."""

    @model_validator(mode="after")
    def token_is_safe(self) -> Self:
        if self.token and not is_safe(self.url):
            raise ValueError("a token is only sent to https, or to this computer")
        return self


class Switched(BaseModel):
    on: bool


class ServerInfo(BaseModel):
    name: str
    url: str | None
    trusted: bool
    has_token: bool
    state: ServerState


class SignInAddress(BaseModel):
    url: str


class SignInAnswer(BaseModel):
    """The whole address the browser came back to."""

    url: Annotated[str, StringConstraints(max_length=10_000)]


class SavedServers:
    def __init__(self, database: Database, sign_ins: SignIns, box: SecretBox) -> None:
        self.database = database
        self.box = box
        self.sign_ins = sign_ins

    def all(self) -> list[Server]:
        with self.database.connect() as connection:
            rows = connection.execute(
                "SELECT name, url, trusted, token, enabled FROM servers ORDER BY name"
            ).fetchall()
        return [
            web(
                name,
                url,
                self.sign_ins.auth(name, url),
                trusted=bool(trusted),
                token=self.box.open(token) if token else None,
                enabled=bool(enabled),
            )
            for name, url, trusted, token, enabled in rows
        ]

    def add(self, new: NewServer) -> Server:
        row = (new.name, new.url, new.trusted, self.box.close(new.token))
        with self.database.connect() as connection:
            connection.execute(
                "INSERT INTO servers (name, url, trusted, token) VALUES (?, ?, ?, ?)", row
            )
        auth = self.sign_ins.auth(new.name, new.url)
        return web(new.name, new.url, auth, trusted=new.trusted, token=new.token or None)

    def switch(self, name: str, on: bool) -> None:
        with self.database.connect() as connection:
            connection.execute("UPDATE servers SET enabled = ? WHERE name = ?", (on, name))

    def remove(self, name: str) -> None:
        with self.database.connect() as connection:
            connection.execute("DELETE FROM servers WHERE name = ?", (name,))


async def sign_out(server: Server) -> None:
    """Forget the tokens. Tell the service too, if it answers."""
    if not server.auth:
        return
    try:
        async with asyncio.timeout(SIGN_OUT_SECONDS):
            await server.auth.delete_tokens()
    except OAuthError, TimeoutError:
        await server.auth.delete_tokens(revoke=False)


def server_routes(connectors: Connectors, saved: SavedServers, cookie: str) -> APIRouter:
    router = APIRouter(prefix="/api/servers")

    def session_of(request: Request) -> str:
        """Names this browser's session, without its secret."""
        token = session_token(request.headers, cookie) or ""
        return hashlib.sha256(token.encode()).hexdigest()

    def state_of(name: str) -> ServerState:
        if not connectors.servers[name].enabled:
            return "off"
        if name in connectors.locked:
            return "sign_in"
        return "ready" if name in connectors.offered.keys() - connectors.failing else "failing"

    def info(server: Server) -> ServerInfo:
        return ServerInfo(
            name=server.name,
            url=server.url,
            trusted=server.trusted,
            has_token=server.has_token,
            state=state_of(server.name),
        )

    def added(name: str) -> Server:
        server = connectors.servers.get(name)
        if server is None or server.url is None:
            raise HTTPException(404, NOT_FOUND)
        return server

    @router.get("")
    async def list_servers() -> list[ServerInfo]:  # pyright: ignore[reportUnusedFunction]
        return [info(server) for server in connectors.servers.values()]

    @router.post("", status_code=201)
    async def add(new: NewServer) -> ServerInfo:  # pyright: ignore[reportUnusedFunction]
        """It is kept even if it doesn't answer now."""
        if new.name in connectors.servers:
            raise HTTPException(409, "There is already a server with this name")
        server = saved.add(new)
        connectors.add(server)
        await connectors.check(server)
        return info(server)

    @router.post("/{name}/check")
    async def check(name: str) -> ServerInfo:  # pyright: ignore[reportUnusedFunction]
        server = added(name)
        await connectors.check(server)
        return info(server)

    @router.put("/{name}/switch")
    async def switch(  # pyright: ignore[reportUnusedFunction]
        name: str, wanted: Switched
    ) -> ServerInfo:
        added(name)
        saved.switch(name, wanted.on)
        server = connectors.switch(added(name), wanted.on)
        await connectors.check(server)
        return info(server)

    @router.delete("/{name}", status_code=204)
    async def remove(name: str) -> None:  # pyright: ignore[reportUnusedFunction]
        server = added(name)
        saved.remove(name)
        connectors.remove(name)
        await sign_out(server)

    @router.post("/{name}/sign-in")
    async def start_sign_in(  # pyright: ignore[reportUnusedFunction]
        name: str, request: Request
    ) -> SignInAddress:
        added(name)
        needed = connectors.locked.get(name)
        if needed is None:
            raise HTTPException(409, "This server doesn't ask for a sign-in")
        # The security layer has checked that this is an address of this app.
        origin = f"http://{request.headers['host']}"
        try:
            url = await saved.sign_ins.start(needed, origin=origin, session=session_of(request))
        except PreRegistrationRequiredError:
            raise HTTPException(
                422, "This service only lets in apps it already knows, which isn't supported yet"
            ) from None
        except OAuthError:
            raise HTTPException(502, "This server's sign-in doesn't work") from None
        if not url.startswith(("https://", "http://")):
            raise HTTPException(502, "This server's sign-in doesn't work")
        return SignInAddress(url=url)

    @router.post("/sign-in")
    async def finish_sign_in(  # pyright: ignore[reportUnusedFunction]
        answer: SignInAnswer, request: Request
    ) -> ServerInfo:
        try:
            name = await saved.sign_ins.finish(answer.url, session=session_of(request))
        except OAuthError as error:
            denied = error.reason == "access_denied"
            said = "You didn't allow it" if denied else "The sign-in didn't work. Start it again"
            raise HTTPException(422, said) from None
        server = added(name)
        await connectors.check(server)
        return info(server)

    return router
