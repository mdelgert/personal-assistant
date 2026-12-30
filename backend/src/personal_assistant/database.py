"""The app's own SQLite file. Pydantic AI's Harness keeps chats in a separate one."""

import sqlite3
from collections.abc import Generator
from contextlib import closing, contextmanager
from pathlib import Path

MIGRATIONS = Path(__file__).parent / "migrations"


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


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path

    @contextmanager
    def connect(self) -> Generator[sqlite3.Connection]:
        """One transaction: committed at the end, or rolled back on an error."""
        with closing(sqlite3.connect(self.path, timeout=10)) as connection, connection:
            yield connection

    def backup_path(self, version: int) -> Path:
        return self.path.parent / "backups" / f"before-migration-{version}-{self.path.name}"

    def migrate(self, folder: Path = MIGRATIONS) -> None:
        """Run each new numbered SQL file once, all in one transaction, after a backup."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        scripts = {int(path.name.split("_")[0]): path for path in folder.glob("*.sql")}
        with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("BEGIN IMMEDIATE")
            try:
                done: int = connection.execute("PRAGMA user_version").fetchone()[0]
                waiting = sorted(number for number in scripts if number > done)
                if done and waiting:
                    copy_database(self.path, self.backup_path(done))
                for number in waiting:
                    for statement in scripts[number].read_text().split(";\n"):
                        connection.execute(statement)
                    connection.execute(f"PRAGMA user_version = {number:d}")
                connection.execute("COMMIT")
            except BaseException:
                connection.execute("ROLLBACK")
                raise
