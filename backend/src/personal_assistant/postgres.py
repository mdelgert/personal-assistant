"""The optional PostgreSQL database, for DATABASE_URL. See docs/EXTERNAL_DATABASE.md."""

import ssl
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from typing import Any, cast

from anyio import CancelScope
from anyio.to_thread import run_sync
from pg8000 import dbapi  # pyright: ignore[reportMissingTypeStubs]
from sqlalchemy import Engine, PoolProxiedConnection, create_engine, make_url
from sqlalchemy.exc import ArgumentError

ANSWERS_IN = 20
"""Seconds to connect, and for each query."""


class Link(dbapi.Connection):
    """One connection. PostgreSQL's errors can hold the whole row, so that part is left out."""

    def handle_ERROR_RESPONSE(self, data: Any, context: Any) -> None:
        super().handle_ERROR_RESPONSE(data, context)  # pyright: ignore[reportUnknownMemberType]
        context.error.args[0].pop("D", None)
        # Where the Harness looks for the kind of error.
        context.error.sqlstate = context.error.args[0].get("C")


def may_still_start(error: BaseException) -> bool:
    """Whether the server doesn't answer yet, instead of refusing for a reason that will stay."""
    if isinstance(error, dbapi.Error):
        said = error.args[0] if error.args else None
        if isinstance(said, dict):
            # "The database system is starting up"
            return cast(dict[str, str], said).get("C") == "57P03"
        return bool(error.__cause__) and may_still_start(error.__cause__)
    return isinstance(error, OSError) and not isinstance(error, ssl.SSLError)


def postgres_engine(address: str) -> Engine:
    """Errors here never repeat the address, because it has the password in it."""
    try:
        url = make_url(address)
    except ArgumentError, ValueError:
        raise SystemExit("DATABASE_URL isn't an address like postgresql://...") from None
    if url.drivername not in {"postgresql", "postgres"} or not (url.host and url.database):
        raise SystemExit("DATABASE_URL must be postgresql://user:password@host/database")
    options = dict(url.query)
    mode, authority = options.pop("sslmode", "verify-full"), options.pop("sslrootcert", None)
    if mode not in {"verify-full", "disable"} or options:
        raise SystemExit(
            "DATABASE_URL may only have sslmode=verify-full or disable, and sslrootcert"
        )
    if mode == "disable":
        encryption = False
    else:
        try:
            # Checks the certificate and the name in it. pg8000 checks neither unless it is told to.
            encryption = ssl.create_default_context(cafile=str(authority) if authority else None)
        except OSError as error:
            raise SystemExit(f"The sslrootcert in DATABASE_URL can't be read: {error}") from None

    def connect() -> Link:
        return Link(
            url.username or "",
            host=url.host or "",
            port=url.port or 5432,
            database=url.database,
            password=url.password,
            ssl_context=encryption,
            timeout=ANSWERS_IN,
            application_name="personal-assistant",
        )

    return create_engine(
        "postgresql+pg8000://", creator=connect, pool_pre_ping=True, hide_parameters=True
    )


def link_of(borrowed: PoolProxiedConnection) -> Link:
    link = borrowed.driver_connection
    assert isinstance(link, Link)  # noqa: S101
    return link


class ChatConnection:
    """What the Harness needs of a connection, in worker threads like the app's other queries."""

    def __init__(self, link: Link, *, in_transaction: bool = False) -> None:
        self.link = link
        # Inside one that someone else started, a failed step may only undo itself.
        self.begin, self.undo, self.commit = (
            ("SAVEPOINT chat", "ROLLBACK TO SAVEPOINT chat", "RELEASE SAVEPOINT chat")
            if in_transaction
            else ("BEGIN", "ROLLBACK", "COMMIT")
        )

    async def fetch(self, query: str, *args: object) -> Sequence[Sequence[object]]:
        run = cast(Any, self.link).execute_unnamed
        done = await run_sync(run, query, args)
        return done.rows or []

    async def execute(self, query: str, *args: object) -> object:
        return await self.fetch(query, *args)

    async def fetchrow(self, query: str, *args: object) -> Sequence[object] | None:
        rows = await self.fetch(query, *args)
        return rows[0] if rows else None

    async def fetchval(self, query: str, *args: object) -> object:
        row = await self.fetchrow(query, *args)
        return row[0] if row else None

    @asynccontextmanager
    async def transaction(self) -> AsyncGenerator[None]:
        await self.execute(self.begin)
        try:
            yield
        except BaseException:
            with CancelScope(shield=True):
                await self.execute(self.undo)
            raise
        await self.execute(self.commit)


class ChatConnections:
    """Lends the Harness connections from the app's own pool."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    @asynccontextmanager
    async def acquire(self) -> AsyncGenerator[ChatConnection]:
        borrowed = await run_sync(self.engine.raw_connection)
        try:
            yield ChatConnection(link_of(borrowed))
        finally:
            with CancelScope(shield=True):
                await run_sync(borrowed.close)
