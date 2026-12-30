"""The app's own SQLite file. Pydantic AI's Harness keeps chats in a separate one."""

import sqlite3
from collections.abc import Generator
from contextlib import closing, contextmanager
from pathlib import Path

MIGRATIONS = Path(__file__).parent / "migrations"


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path

    @contextmanager
    def connect(self) -> Generator[sqlite3.Connection]:
        """One transaction: committed at the end, or rolled back on an error."""
        with closing(sqlite3.connect(self.path, timeout=10)) as connection, connection:
            yield connection

    def migrate(self, folder: Path = MIGRATIONS) -> None:
        """Run each numbered SQL file once, all in one transaction."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        scripts = {int(path.name.split("_")[0]): path for path in folder.glob("*.sql")}
        with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("BEGIN IMMEDIATE")
            try:
                done: int = connection.execute("PRAGMA user_version").fetchone()[0]
                for number in sorted(n for n in scripts if n > done):
                    for statement in scripts[number].read_text().split(";\n"):
                        connection.execute(statement)
                    connection.execute(f"PRAGMA user_version = {number:d}")
                connection.execute("COMMIT")
            except BaseException:
                connection.execute("ROLLBACK")
                raise
