import sqlite3
import threading
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from personal_assistant.api import create_app
from personal_assistant.backup import STAMP, Backups, expired, main
from personal_assistant.settings import Settings

from .conftest import BASE_URL, PASSWORD, only_sqlite
from .test_replies import app_with, body, client_for, echo, saved, user


def count(path: Path) -> int:
    with closing(sqlite3.connect(path)) as connection:
        return connection.execute("SELECT count(*) FROM a").fetchone()[0]


@pytest.fixture
def data(tmp_path: Path) -> Path:
    """Two databases where each write goes to both, app.db first."""
    for name in ("app.db", "conversations.db"):
        with closing(sqlite3.connect(tmp_path / name)) as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("CREATE TABLE a (x)")
    return tmp_path


@only_sqlite
def test_restore_into_an_empty_instance(
    settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = client_for(app_with(settings, echo))
    client.post("/api/chat", json=body(user("one")))
    name = Backups(settings.data_dir).create()

    empty = tmp_path / "empty"
    (empty / "backups").mkdir(parents=True)
    (settings.data_dir / "backups" / name).rename(empty / "backups" / name)
    monkeypatch.setenv("PA_DATA_DIR", str(empty))
    assert main(["restore", name]) == 0
    restored = TestClient(create_app(replace(settings, data_dir=empty)), base_url=BASE_URL)
    assert restored.get("/api/chats/chat-1").status_code == 401
    assert restored.post("/api/sign-in", json={"password": PASSWORD}).status_code == 204
    assert saved(restored) == ["one", "[one]"]


def test_restore_keeps_what_it_replaces(data: Path) -> None:
    backups = Backups(data)
    name = backups.create()
    with closing(sqlite3.connect(data / "app.db")) as connection:
        connection.execute("INSERT INTO a VALUES (1)")
        connection.commit()
        connection.execute("PRAGMA wal_checkpoint")
    replaced = backups.restore(name)
    assert (count(data / "app.db"), count(replaced / "app.db")) == (0, 1)


def test_both_copies_are_from_the_same_moment(data: Path) -> None:
    done, wrote = threading.Event(), threading.Event()

    def write() -> None:
        with (
            closing(sqlite3.connect(data / "app.db", timeout=30)) as app,
            closing(sqlite3.connect(data / "conversations.db", timeout=30)) as chats,
        ):
            while not done.is_set():
                app.execute("INSERT INTO a VALUES (1)")
                app.commit()
                chats.execute("INSERT INTO a VALUES (1)")
                chats.commit()
                wrote.set()

    writer = threading.Thread(target=write)
    writer.start()
    try:
        folders: list[Path] = []
        for _ in range(10):
            wrote.clear()
            assert wrote.wait(5)
            folders.append(data / "backups" / Backups(data).create())
    finally:
        done.set()
        writer.join()
    for folder in folders:
        assert 0 <= count(folder / "app.db") - count(folder / "conversations.db") <= 1
    assert count(folders[-1] / "app.db") > 0


@pytest.mark.parametrize("name", ["app.db", "conversations.db"])
def test_failed_backup_leaves_nothing_and_reports_it(
    data: Path, name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    backups = Backups(data)
    good = backups.create()
    (data / f"{name}-wal").unlink(missing_ok=True)
    (data / name).write_bytes(b"not a database" * 1000)
    monkeypatch.setenv("PA_DATA_DIR", str(data))
    with pytest.raises(sqlite3.DatabaseError):
        main(["create"])
    assert [path.name for path in backups.folder.iterdir()] == [good]


def test_missing_data_is_a_failure_not_an_empty_backup(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        Backups(tmp_path).create()


def test_keeps_seven_days_and_four_weeks() -> None:
    now = datetime(2026, 12, 30, 12, tzinfo=UTC)
    times = [now - timedelta(days=day, hours=hour) for day in range(60) for hour in (0, 6)]
    names = [time.strftime(STAMP) for time in times]
    kept = sorted(set(names) - set(expired(names, now)), reverse=True)
    assert [name[:13] for name in kept] == [
        "2026-12-30T12",
        "2026-12-30T06",
        *(f"2026-12-{day}T12" for day in (29, 28, 27, 26, 25, 24)),
        "2026-12-20T12",
        "2026-12-13T12",
    ]


@only_sqlite
def test_app_backs_up_daily(settings: Settings) -> None:
    app = create_app(settings)
    backups = Backups(settings.data_dir)
    old = backups.create(datetime.now(UTC) - timedelta(hours=25))
    backups.create_if_due()
    backups.create_if_due()
    assert len(backups.names()) == 2
    for name in backups.names():
        (backups.folder / name).rename(backups.folder / f"moved-{name}")
    with TestClient(app, base_url=BASE_URL):
        for _ in range(500):
            if backups.names():
                break
            threading.Event().wait(0.01)
    assert len(backups.names()) == 1
    assert old not in backups.names()
