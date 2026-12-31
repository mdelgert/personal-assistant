"""The MCP servers the owner added. Only web addresses: a server never starts a program here."""

import asyncio
import hashlib
from collections.abc import Iterable
from dataclasses import replace
from typing import Annotated, Literal, Self
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request
from mcp.client.oauth import OAuthError, PreRegistrationRequiredError
from pydantic import AfterValidator, BaseModel, StringConstraints, model_validator
from sqlalchemy import delete, insert, select, update

from personal_assistant.connectors import Connectors, Server, web
from personal_assistant.database import Database, put
from personal_assistant.providers import is_safe
from personal_assistant.secret_box import SecretBox
from personal_assistant.security import own_origin, session_token
from personal_assistant.server_sign_in import SignIns
from personal_assistant.tables import built_in_servers, servers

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
    about: str
    state: ServerState


class SignInAddress(BaseModel):
    url: str


class SignInAnswer(BaseModel):
    """The whole address the browser came back to."""

    url: Annotated[str, StringConstraints(max_length=10_000)]


class SavedServers:
    """The built-in servers as the owner left them, and those the owner added."""

    def __init__(
        self, database: Database, sign_ins: SignIns, box: SecretBox, built_in: Iterable[Server]
    ) -> None:
        self.built_in = {server.name: server for server in built_in}
        self.database = database
        self.box = box
        self.sign_ins = sign_ins

    def all(self) -> list[Server]:
        with self.database.connect() as connection:
            columns = servers.c.name, servers.c.url, servers.c.trusted, servers.c.token
            query = select(*columns, servers.c.enabled).order_by(servers.c.name)
            rows = connection.execute(query).all()
            query = select(built_in_servers.c.name, built_in_servers.c.state)
            states = {name: state for name, state in connection.execute(query)}
        built_in = [
            replace(server, enabled=name not in states)
            for name, server in self.built_in.items()
            if states.get(name) != "removed"
        ]
        return built_in + [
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
        with self.database.connect() as connection:
            connection.execute(
                insert(servers).values(
                    name=new.name,
                    url=new.url,
                    trusted=new.trusted,
                    token=self.box.close(new.token),
                )
            )
        auth = self.sign_ins.auth(new.name, new.url)
        return web(new.name, new.url, auth, trusted=new.trusted, token=new.token or None)

    def switch(self, server: Server, on: bool) -> None:
        if server.url is None:
            return self.keep_built_in(server.name, None if on else "off")
        with self.database.connect() as connection:
            connection.execute(
                update(servers).where(servers.c.name == server.name).values(enabled=on)
            )

    def remove(self, server: Server) -> None:
        if server.url is None:
            return self.keep_built_in(server.name, "removed")
        with self.database.connect() as connection:
            connection.execute(delete(servers).where(servers.c.name == server.name))

    def keep_built_in(self, name: str, state: Literal["off", "removed"] | None) -> None:
        with self.database.connect() as connection:
            if state:
                put(connection, built_in_servers, name=name, state=state)
            else:
                connection.execute(delete(built_in_servers).where(built_in_servers.c.name == name))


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
        return "ready" if name in connectors.ready() else "failing"

    def info(server: Server) -> ServerInfo:
        return ServerInfo(
            name=server.name,
            url=server.url,
            trusted=server.trusted,
            has_token=server.has_token,
            about=server.about,
            state=state_of(server.name),
        )

    def existing(name: str) -> Server:
        server = connectors.servers.get(name)
        if server is None:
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
        if new.name in saved.built_in:
            raise HTTPException(409, "This is the name of a built-in server")
        server = saved.add(new)
        connectors.add(server)
        await connectors.check(server)
        return info(server)

    @router.post("/{name}/check")
    async def check(name: str) -> ServerInfo:  # pyright: ignore[reportUnusedFunction]
        server = existing(name)
        await connectors.check(server)
        return info(server)

    @router.put("/{name}/switch")
    async def switch(  # pyright: ignore[reportUnusedFunction]
        name: str, wanted: Switched
    ) -> ServerInfo:
        saved.switch(existing(name), wanted.on)
        server = connectors.switch(existing(name), wanted.on)
        await connectors.check(server)
        return info(server)

    @router.delete("/{name}", status_code=204)
    async def remove(name: str) -> None:  # pyright: ignore[reportUnusedFunction]
        server = existing(name)
        saved.remove(server)
        connectors.remove(name)
        await sign_out(server)

    @router.get("/removed")
    def removed() -> list[str]:  # pyright: ignore[reportUnusedFunction]
        """The built-in servers that can be added again."""
        return [name for name in saved.built_in if name not in connectors.servers]

    @router.post("/{name}/restore")
    async def restore(name: str) -> ServerInfo:  # pyright: ignore[reportUnusedFunction]
        """A built-in server comes back as if it were new."""
        server = saved.built_in.get(name)
        if server is None or name in connectors.servers:
            raise HTTPException(404, NOT_FOUND)
        saved.keep_built_in(name, None)
        connectors.add(server)
        await connectors.check(server)
        return info(server)

    @router.post("/{name}/sign-in")
    async def start_sign_in(  # pyright: ignore[reportUnusedFunction]
        name: str, request: Request
    ) -> SignInAddress:
        existing(name)
        needed = connectors.locked.get(name)
        if needed is None:
            raise HTTPException(409, "This server doesn't ask for a sign-in")
        # The security layer has checked that this is an address of this app.
        origin = own_origin(request.scope)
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
        server = existing(name)
        await connectors.check(server)
        return info(server)

    return router
