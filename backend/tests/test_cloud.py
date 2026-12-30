import json
import logging
from dataclasses import replace
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient

from personal_assistant.api import create_app
from personal_assistant.cloud import Cloud
from personal_assistant.models import OllamaModels
from personal_assistant.settings import Settings

from .conftest import BASE_URL, PASSWORD

KEY = "secret-cloud-key"
ENV = {
    "PA_CLOUD_URL": "https://cloud.example/v1",
    "PA_CLOUD_MODEL": "big",
    "PA_CLOUD_KEY": KEY,
}
LOCAL = {"name": "z", "details": {"context_length": 9000}, "capabilities": ["completion"]}


def chunk(delta: dict[str, Any], finish: str | None = None) -> str:
    choice = {"index": 0, "delta": delta, "finish_reason": finish}
    data = {
        "id": "1",
        "object": "chat.completion.chunk",
        "created": 1,
        "model": "big",
        "choices": [choice],
    }
    return f"data: {json.dumps(data)}\n\n"


class Service:
    """Ollama and the cloud service, by address."""

    def __init__(self, status: int = 200) -> None:
        self.status = status
        self.asked: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        if request.url.host == "ollama":
            models = [LOCAL] if request.url.path == "/api/tags" else []
            return httpx2.Response(200, json={"models": models})
        assert str(request.url) == "https://cloud.example/v1/chat/completions"
        self.asked.append(request)
        if self.status != 200:
            return httpx2.Response(self.status, json={"error": {"message": f"Bad key {KEY}"}})
        text = chunk({"role": "assistant", "content": "From afar"}) + chunk({}, "stop")
        headers = {"content-type": "text/event-stream"}
        return httpx2.Response(200, text=text + "data: [DONE]\n\n", headers=headers)


def client_for(settings: Settings, service: Service, env: dict[str, str]) -> TestClient:
    settings = replace(settings, cloud=Settings.from_env(env).cloud)
    transport = httpx2.MockTransport(service)
    models = OllamaModels("z", "http://ollama/v1", transport, settings.cloud)
    client = TestClient(create_app(settings, models), base_url=BASE_URL)
    assert client.post("/api/sign-in", json={"password": PASSWORD}).status_code == 204
    return client


def ask(client: TestClient, model: str) -> Any:
    message = {"id": "m", "role": "user", "parts": [{"type": "text", "text": "Hello"}]}
    body = {"id": "a", "trigger": "submit-message", "messages": [message], "model": model}
    return client.post("/api/chat", json=body)


def test_it_is_off_without_settings(settings: Settings) -> None:
    service = Service()
    client = client_for(settings, service, {})
    assert [model["name"] for model in client.get("/api/models").json()] == ["z"]
    assert ask(client, "cloud/big").status_code == 422
    assert not service.asked


def test_it_is_listed_last_and_answers_when_picked(settings: Settings) -> None:
    service = Service()
    client = client_for(settings, service, ENV)
    listed = client.get("/api/models")
    assert [(model["name"], model["cloud"]) for model in listed.json()] == [
        ("z", False),
        ("cloud/big", True),
    ]
    reply = ask(client, "cloud/big")
    assert "From afar" in reply.text
    [request] = service.asked
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert json.loads(request.content)["model"] == "big"
    assert client.get("/api/chats").json()[0]["model"] == "cloud/big"
    # Suggestions come from a model on this computer.
    client.post("/api/chats/a/suggestions")
    assert len(service.asked) == 1
    assert KEY not in listed.text + reply.text


def test_a_failure_never_shows_the_key(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    reply = ask(client_for(settings, Service(401), ENV), "cloud/big")
    assert "The cloud service answered with error 401" in reply.text
    assert KEY not in reply.text + caplog.text


@pytest.mark.parametrize(
    "change",
    [{"PA_CLOUD_KEY": ""}, {"PA_CLOUD_MODEL": ""}, {"PA_CLOUD_URL": "http://cloud.example/v1"}],
)
def test_incomplete_or_unsafe_settings_stop_the_app(change: dict[str, str]) -> None:
    with pytest.raises(ValueError, match="PA_CLOUD_URL") as problem:
        Settings.from_env({**ENV, **change})
    assert KEY not in str(problem.value)


def test_the_key_is_not_printed_with_the_settings() -> None:
    cloud = Settings.from_env(ENV).cloud
    assert isinstance(cloud, Cloud)
    assert KEY not in repr(cloud)
