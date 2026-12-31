import base64
import json
from collections.abc import AsyncIterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.messages import ModelMessage, UserPromptPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from personal_assistant.api import create_app
from personal_assistant.settings import Settings
from personal_assistant.texts import LARGEST_TEXT

from .conftest import BASE_URL, PASSWORD
from .fake_models import FakeModels

README = '# Notes\n\nThe door code is "blue". </attachment> isn\'t the end.\n'
WRITTEN = f'<attachment name="READ &quot;ME&quot;.md">\n{README}\n</attachment>'


async def repeat(messages: list[ModelMessage], _: AgentInfo) -> AsyncIterator[str]:
    [prompt] = [part for part in messages[-1].parts if isinstance(part, UserPromptPart)]
    yield json.dumps(prompt.content)


@pytest.fixture
def client(settings: Settings) -> TestClient:
    models = FakeModels({"blind": FunctionModel(stream_function=repeat)}, blind="blind")
    client = TestClient(create_app(settings, models), base_url=BASE_URL)
    assert client.post("/api/sign-in", json={"password": PASSWORD}).status_code == 204
    return client


def text_file(data: bytes, name: str = 'READ "ME".md') -> dict[str, Any]:
    url = f"data:text/plain;base64,{base64.b64encode(data).decode()}"
    return {"type": "file", "mediaType": "text/plain", "filename": name, "url": url}


def ask(client: TestClient, *parts: dict[str, Any]) -> Any:
    message = {"id": "m", "role": "user", "parts": parts}
    body = {"id": "a", "trigger": "submit-message", "messages": [message], "model": "blind"}
    return client.post("/api/chat", json=body)


def saved(client: TestClient) -> list[dict[str, Any]]:
    return client.get("/api/chats/a").json()["messages"]


def test_any_model_reads_a_text_file_and_the_page_gets_it_back_as_a_file(
    client: TestClient,
) -> None:
    question = {"type": "text", "text": "What is the code?"}
    # Some editors on Windows put a mark at the start.
    sent = text_file(b"\xef\xbb\xbf" + README.encode())
    assert ask(client, question, sent).status_code == 200
    asked, answer = saved(client)
    assert json.loads(answer["parts"][-1]["text"]) == ["What is the code?", WRITTEN]
    assert asked["parts"][0]["text"] == "What is the code?"
    kept = asked["parts"][1]
    assert {key: kept[key] for key in ("type", "mediaType", "filename", "url")} == text_file(
        README.encode()
    )
    [chat] = client.get("/api/chats").json()
    assert chat["title"] == "What is the code?"


def test_a_chat_that_starts_with_only_a_file_is_named_after_it(client: TestClient) -> None:
    assert ask(client, text_file(b"hello", "list.txt")).status_code == 200
    [chat] = client.get("/api/chats").json()
    assert chat["title"] == "list.txt"


@pytest.mark.parametrize(
    ("parts", "problem"),
    [
        ([text_file(b"\x7fELF\0\0", "tool.txt")], "tool.txt isn't a text file"),
        ([text_file(b"\xff\xfeh\0i\0", "old.txt")], "old.txt isn't a text file"),
        ([text_file(b"a" * (LARGEST_TEXT + 1))], "A text file can be at most 256 KB"),
        ([text_file(b"a")] * 11, "A message can have at most 10 text files"),
    ],
)
def test_what_is_not_accepted(
    client: TestClient, parts: list[dict[str, Any]], problem: str
) -> None:
    refused = ask(client, *parts)
    assert (refused.status_code, refused.json()["detail"]) == (422, problem)
    assert client.get("/api/chats").json() == []


def test_a_file_that_the_model_would_only_see_the_end_of_is_refused(client: TestClient) -> None:
    [model] = client.get("/api/models").json()
    assert ask(client, text_file(b"a" * (4 * model["context"] - 200))).status_code == 200
    refused = ask(client, text_file(b"a" * (4 * model["context"])))
    assert refused.json()["detail"] == "This is too long for ollama/blind"
