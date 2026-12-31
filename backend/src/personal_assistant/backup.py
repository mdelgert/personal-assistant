"""Backups of both SQLite databases. One in DATABASE_URL is backed up where it is, not here.

python -m personal_assistant.backup create          prints the new backup's name
python -m personal_assistant.backup list
python -m personal_assistant.backup restore NAME    only while the app is stopped

Any failure exits with an error, so a script that asked for a backup stops too.
"""

import asyncio
import logging
import re
import shutil
import sqlite3
import sys
from collections.abc import Iterator
from contextlib import ExitStack, closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

from personal_assistant.database import copy_database
from personal_assistant.settings import Settings

DATABASES = ("app.db", "conversations.db")
STAMP = "%Y-%m-%dT%H-%M-%S-%fZ"
NAME = re.compile(r"\d{4}-\d\d-\d\dT\d\d-\d\d-\d\d-\d{6}Z")
DAYS, WEEKS = 7, 4
CHECK_EVERY = 3600


def made_at(name: str) -> datetime:
    return datetime.strptime(name, STAMP).replace(tzinfo=UTC)


def expired(names: list[str], now: datetime) -> list[str]:
    """Keeps the newest from each of 7 days and 4 weeks, and everything from the last day."""
    days: set[object] = set()
    weeks: set[object] = set()
    old: list[str] = []
    for name in sorted(names, reverse=True):
        made = made_at(name)
        day, week = made.date(), made.isocalendar()[:2]
        keep = now - made < timedelta(days=1)
        if day not in days and len(days) < DAYS:
            days.add(day)
            keep = True
        if week not in weeks and len(weeks) < WEEKS:
            weeks.add(week)
            keep = True
        if not keep:
            old.append(name)
    return old


class Backups:
    def __init__(self, data_dir: Path) -> None:
        self.data = data_dir
        self.folder = data_dir / "backups"

    def names(self) -> list[str]:
        """Newest first."""
        found = self.folder.glob("*") if self.folder.exists() else ()
        return sorted((path.name for path in found if NAME.fullmatch(path.name)), reverse=True)

    def create(self, now: datetime | None = None) -> str:
        now = now or datetime.now(UTC)
        name = now.strftime(STAMP)
        partial = self.folder / f"{name}.partial"
        partial.mkdir(parents=True)
        try:
            with ExitStack() as locks:
                # Writers wait until both copies are done, so the two always match.
                for path in self.existing():
                    lock = locks.enter_context(
                        closing(sqlite3.connect(path, timeout=30, autocommit=True))
                    )
                    lock.execute("BEGIN IMMEDIATE")
                for path in self.existing():
                    copy_database(path, partial / path.name)
            partial.rename(self.folder / name)
        except BaseException:
            shutil.rmtree(partial)
            raise
        for old in expired(self.names(), now):
            shutil.rmtree(self.folder / old)
        return name

    def existing(self) -> Iterator[Path]:
        if not (self.data / "app.db").exists():
            raise FileNotFoundError(f"There is no app.db in {self.data}")
        return (self.data / name for name in DATABASES if (self.data / name).exists())

    def restore(self, name: str) -> Path:
        """Returns the folder that now holds the replaced files."""
        if name not in self.names():
            raise FileNotFoundError(f"There is no backup named {name}")
        ready: list[tuple[Path, Path]] = []
        for source in sorted((self.folder / name).glob("*.db")):
            copy = self.data / f"{source.name}.restoring"
            copy_database(source, copy)
            ready.append((copy, self.data / source.name))
        replaced = self.folder / f"replaced-{datetime.now(UTC).strftime(STAMP)}"
        replaced.mkdir()
        for database in DATABASES:
            for suffix in ("", "-wal", "-shm"):
                current = self.data / f"{database}{suffix}"
                if current.exists():
                    current.rename(replaced / current.name)
        for copy, target in ready:
            copy.rename(target)
        return replaced

    def create_if_due(self) -> None:
        names = self.names()
        if not names or datetime.now(UTC) - made_at(names[0]) >= timedelta(days=1):
            self.create()

    async def run_daily(self) -> None:
        while True:
            try:
                await asyncio.to_thread(self.create_if_due)
            except Exception:
                logging.getLogger("uvicorn.error").exception(
                    "The daily backup failed. It will be tried again in an hour."
                )
            await asyncio.sleep(CHECK_EVERY)


def main(arguments: list[str]) -> int:
    settings = Settings.from_env()
    if settings.database_url:
        print(
            "The app's data is in the database in DATABASE_URL. Back it up there, for example with "
            "pg_dump: see docs/EXTERNAL_DATABASE.md",
            file=sys.stderr,
        )
        return 1
    backups = Backups(settings.data_dir)
    match arguments:
        case ["create"]:
            print(backups.create())
        case ["list"]:
            print("\n".join(backups.names()) or "No backups yet")
        case ["restore", name]:
            print(f"Restored {name}. The replaced files are in {backups.restore(name)}")
        case _:
            print(__doc__)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
