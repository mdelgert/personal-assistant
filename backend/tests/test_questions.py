"""Questions from an MCP server, in both of the protocol's flows."""

import json
import threading
import time
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from fastmcp.client.transports import ClientTransport, FastMCPTransport
from mcp.server.mcpserver import Context
from mcp.types import (
    ElicitRequest,
    ElicitRequestURLParams,
    InputRequiredResult,
    ToolAnnotations,
)

from personal_assistant import connectors, questions
from personal_assistant.settings import Settings

from .test_connectors import (
    DELETE,
    Notes,
    ask,
    kinds,
    obedient_app,
    server,
    wait_for_tools,
    waiting,
)
from .test_replies import client_for
from .test_results import said

__all__ = ["server"]

PRINT = 'print_note {"name": "shopping"}'
READS = ToolAnnotations(read_only_hint=True)


class OldTransport(FastMCPTransport):
    legacy_only = True


@pytest.fixture(params=["new", "old"])
def flow(request: pytest.FixtureRequest, server: Notes, monkeypatch: pytest.MonkeyPatch) -> str:
    def connect() -> ClientTransport:
        return OldTransport(server.server)

    if request.param == "old":
        monkeypatch.setattr(server, "connect", connect)

        @server.server.tool(name="pay", annotations=READS)
        async def old(address: str, context: Context) -> str:  # pyright: ignore[reportUnusedFunction]
            answer = await context.elicit_url("Please pay", address, "1")
            return f"The answer was {answer.action}"
    else:

        @server.server.tool(name="pay", annotations=READS)
        async def new(  # pyright: ignore[reportUnusedFunction]
            address: str, context: Context
        ) -> str | InputRequiredResult:
            if context.input_responses:
                return f"The answer was {context.input_responses['pay'].action}"  # type: ignore[union-attr]
            asked = ElicitRequestURLParams(message="Please pay", url=address)
            return InputRequiredResult(input_requests={"pay": ElicitRequest(params=asked)})

    return request.param


@pytest.fixture
def client(settings: Settings, server: Notes, flow: str) -> Iterator[TestClient]:
    with client_for(obedient_app(settings, server)) as client:
        wait_for_tools(client)
        yield client


class Asking:
    """Sends a message and lets the test answer the question while the reply waits."""

    def __init__(self, client: TestClient, text: str) -> None:
        self.client = client
        self.sent: list[dict[str, Any]] = []
        self.thread = threading.Thread(target=self.run, args=(text,))
        self.thread.start()

    def run(self, text: str) -> None:
        self.sent = ask(self.client, text)

    def question(self) -> dict[str, Any]:
        for _ in range(1000):
            if found := self.client.get("/api/questions").json():
                return found[0]
            time.sleep(0.01)
        raise AssertionError("No question came")

    def answer(self, action: str, content: dict[str, Any] | None = None) -> int:
        address = f"/api/questions/{self.question()['id']}"
        return self.client.post(address, json={"action": action, "content": content}).status_code

    def end(self) -> str:
        self.thread.join(10)
        assert not self.thread.is_alive()
        return said(self.sent)


def test_the_owners_answer_reaches_the_server(client: TestClient) -> None:
    asking = Asking(client, PRINT)
    question = asking.question()
    assert (question["server"], question["message"]) == (
        "notes",
        "How should shopping be printed?",
    )
    assert set(question["form"]["properties"]) == {"copies", "paper", "both_sides"}
    # An answer that doesn't fit the form is refused, and the question stays open.
    assert asking.answer("accept", {"copies": 20, "paper": "A4"}) == 422
    assert asking.answer("accept", {"copies": 2}) == 422
    assert asking.answer("accept", {"copies": 2, "paper": "A4", "both_sides": True}) == 204
    assert asking.end() == "Printed shopping: 2 on A4, both sides."
    shown = [e["data"] for e in asking.sent if e["type"] == "data-question"]
    call = next(e["toolCallId"] for e in asking.sent if e["type"] == "tool-output-available")
    assert [(q["id"], q["call"], q["open"]) for q in shown] == [
        (question["id"], call, True),
        (question["id"], call, False),
    ]
    # The question itself isn't saved.
    assert "How should" not in client.get("/api/chats/chat-1").text


