"""What the demo kit's database servers may read of the app's data: no secrets, and no writing."""

import asyncio
import importlib.util
import sqlite3
from collections.abc import Generator
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from pydantic_ai.conversation import Conversation
from pydantic_ai.messages import ModelRequest, UserPromptPart
from sqlalchemy import inspect, make_url, text
from sqlalchemy.exc import DBAPIError

from personal_assistant.chats import OWNER, open_store
from personal_assistant.database import Database, database_for, put
from personal_assistant.postgres import postgres_engine
from personal_assistant.settings import Settings
from personal_assistant.tables import metadata, providers, servers, sessions, tools

from .conftest import only_postgres, only_sqlite

KIT = Path(__file__).parents[2] / "docker/mcp-demo/database"
SECRET = "made-up-secret"  # noqa: S105


def load_script() -> Any:
    spec = importlib.util.spec_from_file_location("app_data", KIT / "app_data.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


app_data = load_script()


@pytest.fixture
def app(settings: Settings) -> Database:
    """The app's real tables, with secrets wherever they can be, and a table nobody listed."""
    database = database_for(settings)
    database.migrate()
    with database.connect() as connection:
        put(connection, sessions, token_hash=f"{SECRET}-1", credential=f"{SECRET}-2", expires_at=1)
        address = f"https://garden.example/mcp?key={SECRET}-3"
        for name, on in (("search", True), ("garden", False)):
            put(
                connection, servers, name=name, url=address, trusted=False, token=SECRET, enabled=on
            )
            put(
                connection,
                tools,
                server=name,
                name="look",
                fingerprint=f"{SECRET}-4",
                definition=f"{SECRET}-5",
                setting="always_allow",
                reviewed=True,
            )
        key = f"{SECRET}-6"
        put(connection, providers, name="cloud", kind="openai", url=address, key=key, models="[]")
        connection.execute(text("CREATE TABLE added_later (value text)"))
        connection.execute(text("INSERT INTO added_later VALUES (:value)"), {"value": SECRET})

    async def chat() -> None:
        store = open_store(database)
        said = ModelRequest(parts=[UserPromptPart(content=f"My password is {SECRET}")])
        await store.save(Conversation(messages=[said], conversation_id="one"), scope=OWNER)
        await store.update("one", title="Hello", metadata={"model": "small"}, scope=OWNER)

    asyncio.run(chat())
    return database


def check_what_is_read(found: dict[str, list[dict[str, Any]]]) -> None:
    assert SECRET not in str(found)
    chat = found["chats"][0]
    assert (chat["id"], chat["title"], chat["model"], chat["archived"]) == (
        "one",
        "Hello",
        "small",
        0,
    )
    assert str(chat["updated_at"]).startswith("20")
    assert {tool["server"]: tool["server_is_on"] for tool in found["tools"]} == {
        "search": True,
        "garden": False,
    }
    assert found["tools"][0]["setting"] == "always_allow"
    assert found["servers"][0]["has_token"]
    assert {p["name"]: p["has_key"] for p in found["providers"]} == {"ollama": False, "cloud": True}


@only_sqlite
def test_the_sqlite_copy_has_no_secrets(app: Database, tmp_path: Path) -> None:
    assert app.path
    copy = tmp_path / "copy.db"
    app_data.copy_data(app.path.parent, copy)
    app_data.copy_data(app.path.parent, copy)  # And again, over the last one.
    assert SECRET.encode() not in copy.read_bytes()
    with closing(sqlite3.connect(f"{copy.as_uri()}?mode=ro", uri=True)) as reader:
        reader.row_factory = sqlite3.Row
        names = {row[0] for row in reader.execute("SELECT name FROM sqlite_schema")}
        assert names == set(app_data.WANTED)
        check_what_is_read(
            {n: [dict(row) for row in reader.execute(f"SELECT * FROM {n}")] for n in names}  # noqa: S608
        )
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            reader.execute("DELETE FROM chats")


@only_sqlite
def test_a_failed_copy_leaves_the_last_one(app: Database, tmp_path: Path) -> None:
    assert app.path
    copy = tmp_path / "copy.db"
    app_data.copy_data(app.path.parent, copy)
    with app.connect() as connection:
        connection.execute(text("DROP TABLE feedback"))
    with pytest.raises(sqlite3.OperationalError):
        app_data.copy_data(app.path.parent, copy)
    with closing(sqlite3.connect(copy)) as reader:
        assert reader.execute("SELECT id FROM chats").fetchall() == [("one",)]


@pytest.fixture
def reader(app: Database, database_url: str) -> Generator[Database]:
    with app.connect() as connection:
        connection.exec_driver_sql((KIT / "views.sql").read_text())
        connection.exec_driver_sql((KIT / "demo-password.sql").read_text())
    address = make_url(database_url).set(username="chat_reader", password="demo")  # noqa: S106
    # Its own engine, because the user can only be removed once it has left.
    engine = postgres_engine(address.render_as_string(hide_password=False))
    database = Database(database_url)
    database.engine.dispose()
    database.engine = engine
    yield database
    engine.dispose()
    with app.connect() as connection:
        connection.exec_driver_sql("DROP OWNED BY chat_reader; DROP ROLE chat_reader")


@only_postgres
def test_the_postgres_user_reads_the_views_and_nothing_else(
    app: Database, reader: Database
) -> None:
    def refused(query: str, may_write: bool = False) -> None:
        with reader.connect() as connection:
            connection.execute(text(f"SET TRANSACTION READ {'WRITE' if may_write else 'ONLY'}"))
            with pytest.raises(DBAPIError, match="42501" if may_write else "42501|25006"):
                connection.execute(text(query))
            connection.rollback()

    with reader.connect() as connection:
        names = inspect(connection).get_view_names("readable")
        assert set(names) == set(app_data.WANTED)
        check_what_is_read(
            {
                n: [dict(row) for row in connection.execute(text(f"SELECT * FROM {n}")).mappings()]  # noqa: S608
                for n in names
            }
        )
    with app.connect() as connection:
        hidden = inspect(connection).get_table_names("public")
    assert {"added_later", "sessions", "providers", "chats_conv_messages"} <= set(hidden)
    for name in hidden:
        refused(f"SELECT * FROM public.{name}")  # noqa: S608
    # Its rights stop it, not only the read-only setting, which it could turn off.
    for query in (
        "DELETE FROM readable.chats",
        "UPDATE readable.tools SET setting = 'always_allow'",
        "INSERT INTO public.sessions VALUES ('a', 'b', 1)",
        "CREATE TABLE public.mine (a int)",
    ):
        refused(query)
        refused(query, may_write=True)


def test_the_made_up_data_and_the_servers_descriptions_match_the_app(tmp_path: Path) -> None:
    app_data.make_demo(KIT / "demo.sql", tmp_path)
    app_data.copy_data(tmp_path, tmp_path / "copy.db")
    assert SECRET.encode() in (tmp_path / "app.db").read_bytes()
    assert SECRET.encode() not in (tmp_path / "copy.db").read_bytes()
    with closing(sqlite3.connect(tmp_path / "app.db")) as made_up:
        for name in ("sessions", "feedback", "tools", "servers", "built_in_servers", "providers"):
            columns = [row[1] for row in made_up.execute(f"PRAGMA table_info({name})")]
            assert columns == list(metadata.tables[name].columns.keys())
    with closing(sqlite3.connect(tmp_path / "copy.db")) as copy:
        for name in app_data.WANTED:
            columns = ", ".join(row[1] for row in copy.execute(f"PRAGMA table_info({name})"))
            assert f"{name}({columns})" in (KIT / "dbhub.toml").read_text()
