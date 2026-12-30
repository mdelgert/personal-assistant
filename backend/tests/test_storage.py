import asyncio
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.conversation import Conversation
from pydantic_ai.messages import ModelRequest, ModelResponse, TextPart, UserPromptPart

from personal_assistant.api import create_app
from personal_assistant.chats import OWNER, check_chats, open_store, title_of
from personal_assistant.database import Database, copy_database
from personal_assistant.settings import Settings

from .conftest import BASE_URL

OLD_CHATS = Path(__file__).parent / "saved/conversations-harness-1.0.0.sql"


def write(folder: Path, name: str, sql: str) -> None:
    folder.mkdir(exist_ok=True)
    (folder / name).write_text(sql)


def query(path: Path, sql: str) -> list[tuple[object, ...]]:
    with closing(sqlite3.connect(path)) as connection:
        return connection.execute(sql).fetchall()


def test_migrations_run_once_in_order_after_a_backup(tmp_path: Path) -> None:
    folder, database = tmp_path / "sql", Database(tmp_path / "app.db")
    write(folder, "0001_a.sql", "CREATE TABLE a (x);\nINSERT INTO a VALUES (1);\n")
    database.migrate(folder)
    assert not database.backup_path(1).exists()
    write(folder, "0010_c.sql", "INSERT INTO a SELECT max(x) * 10 FROM a;\n")
    write(folder, "0002_b.sql", "INSERT INTO a VALUES (2);\n")
    for _ in range(2):
        database.migrate(folder)
    assert query(database.path, "SELECT x FROM a") == [(1,), (2,), (20,)]
    assert query(database.backup_path(1), "SELECT x FROM a") == [(1,)]


def test_failed_migration_changes_nothing(tmp_path: Path) -> None:
    folder, database = tmp_path / "sql", Database(tmp_path / "app.db")
    write(folder, "0001_a.sql", "CREATE TABLE a (x);\n")
    database.migrate(folder)
    write(folder, "0002_b.sql", "INSERT INTO a VALUES (2);\nDROP TABLE missing;\n")
    with pytest.raises(sqlite3.OperationalError):
        database.migrate(folder)
    assert query(database.path, "SELECT x FROM a") == []
    assert query(database.path, "PRAGMA user_version") == [(1,)]


def test_failed_backup_stops_the_migration(tmp_path: Path) -> None:
    folder, database = tmp_path / "sql", Database(tmp_path / "app.db")
    write(folder, "0001_a.sql", "CREATE TABLE a (x);\n")
    database.migrate(folder)
    write(folder, "0002_b.sql", "INSERT INTO a VALUES (2);\n")
    (tmp_path / "backups").write_text("a file where the folder should go")
    with pytest.raises(FileExistsError):
        database.migrate(folder)
    assert query(database.path, "SELECT x FROM a") == []


def test_copy_includes_writes_still_in_the_wal(tmp_path: Path) -> None:
    source, target = tmp_path / "a.db", tmp_path / "copies/a.db"
    with closing(sqlite3.connect(source)) as connection:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("CREATE TABLE a (x)")
        connection.execute("INSERT INTO a VALUES (1)")
        connection.commit()
        copy_database(source, target)
    assert query(target, "SELECT x FROM a") == [(1,)]
    assert [path.name for path in target.parent.iterdir()] == ["a.db"]


def test_chats_from_an_older_library_still_open(settings: Settings, owner: TestClient) -> None:
    with closing(sqlite3.connect(settings.data_dir / "conversations.db")) as connection:
        connection.executescript(OLD_CHATS.read_text())
    restarted = TestClient(create_app(settings), base_url=BASE_URL, cookies=owner.cookies)
    (chat,) = restarted.get("/api/chats").json()
    assert (chat["id"], chat["title"]) == ("old-chat", "Colours")
    messages = restarted.get("/api/chats/old-chat").json()["messages"]
    assert [message["role"] for message in messages] == ["user", "assistant"] * 2
    # The long message is kept apart from the others, so check that it comes back.
    assert len(messages[2]["parts"][0]["text"]) > 65536
    assert asyncio.run(check_chats(open_store(settings.data_dir))) == 1


async def save_chat(settings: Settings, scope: str) -> None:
    history = [
        ModelRequest(parts=[UserPromptPart("Hello")]),
        ModelResponse(parts=[TextPart("Hi there")]),
    ]
    conversation = Conversation(messages=history, conversation_id=f"chat-{scope}")
    await open_store(settings.data_dir).save(conversation, scope=scope)


@pytest.mark.anyio
async def test_chat_survives_a_restart(settings: Settings, owner: TestClient) -> None:
    await save_chat(settings, OWNER)
    await save_chat(settings, "someone-else")
    restarted = TestClient(create_app(settings), base_url=BASE_URL, cookies=owner.cookies)
    assert [chat["id"] for chat in restarted.get("/api/chats").json()] == ["chat-owner"]
    messages = restarted.get("/api/chats/chat-owner").json()["messages"]
    assert [part["text"] for m in messages for part in m["parts"]] == ["Hello", "Hi there"]
    assert restarted.get("/api/chats/chat-someone-else").status_code == 404
    assert restarted.get("/api/chats/missing").status_code == 404


def test_title_is_the_start_of_the_first_message() -> None:
    def title(text: str) -> str:
        return title_of([ModelRequest(parts=[UserPromptPart(text)])])

    assert title("Plan\n my   trip") == "Plan my trip"
    assert title("word " * 50).endswith("…") and len(title("word " * 50)) == 61
    assert title("  ") == "New chat"
