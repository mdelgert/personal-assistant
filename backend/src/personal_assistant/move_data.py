"""Copy everything between SQLite and PostgreSQL, while the app is stopped.

python -m personal_assistant.move_data postgresql    from SQLite to the database in PA_MOVE_TO
python -m personal_assistant.move_data sqlite        from the database in DATABASE_URL to SQLite

It copies the app's tables and all chats, compares them with the original and opens every chat. It
never changes the original. A target that already has data is refused, unless --force follows. Then
that data is backed up first, and replaced only if everything else worked.

scripts/deploy.sh <environment> migrate-db runs this, and then changes DATABASE_URL.
"""

import asyncio
import os
import sys
from collections.abc import Generator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from pg8000 import dbapi  # pyright: ignore[reportMissingTypeStubs]
from pydantic_ai.conversation_store import ConversationEntry, ConversationRecord, ConversationStore
from sqlalchemy import Connection, delete, insert, inspect, select, text
from sqlalchemy.exc import DBAPIError

from personal_assistant.backup import DATABASES, STAMP, Backups
from personal_assistant.chats import browser_messages, open_store
from personal_assistant.database import LOCK, Database, copy_database, upgrade, version_problem
from personal_assistant.postgres import ChatConnection, link_of
from personal_assistant.settings import Settings
from personal_assistant.tables import metadata

CHAT_TABLES = ("chats_conv_branches", "chats_conv_records", "chats_conv_entries")
"""Each before those it points to. The messages come last, and pictures are inside them."""
CHATS = (*CHAT_TABLES, "chats_conv_messages", "chats_media")

type Rows = dict[str, list[dict[str, Any]]]


class Refused(Exception):
    """The reason, for the owner."""


@dataclass
class Side:
    """One database, inside one transaction."""

    connection: Connection
    store: ConversationStore | None
    """None if it never had a chat."""


@contextmanager
def sqlite_files(folder: Path) -> Generator[Side]:
    """Makes them if they don't exist."""
    with closing(Database(folder / "app.db")) as database:
        database.migrate()
        with database.connect() as connection:
            yield Side(connection, open_store(database))


@contextmanager
def copy_of_sqlite(data: Path, folder: Path) -> Generator[Side]:
    """Works on copies, so the files themselves are only ever read."""
    for name in DATABASES:
        if (data / name).exists():
            copy_database(data / name, folder / name)
    with sqlite_files(folder) as side:
        yield side


@contextmanager
def postgres(address: str, *, read_only: bool) -> Generator[Side]:
    with closing(Database(address)) as database, database.connect() as connection:
        if read_only:
            connection.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
            if problem := version_problem(connection, must_be_newest=True):
                raise Refused(f"PostgreSQL {problem}")
            has_chats = "chats_conv_records" in inspect(connection).get_table_names()
        else:
            connection.execute(text("SELECT pg_advisory_xact_lock(:lock)"), {"lock": LOCK})
            if problem := version_problem(connection, must_be_newest=False):
                raise Refused(f"PostgreSQL {problem}")
            strange = set(inspect(connection).get_table_names()) - {
                *metadata.tables,
                *CHATS,
                "alembic_version",
            }
            if strange:
                raise Refused("PostgreSQL has tables of something else. Use a database of its own")
            upgrade(connection)
            has_chats = True
        chats = ChatConnection(link_of(connection.connection), in_transaction=True)
        yield Side(connection, open_store(database, chats) if has_chats else None)


def rows_of(side: Side) -> Rows:
    return {
        table.name: sorted(
            (dict(row) for row in side.connection.execute(select(table)).mappings()), key=repr
        )
        for table in metadata.sorted_tables
    }


async def records_of(side: Side) -> list[ConversationRecord]:
    if not side.store:
        return []
    return sorted(await side.store.read_records(), key=lambda record: record.conversation_id)


async def entries_of(side: Side, record: ConversationRecord) -> dict[str, ConversationEntry]:
    """Every message of a chat, with the versions that aren't shown. Each comes after its parent."""
    assert side.store  # noqa: S101
    entries: dict[str, ConversationEntry] = {}
    for end in (record.head_id, *record.branches):
        for entry in await side.store.read_history(end):
            entries.setdefault(entry.id, entry)
    return entries


async def copy_chats(source: Side, target: Side) -> None:
    assert target.store  # noqa: S101
    done: set[str] = set()
    for record in await records_of(source):
        entries = await entries_of(source, record)
        # Two chats can share their beginning.
        new = [entry for key, entry in entries.items() if key not in done]
        await target.store.write_record(record, new_entries=new, expected_revision=None)
        done.update(entries)


async def compare_chats(source: Side, target: Side) -> int:
    records = await records_of(source)
    if await records_of(target) != records:
        raise Refused("The copied chats are not the same")
    for record in records:
        entries = await entries_of(target, record)
        if entries != await entries_of(source, record):
            raise Refused("The messages of a copied chat are not the same")
        # As the page opens it.
        browser_messages([entry.message for entry in entries.values()])
    return len(records)


