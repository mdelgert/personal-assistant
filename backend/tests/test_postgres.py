"""What only an external database can do wrong. `make test-postgres` runs these with a real one."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from pydantic_ai.conversation import Conversation
from pydantic_ai.messages import ModelRequest, UserPromptPart
from sqlalchemy import insert, make_url, text
from sqlalchemy.exc import DBAPIError

from personal_assistant.backup import main
from personal_assistant.chats import OWNER, open_store
from personal_assistant.database import FIRST, Database
from personal_assistant.preferences import Preferences
from personal_assistant.settings import Settings
from personal_assistant.tables import metadata, tools

from .conftest import only_postgres
from .test_storage import with_next_migration

SECRET = "my-secret"  # noqa: S105


@pytest.fixture
def database(database_url: str) -> Database:
    database = Database(database_url)
    database.migrate()
    return database


def version(database: Database) -> str | None:
    with database.connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()


@pytest.mark.parametrize(
    "address",
    [
        f"mysql://me:{SECRET}@db/name",
        f"postgresql://me:{SECRET}@db",
        f"postgresql://me:{SECRET}@/name",
        f"{SECRET}@db",
        f"postgresql://me:{SECRET}@db:port/name",
        f"postgresql://me:{SECRET}@db/name?sslmode=require",
        f"postgresql://me:{SECRET}@db/name?sslmode=prefer",
        f"postgresql://me:{SECRET}@db/name?options=x",
        f"postgresql://me:{SECRET}@db/name?sslrootcert=/missing",
    ],
)
def test_a_wrong_address_stops_the_app_without_repeating_it(address: str) -> None:
    with pytest.raises(SystemExit) as stopped:
        Database(address)
    assert "DATABASE_URL" in str(stopped.value)
    assert SECRET not in str(stopped.value)


def test_a_database_that_is_down_stops_the_app_without_the_password() -> None:
    with pytest.raises(SystemExit) as stopped:
        Database(f"postgresql://me:{SECRET}@127.0.0.1:9/name").migrate()
    assert "can't be used" in str(stopped.value)
    assert SECRET not in str(stopped.value)


def test_settings_do_not_show_the_address() -> None:
    settings = Settings.from_env({"DATABASE_URL": f"postgresql://me:{SECRET}@db/name"})
    assert SECRET in settings.database_url
    assert SECRET not in repr(settings)


@pytest.mark.parametrize("command", [["create"], ["list"], ["restore", "any"]])
def test_the_apps_own_backup_refuses(
    command: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("DATABASE_URL", f"postgresql://me:{SECRET}@db/name")
    assert main(command) == 1
    said = capsys.readouterr()
    assert "pg_dump" in said.err
    assert SECRET not in said.err + said.out


@only_postgres
def test_the_tables_are_as_described(database: Database) -> None:
    with database.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        differences = compare_metadata(context, metadata)
    assert not [each for each in differences if "chats_" not in str(each)]


@only_postgres
def test_two_starts_at_once_make_the_tables_once(database_url: str) -> None:
    with ThreadPoolExecutor(4) as pool:
        starts = [pool.submit(Database(database_url).migrate) for _ in range(4)]
    for start in starts:
        start.result()
    assert version(Database(database_url)) == FIRST


@only_postgres
def test_a_later_migration_and_going_back(database: Database, tmp_path: Path) -> None:
    broken = 'op.execute("CREATE TABLE a (x TEXT)"); op.execute("DROP TABLE missing")'
    with pytest.raises(SystemExit):
        database.migrate(with_next_migration(tmp_path / "broken", broken))
    assert version(database) == FIRST
    works = 'op.execute("CREATE TABLE a (x TEXT)")'
    database.migrate(with_next_migration(tmp_path / "works", works))
    assert version(database) == "0011"
    # This version doesn't know 0011.
    database.migrate()
    Preferences(database).set("voice", "works")
    assert version(database) == "0011"


@only_postgres
@pytest.mark.parametrize("wrong", ["certificate", "encryption", "password"])
def test_only_a_checked_and_encrypted_connection(database_url: str, wrong: str) -> None:
    address = make_url(database_url)
    if wrong == "certificate":
        # Without the authority, this computer has no reason to trust the server.
        address = address.set(query={})
    elif wrong == "encryption":
        address = address.set(query={"sslmode": "disable"})
    else:
        address = address.set(password=SECRET)
    with pytest.raises(SystemExit) as stopped:
        Database(address.render_as_string(hide_password=False)).migrate()
    assert SECRET not in str(stopped.value)


@only_postgres
def test_a_lost_connection_is_replaced(database: Database) -> None:
    preferences = Preferences(database)
    preferences.set("voice", "kept")
    with pytest.raises(DBAPIError), database.connect() as connection:
        connection.execute(text("SELECT pg_terminate_backend(pg_backend_pid())"))
    assert preferences.get("voice") == "kept"


@only_postgres
def test_an_error_does_not_repeat_the_row(database: Database) -> None:
    row = {"server": "s", "name": "n", "fingerprint": "f", "definition": SECRET, "reviewed": True}
    with pytest.raises(DBAPIError) as error, database.connect() as connection:
        connection.execute(insert(tools).values(**row, setting="not a setting"))
    assert SECRET not in str(error.value)


@only_postgres
def test_a_chat_keeps_every_character(database: Database) -> None:
    said = "Zero: \0, quotes: '\"%s :name $1, and 日本 🎉"
    chat = Conversation(messages=[ModelRequest(parts=[UserPromptPart(said)])], conversation_id="a")

    async def save_and_load() -> object:
        store = open_store(database)
        await store.save(chat, scope=OWNER)
        loaded = await store.load("a", scope=OWNER)
        assert loaded
        [part] = loaded.messages[0].parts
        return part

    part = asyncio.run(save_and_load())
    assert isinstance(part, UserPromptPart) and part.content == said
