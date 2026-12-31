"""Copies what a chat may read of the app's own data to another SQLite file, without the secrets.

SQLite has no users, so whoever can open the app's file can read all of it. The database server only gets
this copy. views.sql has the same for PostgreSQL.

    python app_data.py /app /copy/app.db        once a minute, from the app's data folder
    python app_data.py demo.sql /copy/app.db    once, from the made-up data
"""

import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path

EVERY = 60
WANTED = {
    "chats": """
        SELECT conversation_id AS id, title, metadata ->> 'model' AS model,
            datetime(updated_at, 'auto') AS updated_at,
            coalesce(metadata ->> 'archived', 0) AS archived,
            coalesce(metadata ->> 'pinned', 0) AS pinned
        FROM chats.conversation_records WHERE scope = 'owner'""",
    "tools": """
        SELECT server, name, setting,
            server NOT IN (SELECT name FROM app.servers WHERE NOT enabled)
                AND server NOT IN (SELECT name FROM app.built_in_servers) AS server_is_on
        FROM app.tools""",
    "servers": "SELECT name, trusted, enabled, token <> '' AS has_token FROM app.servers",
    "providers": "SELECT name, kind, models, key <> '' AS has_key FROM app.providers",
    "feedback": """
        SELECT chat_id, reply_id, rating, datetime(created_at, 'unixepoch') AS created_at
        FROM app.feedback""",
}


def attach(copy: sqlite3.Connection, name: str, file: Path) -> None:
    """Without ever writing to it."""
    if not file.exists():
        raise FileNotFoundError(file.name)
    # The app's folder can't be written to from here. SQLite then needs the -wal and -shm files, which are
    # only there while the app has the database open. Without them nobody is writing to it.
    still = "" if Path(f"{file}-wal").exists() else "&immutable=1"
    copy.execute(f"ATTACH ? AS {name}", (f"{file.resolve().as_uri()}?mode=ro{still}",))


def copy_data(folder: Path, target: Path) -> None:
    """All at once, so that whoever reads the copy never sees half of it."""
    with closing(sqlite3.connect(target.as_uri(), uri=True, autocommit=True, timeout=20)) as copy:
        attach(copy, "app", folder / "app.db")
        attach(copy, "chats", folder / "conversations.db")
        copy.execute("BEGIN IMMEDIATE")
        for name, query in WANTED.items():
            copy.execute(f"DROP TABLE IF EXISTS main.{name}")
            copy.execute(f"CREATE TABLE main.{name} AS {query}")
        copy.execute("COMMIT")


def make_demo(script: Path, folder: Path) -> None:
    with closing(sqlite3.connect(folder / "app.db", autocommit=True)) as app:
        app.executescript(script.read_text())
        app.execute("ATTACH ? AS chats", (str(folder / "conversations.db"),))
        # The app has the chats in a file of their own, under another name than in PostgreSQL.
        app.execute("CREATE TABLE chats.conversation_records AS SELECT * FROM chats_conv_records")


def main(source: Path, target: Path) -> None:
    if source.is_file():
        folder = target.parent / "app"
        folder.mkdir()
        make_demo(source, folder)
        copy_data(folder, target)
        return
    while True:
        try:
            copy_data(source, target)
        except (sqlite3.Error, OSError) as error:
            # The copy stays as it was. The app may be busy, or in the middle of an update.
            print(f"No new copy this time: {error}", flush=True)
        time.sleep(EVERY)


if __name__ == "__main__":
    main(Path(sys.argv[1]).absolute(), Path(sys.argv[2]).absolute())
