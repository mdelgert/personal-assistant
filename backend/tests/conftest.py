import os
from collections.abc import Generator
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, inspect, make_url, select, table, text

from personal_assistant import database
from personal_assistant.api import create_app
from personal_assistant.auth import hash_password
from personal_assistant.postgres import postgres_engine
from personal_assistant.settings import Settings

PASSWORD = "correct horse battery"  # noqa: S105
BASE_URL = "http://localhost:8711"


SERVER = os.environ.get("TEST_DATABASE_URL", "")
"""Set by scripts/test-postgres.sh. Without it the tests use SQLite."""
only_sqlite = pytest.mark.skipif(bool(SERVER), reason="About SQLite's files")
only_postgres = pytest.mark.skipif(not SERVER, reason="Needs make test-postgres")


@pytest.fixture
def database_url(monkeypatch: pytest.MonkeyPatch) -> Generator[str]:
    """An empty database for one test, or nothing for SQLite."""
    if not SERVER:
        yield ""
        return
    opened: list[Engine] = []

    def remembered(address: str) -> Engine:
        opened.append(postgres_engine(address))
        return opened[-1]

    monkeypatch.setattr(database, "postgres_engine", remembered)
    name = f"test_{uuid4().hex}"
    server = postgres_engine(SERVER).execution_options(isolation_level="AUTOCOMMIT")
    with server.connect() as connection:
        options = "TEMPLATE template0 LOCALE_PROVIDER builtin BUILTIN_LOCALE 'C.UTF-8'"
        connection.execute(text(f"CREATE DATABASE {name} {options}"))
        yield make_url(SERVER).set(database=name).render_as_string(hide_password=False)
        for engine in opened:
            engine.dispose()
        connection.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))
    server.dispose()


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(scope="session")
def password_hash() -> str:
    return hash_password(PASSWORD)


@pytest.fixture
def settings(tmp_path: Path, password_hash: str, database_url: str) -> Settings:
    return Settings(
        data_dir=tmp_path / "data",
        environment="test",
        password_hash=password_hash,
        database_url=database_url,
    )


def tables_with_rows(settings: Settings) -> list[str]:
    """In both SQLite files, or in the PostgreSQL database."""
    places = [database.database_for(settings)]
    if places[0].path:
        places.append(database.Database(settings.data_dir / "conversations.db"))
    found: list[str] = []
    for place in places:
        with place.connect() as connection:
            names = inspect(connection).get_table_names()
            assert names
            found += [
                n
                for n in names
                if connection.execute(select(text("1")).select_from(table(n))).first()
            ]
    return found


@pytest.fixture
def visitor(settings: Settings) -> TestClient:
    return TestClient(create_app(settings), base_url=BASE_URL)


@pytest.fixture
def owner(visitor: TestClient) -> TestClient:
    assert visitor.post("/api/sign-in", json={"password": PASSWORD}).status_code == 204
    return visitor
