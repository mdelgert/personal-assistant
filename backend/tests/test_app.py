from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.models.test import TestModel

from personal_assistant import __version__
from personal_assistant.agent import create_agent
from personal_assistant.api import create_app
from personal_assistant.settings import Settings

from .conftest import BASE_URL


def test_health_reports_the_commit(settings: Settings) -> None:
    client = TestClient(create_app(replace(settings, commit="abc123")), base_url=BASE_URL)
    expected = {
        "status": "ok",
        "commit": "abc123",
        "version": __version__,
        "environment": "test",
        "sign_in": True,
    }
    assert client.get("/api/health").json() == expected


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
