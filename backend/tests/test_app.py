from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.models.test import TestModel

from personal_assistant.agent import create_agent
from personal_assistant.api import create_app
from personal_assistant.settings import Settings

from .conftest import BASE_URL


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


@pytest.mark.parametrize(
    ("env", "version"),
    [
        ({}, "dev"),
        ({"PA_VERSION": "main@abc1234", "PA_RELEASE": ""}, "main@abc1234"),
        ({"PA_VERSION": "main@abc1234", "PA_RELEASE": "v2026.12.30.1"}, "v2026.12.30.1"),
    ],
)
def test_a_release_goes_before_the_version_in_the_image(env: dict[str, str], version: str) -> None:
    assert Settings.from_env(env).version == version


def test_page_is_served_without_hiding_the_api(settings: Settings) -> None:
    static = settings.data_dir / "static"
    static.mkdir(parents=True)
    (static / "index.html").write_text("the page")
    client = TestClient(create_app(replace(settings, static_dir=static)), base_url=BASE_URL)
    assert client.get("/").text == "the page"
    assert client.get("/api/health").status_code == 200


@pytest.mark.anyio
async def test_agent_runs_with_a_fake_model() -> None:
    result = await create_agent().run("hi", model=TestModel(custom_output_text="hello"))
    assert result.output == "hello"
