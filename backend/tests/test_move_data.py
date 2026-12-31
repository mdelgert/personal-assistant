"""Moving everything between SQLite and PostgreSQL. Most need a real one: `make test-postgres`."""

import asyncio
import hashlib
from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic_ai.conversation import Conversation
from pydantic_ai.messages import (
    BinaryContent,
    ModelRequest,
    ModelResponse,
    TextPart,
    UserPromptPart,
)
from sqlalchemy import insert, make_url, text

from personal_assistant import move_data
from personal_assistant.backup import Backups
from personal_assistant.chats import OWNER, check_chats, open_store
from personal_assistant.database import Database
from personal_assistant.tables import metadata

from .conftest import SERVER, only_postgres

type Move = Callable[..., int]
type Said = pytest.CaptureFixture[str]

SECRET = "my-secret"  # noqa: S105
ROWS = {
    "sessions": {"token_hash": "t", "credential": "c", "expires_at": 1798689149.123456},
    "feedback": {"chat_id": "a", "reply_id": "r", "rating": "positive", "created_at": 1.1},
    "tools": {
        "server": "notes",
        "name": "save",
        "fingerprint": "f",
        "definition": '{"description": "日本 🎉"}',
        "setting": "blocked",
        "reviewed": True,
    },
    "approvals": {
        "chat_id": "a",
        "call_id": "c",
        "server": "notes",
        "tool": "save",
        "fingerprint": "f",
        "arguments": "{}",
        "offer_always": False,
        "expires_at": 9999999999.5,
        "used": False,
    },
    "servers": {"name": "web", "url": "http://x", "trusted": True, "token": "e", "enabled": False},
    "built_in_servers": {"name": "clock", "state": "off"},
    "providers": {"name": "mine", "kind": "openai", "url": "", "key": "k", "models": "[]"},
    "provider_notes": {"name": "mine", "note": "off"},
    "preferences": {"name": "instructions", "value": "Be brief.\nÜ"},
}


async def add_chats(database: Database, *names: str) -> None:
    store = open_store(database)
    for name in names:
        question = UserPromptPart(
            [f"{name}: \0 日本", BinaryContent(b"\x89PNG" * 50_000, media_type="image/png")]
        )
        chat = Conversation(messages=[ModelRequest(parts=[question])], conversation_id=name)
        await store.save(chat, scope=OWNER)
        chat = await store.load(name, scope=OWNER)
        assert chat
        chat.messages.append(ModelResponse(parts=[TextPart("An answer")]))
        await store.save(chat, scope=OWNER)
        # Another answer to the same question. The first one stays, out of sight.
        chat = await store.load(name, scope=OWNER)
        assert chat
        chat.messages[-1:] = [ModelResponse(parts=[TextPart("A better answer")])]
        await store.save(chat, scope=OWNER)
        await store.update(name, title=f"About {name}", metadata={"pinned": True}, scope=OWNER)


def fill(database: Database, *chats: str) -> None:
    database.migrate()
    with database.connect() as connection:
        for name, row in ROWS.items():
            connection.execute(insert(metadata.tables[name]).values(row))
    asyncio.run(add_chats(database, *chats))


def everything(database: Database) -> object:
    async def chats() -> object:
        store = open_store(database)
        records = sorted(await store.read_records(), key=lambda record: record.conversation_id)
        ends = [(record, end) for record in records for end in (record.head_id, *record.branches)]
        return records, [await store.read_history(end) for _, end in ends]

    with database.connect() as connection:
        rows = move_data.rows_of(move_data.Side(connection, None))
    return rows, asyncio.run(chats())


def files(data: Path) -> dict[str, str]:
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in data.glob("*.db")}


@pytest.fixture
def data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "data"
    folder.mkdir()
    monkeypatch.setenv("PA_DATA_DIR", str(folder))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    return folder


@pytest.fixture
def move(monkeypatch: pytest.MonkeyPatch, database_url: str) -> Move:
    def run(target: str, *options: str) -> int:
        if target == "postgresql":
            monkeypatch.delenv("DATABASE_URL", raising=False)
            monkeypatch.setenv("PA_MOVE_TO", database_url)
        else:
            monkeypatch.setenv("DATABASE_URL", database_url)
        return move_data.main([target, *options])

    return run


@only_postgres
def test_there_and_back_everything_is_the_same(
    data: Path, database_url: str, move: Move, capsys: Said
) -> None:
    fill(Database(data / "app.db"), "a", "b")
    before, original = files(data), everything(Database(data / "app.db"))
    assert move("postgresql") == 0, capsys.readouterr()
    assert "chats 2, " in capsys.readouterr().out
    assert files(data) == before
    external = Database(database_url)
    assert everything(external) == original
    assert asyncio.run(check_chats(open_store(external))) == 2

    # A change there comes back too, and the old files are kept.
    asyncio.run(add_chats(external, "c"))
    changed = everything(external)
    assert move("sqlite") == 1
    assert "already has data: chats 2" in capsys.readouterr().err
    assert files(data) == before
    assert move("sqlite", "--force") == 0
    assert everything(Database(data / "app.db")) == changed
    assert everything(external) == changed
    backups = Backups(data)
    said = capsys.readouterr().out
    [name] = [name for name in backups.names() if f"Backed up as {name}" in said]
    backups.restore(name)
    assert everything(Database(data / "app.db")) == original
    assert not list(data.glob("moving-*"))