def copy(source: Side, target: Side) -> str:
    """Into empty tables. Returns what was copied, once it is sure that nothing is missing."""
    rows = rows_of(source)
    for table in reversed(metadata.sorted_tables):
        # A new database already has a row for Ollama.
        target.connection.execute(delete(table))
    for table in metadata.sorted_tables:
        if rows[table.name]:
            target.connection.execute(insert(table), rows[table.name])
    copied = rows_of(target)
    for name in rows:
        if copied[name] != rows[name]:
            raise Refused(f"The copied {name} are not the same")
    asyncio.run(copy_chats(source, target))
    chats = asyncio.run(compare_chats(source, target))
    counts = [f"{name} {len(found)}" for name, found in rows.items()]
    return ", ".join([f"chats {chats}", *counts])


def data_in(side: Side, folder: Path) -> str:
    """What a new database wouldn't have, or nothing."""
    with sqlite_files(folder) as new:
        fresh = rows_of(new)
    found = [f"{name} {len(rows)}" for name, rows in rows_of(side).items() if rows != fresh[name]]
    if chats := len(asyncio.run(records_of(side))):
        found.insert(0, f"chats {chats}")
    return ", ".join(found)


def save_as_backup(side: Side, backups: Backups) -> str:
    """An ordinary backup in SQLite, which personal_assistant.backup can restore."""
    name = datetime.now(UTC).strftime(STAMP)
    backups.folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=backups.data, prefix="moving-") as work:
        with sqlite_files(Path(work)) as new:
            copy(side, new)
        partial = backups.folder / f"{name}.partial"
        partial.mkdir()
        for file in DATABASES:
            copy_database(Path(work) / file, partial / file)
        partial.rename(backups.folder / name)
    return name


def refuse_or_say(found: str, *, force: bool) -> None:
    if found and not force:
        raise Refused(f"The target already has data: {found}. --force backs it up and replaces it")
    if found:
        print(f"This will be replaced: {found}")


def to_postgres(data: Path, address: str, work: Path, *, force: bool) -> str:
    if not (data / "app.db").exists():
        raise Refused(f"There is no app.db in {data}")
    with (
        copy_of_sqlite(data, work / "source") as source,
        # One transaction, so a failure leaves everything there as it was.
        postgres(address, read_only=False) as target,
    ):
        found = data_in(target, work / "new")
        refuse_or_say(found, force=force)
        if found:
            print(f"Backed up as {save_as_backup(target, Backups(data))}")
            for name in CHATS:
                if name in inspect(target.connection).get_table_names():
                    target.connection.execute(text(f'DELETE FROM "{name}"'))  # noqa: S608
        return copy(source, target)


def to_sqlite(data: Path, address: str, work: Path, *, force: bool) -> str:
    backups = Backups(data)
    with postgres(address, read_only=True) as source:
        found = ""
        if (data / "app.db").exists():
            with copy_of_sqlite(data, work / "old") as old:
                found = data_in(old, work / "new")
        refuse_or_say(found, force=force)
        if found:
            print(f"Backed up as {backups.create()}")
        # The files that are there now stay in use until the new ones are finished.
        name = save_as_backup(source, backups)
        with copy_of_sqlite(backups.folder / name, work / "check") as copied:
            chats = asyncio.run(compare_chats(source, copied))
            rows = rows_of(copied)
        backups.restore(name)
    return ", ".join([f"chats {chats}", *(f"{name} {len(each)}" for name, each in rows.items())])


def main(arguments: list[str]) -> int:
    settings = Settings.from_env()
    force = arguments[1:] == ["--force"]
    if arguments[:1] not in (["postgresql"], ["sqlite"]) or (len(arguments) > 1 and not force):
        print(__doc__)
        return 2
    try:
        with TemporaryDirectory(dir=settings.data_dir, prefix="moving-") as work:
            place = settings.data_dir, Path(work)
            if arguments[0] == "sqlite":
                if not settings.database_url:
                    raise Refused("The data is in SQLite already")
                done = to_sqlite(place[0], settings.database_url, place[1], force=force)
            else:
                address = os.environ.get("PA_MOVE_TO", "").strip()
                if settings.database_url:
                    raise Refused("The data is in PostgreSQL already")
                if not address:
                    raise Refused("PA_MOVE_TO must have the address of the new database")
                done = to_postgres(place[0], address, place[1], force=force)
    except Refused as reason:
        print(f"Nothing was changed. {reason}", file=sys.stderr)
        return 1
    except (DBAPIError, dbapi.Error, OSError) as error:
        # Never the values, and never the address.
        reason = error.orig if isinstance(error, DBAPIError) else error
        print(f"Nothing was changed. It didn't work: {reason}", file=sys.stderr)
        return 1
    print(f"Copied and compared: {done}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
