from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from personal_assistant.api import create_app
from personal_assistant.auth import hash_password
from personal_assistant.settings import Settings

PASSWORD = "correct horse battery"  # noqa: S105
BASE_URL = "http://localhost:8711"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(scope="session")
def password_hash() -> str:
    return hash_password(PASSWORD)


@pytest.fixture
def settings(tmp_path: Path, password_hash: str) -> Settings:
    return Settings(data_dir=tmp_path / "data", environment="test", password_hash=password_hash)


@pytest.fixture
def visitor(settings: Settings) -> TestClient:
    return TestClient(create_app(settings), base_url=BASE_URL)


@pytest.fixture
def owner(visitor: TestClient) -> TestClient:
    assert visitor.post("/api/sign-in", json={"password": PASSWORD}).status_code == 204
    return visitor