@only_postgres
def test_to_sqlite_when_there_was_none(data: Path, database_url: str, move: Move) -> None:
    fill(Database(database_url), "a")
    assert move("sqlite") == 0
    assert everything(Database(data / "app.db")) == everything(Database(database_url))


@only_postgres
def test_no_chats_at_all(data: Path, database_url: str, move: Move) -> None:
    Database(database_url).migrate()
    assert move("sqlite") == 0
    assert move("postgresql") == 0


@only_postgres
def test_a_target_with_data_needs_force_and_is_backed_up(
    data: Path, database_url: str, move: Move, capsys: Said
) -> None:
    fill(Database(data / "app.db"), "a")
    external = Database(database_url)
    fill(external, "old", "older")
    there = everything(external)
    assert move("postgresql") == 1
    assert "already has data: chats 2, approvals 1, " in capsys.readouterr().err
    assert everything(external) == there
    assert move("postgresql", "--force") == 0
    assert "This will be replaced: chats 2" in capsys.readouterr().out
    assert everything(external) == everything(Database(data / "app.db"))
    [name] = Backups(data).names()
    Backups(data).restore(name)
    assert everything(Database(data / "app.db")) == there


@only_postgres
@pytest.mark.parametrize("fails", ["save_as_backup", "copy_chats", "compare_chats"])
@pytest.mark.parametrize("target", ["postgresql", "sqlite"])
def test_a_failure_leaves_both_as_they_were(
    data: Path,
    database_url: str,
    move: Move,
    monkeypatch: pytest.MonkeyPatch,
    fails: str,
    target: str,
) -> None:
    fill(Database(data / "app.db"), "a")
    fill(Database(database_url), "old")
    before, there = everything(Database(data / "app.db")), everything(Database(database_url))
    real = getattr(move_data, fails)
    calls: list[int] = []

    def broken(*arguments: object) -> object:
        # The first copy is the backup. The second is the one that matters.
        calls.append(1)
        if fails == "save_as_backup" or len(calls) == 2 or target == "sqlite":
            raise OSError("the disk is full")
        return real(*arguments)

    monkeypatch.setattr(move_data, fails, broken)
    assert move(target, "--force") == 1
    assert everything(Database(data / "app.db")) == before
    assert everything(Database(database_url)) == there
    assert not list(data.glob("moving-*"))


@only_postgres
def test_a_database_of_something_else_is_refused(
    data: Path, database_url: str, move: Move, capsys: Said
) -> None:
    fill(Database(data / "app.db"), "a")
    with Database(database_url).connect() as connection:
        connection.execute(text("CREATE TABLE theirs (x TEXT)"))
    assert move("postgresql", "--force") == 1
    assert "something else" in capsys.readouterr().err


@only_postgres
def test_a_newer_or_older_database_is_refused(
    data: Path, database_url: str, move: Move, capsys: Said
) -> None:
    assert move("sqlite") == 1
    assert "isn't up to date" in capsys.readouterr().err
    Database(database_url).migrate()
    with Database(database_url).connect() as connection:
        connection.execute(text("UPDATE alembic_version SET version_num = '9999'"))
    assert move("sqlite") == 1
    assert "newer version" in capsys.readouterr().err


@only_postgres
def test_a_wrong_password_is_not_repeated(
    data: Path, monkeypatch: pytest.MonkeyPatch, capsys: Said
) -> None:
    fill(Database(data / "app.db"))
    wrong = make_url(SERVER).set(password=SECRET).render_as_string(hide_password=False)
    monkeypatch.setenv("PA_MOVE_TO", wrong)
    assert move_data.main(["postgresql"]) == 1
    said = capsys.readouterr()
    assert "Nothing was changed" in said.err and SECRET not in said.out + said.err


def test_a_server_that_is_down(data: Path, monkeypatch: pytest.MonkeyPatch, capsys: Said) -> None:
    fill(Database(data / "app.db"), "a")
    before = everything(Database(data / "app.db"))
    monkeypatch.setenv("PA_MOVE_TO", f"postgresql://me:{SECRET}@127.0.0.1:9/name?sslmode=disable")
    assert move_data.main(["postgresql"]) == 1
    said = capsys.readouterr()
    assert "Nothing was changed" in said.err and SECRET not in said.out + said.err
    assert everything(Database(data / "app.db")) == before


def test_what_makes_no_sense_is_refused(
    data: Path, monkeypatch: pytest.MonkeyPatch, capsys: Said
) -> None:
    assert move_data.main([]) == 2
    assert move_data.main(["sqlite", "--fast"]) == 2
    assert move_data.main(["sqlite"]) == 1
    assert "in SQLite already" in capsys.readouterr().err
    assert move_data.main(["postgresql"]) == 1
    assert "PA_MOVE_TO" in capsys.readouterr().err
    monkeypatch.setenv("PA_MOVE_TO", "postgresql://me@db/name")
    assert move_data.main(["postgresql"]) == 1
    assert "no app.db" in capsys.readouterr().err
