from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.models.test import TestModel

from personal_assistant.agent import create_agent
from personal_assistant.api import create_app
from personal_assistant.settings import Settings

from .conftest import BASE_URL, PASSWORD

BUILD = "v2026.12.30.1 + 2 commits (abc1234)"


def test_health_reports_the_version_and_commit(settings: Settings) -> None:
    running = replace(settings, commit="abc123", version="v2026.12.30.1")
    client = TestClient(create_app(running), base_url=BASE_URL)
    expected = {
        "status": "ok",
        "commit": "abc123",
        "version": "v2026.12.30.1",
        "environment": "test",
        "sign_in": True,
    }
    assert client.get("/api/health").json() == expected
    assert create_app(running).openapi()["info"]["version"] == "v2026.12.30.1"


@pytest.mark.parametrize(
    ("env", "version"),
    [
        ({}, "dev"),
        ({"PA_VERSION": BUILD, "PA_RELEASE": ""}, BUILD),
        ({"PA_VERSION": BUILD, "PA_RELEASE": "v2026.12.30.2"}, "v2026.12.30.2"),
    ],
)
def test_a_release_goes_before_the_version_in_the_image(env: dict[str, str], version: str) -> None:
    assert Settings.from_env(env).version == version


def test_only_the_owner_reads_which_database_is_used(settings: Settings) -> None:
    client = TestClient(create_app(settings), base_url=BASE_URL)
    assert client.get("/api/storage").status_code == 401
    client.post("/api/sign-in", json={"password": PASSWORD})
    expected = "PostgreSQL" if settings.database_url else "SQLite"
    assert client.get("/api/storage").json() == {"database": expected}


def test_page_is_served_without_hiding_the_api(settings: Settings) -> None:
    static = settings.data_dir / "static"
    static.mkdir(parents=True)
    (static / "index.html").write_text("the page")
    client = TestClient(create_app(replace(settings, static_dir=static)), base_url=BASE_URL)
    page = client.get("/")
    assert page.text == "the page"
    # After an update the browser must not show its old copy.
    assert page.headers["cache-control"] == "no-cache"
    unchanged = client.get("/", headers={"if-none-match": page.headers["etag"]})
    assert unchanged.status_code == 304
    assert client.get("/api/health").status_code == 200


@pytest.mark.anyio
async def test_agent_runs_with_a_fake_model() -> None:
    result = await create_agent().run("hi", model=TestModel(custom_output_text="hello"))
    assert result.output == "hello"
