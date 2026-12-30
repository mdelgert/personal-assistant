"""The MCP servers the owner added. Only web addresses: a server never starts a program here."""

from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException
from pydantic import AfterValidator, BaseModel, StringConstraints

from personal_assistant.connectors import Connectors, Server, web
from personal_assistant.database import Database

NOT_FOUND = "This server isn't in the list"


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


class ServerInfo(BaseModel):
    name: str
    url: str | None
    trusted: bool
    answers: bool


class SavedServers:
    def __init__(self, database: Database) -> None:
        self.database = database

    def all(self) -> list[Server]:
        with self.database.connect() as connection:
            rows = connection.execute("SELECT name, url, trusted FROM servers ORDER BY name")
            return [web(name, url, trusted=bool(trusted)) for name, url, trusted in rows]

    def add(self, server: Server) -> None:
        with self.database.connect() as connection:
            connection.execute(
                "INSERT INTO servers VALUES (?, ?, ?)", (server.name, server.url, server.trusted)
            )

    def remove(self, name: str) -> None:
        with self.database.connect() as connection:
            connection.execute("DELETE FROM servers WHERE name = ?", (name,))


def server_routes(connectors: Connectors, saved: SavedServers) -> APIRouter:
    router = APIRouter(prefix="/api/servers")

    def info(server: Server) -> ServerInfo:
        return ServerInfo(
            name=server.name,
            url=server.url,
            trusted=server.trusted,
            answers=server.name in connectors.offered and server.name not in connectors.failing,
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
        server = web(new.name, new.url, trusted=new.trusted)
        saved.add(server)
        connectors.add(server)
        await connectors.check(server)
        return info(server)

    @router.post("/{name}/check")
    async def check(name: str) -> ServerInfo:  # pyright: ignore[reportUnusedFunction]
        server = added(name)
        await connectors.check(server)
        return info(server)

    @router.delete("/{name}", status_code=204)
    async def remove(name: str) -> None:  # pyright: ignore[reportUnusedFunction]
        added(name)
        saved.remove(name)
        connectors.remove(name)

    return router
