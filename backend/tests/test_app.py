from pathlib import Path

from fastapi.testclient import TestClient
from pydantic_ai.models.test import TestModel

from personal_assistant import __version__
from personal_assistant.agent import create_agent
from personal_assistant.api import create_app


def test_health_reports_the_commit() -> None:
    response = TestClient(create_app(commit="abc123")).get("/api/health")
    assert response.json() == {"status": "ok", "commit": "abc123", "version": __version__}


def test_page_is_served_without_hiding_the_api(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("the page")
    client = TestClient(create_app(static_dir=str(tmp_path)))
    assert client.get("/").text == "the page"
    assert client.get("/api/health").status_code == 200


def test_agent_runs_with_a_fake_model() -> None:
    result = create_agent(TestModel(custom_output_text="hello")).run_sync("hi")
    assert result.output == "hello"
