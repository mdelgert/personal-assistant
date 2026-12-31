"""The app's own tables: in a SQLite file, or in PostgreSQL if DATABASE_URL is set.

Pydantic AI's Harness keeps the chats: in a second SQLite file, or in the same PostgreSQL database.

SQLAlchemy talks to it, and Alembic changes its tables: see migrations/versions. The numbered SQL
files there are from before that. They only bring an older database up to the first Alembic version.
"""

import sqlite3
import time
from collections.abc import Generator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import (
    URL,
    Connection,
    Engine,
    NullPool,
    Table,
    create_engine,
    event,
    func,
    select,
)
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.exc import DBAPIError

from personal_assistant.postgres import may_still_start, postgres_engine
from personal_assistant.settings import Settings

MIGRATIONS = Path(__file__).parent / "migrations"
FIRST = "0010"
"""The tables as the numbered SQL left them."""
STARTS_IN = 60
"""Seconds that PostgreSQL may take to answer when the app starts, such as after a power cut."""
pause = time.sleep
LOCK = 8710
"""Any number, as long as it is always the same."""


def copy_database(source: Path, target: Path) -> None:
    """A consistent copy, even while the app is writing. It replaces the target only when done."""
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(f"{target.name}.partial")
    partial.unlink(missing_ok=True)
    with (
        closing(sqlite3.connect(f"{source.as_uri()}?mode=ro", uri=True)) as original,
        closing(sqlite3.connect(partial)) as copy,
    ):
        original.backup(copy)
        # A single self-contained file, with no -wal file beside it.
        copy.execute("PRAGMA journal_mode = DELETE")
        if copy.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise sqlite3.DatabaseError(f"The copy of {source.name} is damaged")
    partial.replace(target)


def run_numbered_sql(path: Path, folder: Path = MIGRATIONS) -> None:
    """Run each new numbered SQL file once, all in one transaction, after a backup."""
    scripts = {int(file.name.split("_")[0]): file for file in folder.glob("*.sql")}
    with closing(sqlite3.connect(path, autocommit=True)) as connection:
        connection.execute("BEGIN IMMEDIATE")
        try:
            done: int = connection.execute("PRAGMA user_version").fetchone()[0]
            waiting = sorted(number for number in scripts if number > done)
            if done and waiting:
                copy_database(path, backup_path(path, str(done)))
            for number in waiting:
                for statement in scripts[number].read_text().split(";\n"):
                    connection.execute(statement)
                connection.execute(f"PRAGMA user_version = {number:d}")
            connection.execute("COMMIT")
        except BaseException:
            connection.execute("ROLLBACK")
            raise


def backup_path(path: Path, version: str) -> Path:
    return path.parent / "backups" / f"before-migration-{version}-{path.name}"


def put(connection: Connection, table: Table, **values: Any) -> None:
    """Add a row, or replace the one with the same key."""
    dialect = sqlite if connection.dialect.name == "sqlite" else postgresql
    new = dialect.insert(table).values(values)
    others = {name: new.excluded[name] for name in values if name not in table.primary_key.columns}
    keys = list(table.primary_key.columns)
    connection.execute(
        new.on_conflict_do_update(index_elements=keys, set_=others)
        if others
        else new.on_conflict_do_nothing(index_elements=keys)
    )


class Database:
    """A SQLite file, or the PostgreSQL database at an address."""

    def __init__(self, place: Path | str) -> None:
        self.path = place if isinstance(place, Path) else None
        self.engine = sqlite_engine(place) if isinstance(place, Path) else postgres_engine(place)

    @contextmanager
    def connect(self) -> Generator[Connection]:
        """One transaction: committed at the end, or rolled back on an error."""
        with self.engine.begin() as connection:
            yield connection

    def close(self) -> None:
        self.engine.dispose()

    def wait_until_up(self) -> None:
        """A database that only starts more slowly than the app is no reason to give up."""
        until = time.monotonic() + STARTS_IN
        while True:
            try:
                with self.engine.connect():
                    return
            except (DBAPIError, OSError) as error:
                reason = error.orig if isinstance(error, DBAPIError) else error
                if reason and may_still_start(reason) and time.monotonic() < until:
                    pause(1)
                    continue
                raise SystemExit(f"The database in DATABASE_URL can't be used: {reason}") from None

    def migrate(self, folder: Path = MIGRATIONS) -> None:
        """Bring the tables up to date, all in one transaction, after a backup if it is SQLite."""
        has_older_tables = bool(self.path) and prepare_sqlite(self.path)
        if not self.path:
            self.wait_until_up()
        config = alembic(folder)
        known = versions(config)
        try:
            with self.engine.execution_options(begin="BEGIN IMMEDIATE").begin() as connection:
                if not self.path:
                    # One start at a time. SQLite's BEGIN IMMEDIATE does the same.
                    connection.execute(select(func.pg_advisory_xact_lock(LOCK)))
                now = MigrationContext.configure(connection).get_current_revision()
                # One it doesn't know is from a newer version of the app, so this one went back.
                if now and now not in known[1:]:
                    return
                if now and self.path:
                    copy_database(self.path, backup_path(self.path, now))
                config.attributes["connection"] = connection
                if has_older_tables and not now:
                    command.stamp(config, FIRST)
                command.upgrade(config, "head")
        except (DBAPIError, OSError) as error:
            if self.path:
                raise
            reason = error.orig if isinstance(error, DBAPIError) else error
            raise SystemExit(f"The database in DATABASE_URL can't be used: {reason}") from None


def alembic(folder: Path = MIGRATIONS) -> Config:
    config = Config()
    config.set_main_option("script_location", str(folder).replace("%", "%%"))
    return config


def versions(config: Config) -> list[str]:
    """Newest first."""
    return [each.revision for each in ScriptDirectory.from_config(config).walk_revisions()]


def upgrade(connection: Connection) -> None:
    """In a transaction that is already open."""
    config = alembic()
    config.attributes["connection"] = connection
    command.upgrade(config, "head")


def version_problem(connection: Connection, *, must_be_newest: bool) -> str:
    """Why this version of the app shouldn't copy to or from it, or nothing."""
    known = versions(alembic())
    now = MigrationContext.configure(connection).get_current_revision()
    if now and now not in known:
        return "was used by a newer version of the app"
    if must_be_newest and now != known[0]:
        return "isn't up to date. Start this version of the app with it first"
    return ""


def database_for(settings: Settings) -> Database:
    return Database(settings.database_url or settings.data_dir / "app.db")


def sqlite_engine(path: Path) -> Engine:
    engine = create_engine(
        URL.create("sqlite", database=str(path)),
        # SQLAlchemy says when a transaction starts, below, instead of Python guessing.
        connect_args={"timeout": 10, "isolation_level": None},
        poolclass=NullPool,
        # An error would otherwise repeat keys and tool arguments in the log.
        hide_parameters=True,
    )

    def begin(connection: Connection) -> None:
        connection.exec_driver_sql(connection.get_execution_options().get("begin", "BEGIN"))

    event.listen(engine, "begin", begin)
    return engine


def prepare_sqlite(path: Path) -> bool:
    """Whether it had tables already. Any from before Alembic now match its first version."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, autocommit=True)) as connection:
        connection.execute("PRAGMA journal_mode = WAL")
        if connection.execute("SELECT count(*) FROM sqlite_schema").fetchone() == (0,):
            return False
    run_numbered_sql(path)
    return True
