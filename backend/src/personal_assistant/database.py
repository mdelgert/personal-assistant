"""The app's own SQLite file. Pydantic AI's Harness keeps chats in a separate one.

SQLAlchemy talks to it, and Alembic changes its tables: see migrations/versions. The numbered SQL
files there are from before that. They only bring an older database up to the first Alembic version.
"""

import sqlite3
from collections.abc import Generator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import URL, Connection, NullPool, Table, create_engine, event
from sqlalchemy.dialects.sqlite import insert

MIGRATIONS = Path(__file__).parent / "migrations"
FIRST = "0010"
"""The tables as the numbered SQL left them."""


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
    new = insert(table).values(values)
    others = {name: new.excluded[name] for name in values if name not in table.primary_key.columns}
    keys = list(table.primary_key.columns)
    connection.execute(
        new.on_conflict_do_update(index_elements=keys, set_=others)
        if others
        else new.on_conflict_do_nothing(index_elements=keys)
    )


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.engine = create_engine(
            URL.create("sqlite", database=str(path)),
            # SQLAlchemy says when a transaction starts, below, instead of Python guessing.
            connect_args={"timeout": 10, "isolation_level": None},
            poolclass=NullPool,
            # An error would otherwise repeat keys and tool arguments in the log.
            hide_parameters=True,
        )
        event.listen(self.engine, "begin", self._begin)

    @staticmethod
    def _begin(connection: Connection) -> None:
        connection.exec_driver_sql(connection.get_execution_options().get("begin", "BEGIN"))

    @contextmanager
    def connect(self) -> Generator[Connection]:
        """One transaction: committed at the end, or rolled back on an error."""
        with self.engine.begin() as connection:
            yield connection

    def migrate(self, folder: Path = MIGRATIONS) -> None:
        """Bring the tables up to date, all in one transaction, after a backup."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            is_new = connection.execute("SELECT count(*) FROM sqlite_schema").fetchone() == (0,)
        if not is_new:
            run_numbered_sql(self.path)
        config = Config()
        config.set_main_option("script_location", str(folder).replace("%", "%%"))
        known = [each.revision for each in ScriptDirectory.from_config(config).walk_revisions()]
        engine = self.engine.execution_options(begin="BEGIN IMMEDIATE")
        with engine.begin() as connection:
            now = MigrationContext.configure(connection).get_current_revision()
            # One it doesn't know is from a newer version of the app, which this one went back from.
            if now and now not in known[1:]:
                return
            if now:
                copy_database(self.path, backup_path(self.path, now))
            config.attributes["connection"] = connection
            if not now and not is_new:
                command.stamp(config, FIRST)
            command.upgrade(config, "head")