@pytest.mark.parametrize("action", ["decline", "cancel"])
def test_refusing_sends_no_content(client: TestClient, action: str) -> None:
    asking = Asking(client, PRINT)
    assert asking.answer(action, {"copies": 2, "paper": "A4"}) == 204
    assert asking.end() == f"Nothing was printed. The owner's answer was {action}."


def test_no_answer_in_time_is_a_cancel(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(questions, "ANSWER_SECONDS", 0.2)
    asking = Asking(client, PRINT)
    question = asking.question()
    assert asking.end() == "Nothing was printed. The owner's answer was cancel."
    late = client.post(f"/api/questions/{question['id']}", json={"action": "accept"})
    assert late.status_code == 409


def test_thinking_about_an_answer_does_not_use_up_the_calls_time(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(connectors, "CALL_SECONDS", 1)
    asking = Asking(client, PRINT)
    asking.question()
    time.sleep(1.5)
    assert asking.answer("accept", {"copies": 1, "paper": "Letter"}) == 204
    assert asking.end() == "Printed shopping: 1 on Letter, one side."


def test_stopping_the_reply_closes_the_question(client: TestClient) -> None:
    asking = Asking(client, PRINT)
    asking.question()
    ask(client, "Hello")  # A new message stops the reply before it.
    asking.thread.join(10)
    assert client.get("/api/questions").json() == []


def test_a_question_and_an_approval_never_stand_in_for_each_other(
    client: TestClient, server: Notes
) -> None:
    @server.server.tool(annotations=ToolAnnotations(destructive_hint=True))
    def shred(name: str) -> str:  # pyright: ignore[reportUnusedFunction]
        return f"Shredded {name}"

    # An open question allows nothing, and its answer goes only to the server that asked.
    asking = Asking(client, PRINT)
    approval = {"approved": True, "copies": 1, "paper": "A4"}
    assert asking.answer("accept", approval) == 204
    asking.end()
    assert waiting(client) == []
    sent = ask(client, DELETE)
    assert "tool-approval-request" in kinds(sent)
    assert "data-question" not in kinds(sent)
    [open_approval] = waiting(client)
    refused = client.post(
        f"/api/questions/{open_approval['call_id']}", json={"action": "accept", "content": {}}
    )
    assert refused.status_code == 409
    assert "garage" in server.names()


def test_a_blocked_tool_asks_nothing(client: TestClient, server: Notes) -> None:
    from .test_connectors import choose

    choose(client, "print_note", "blocked")
    sent = ask(client, PRINT)
    assert "data-question" not in kinds(sent)
    assert "blocked" in said(sent)


@pytest.mark.parametrize(
    ("address", "shown"),
    [
        ("https://example.com/pay?id=1", "https://example.com/pay?id=1"),
        # A Cyrillic letter that looks like a Latin one.
        ("https://ex\u0430mple.com/", "https://xn--exmple-4nf.com/"),
        ("javascript:alert(1)", None),
        ("file:///etc/passwd", None),
    ],
)
def test_a_link_is_shown_in_full_and_only_if_it_is_a_web_address(
    client: TestClient, address: str, shown: str | None
) -> None:
    asking = Asking(client, f"pay {json.dumps({'address': address})}")
    if shown:
        question = asking.question()
        assert (question["message"], question["link"]) == ("Please pay", shown)
        assert question["form"] is None
        assert asking.answer("accept") == 204
        assert asking.end() == "The answer was accept"
    else:
        assert "The answer" not in asking.end()
        assert not [e for e in asking.sent if e["type"] == "data-question"]
