import base64
from typing import Any

import pytest
from fastapi.testclient import TestClient
from mcp.types import (
    Annotations,
    AudioContent,
    CallToolResult,
    ContentBlock,
    ImageContent,
    ResourceLink,
    TextContent,
    ToolAnnotations,
)

from personal_assistant.notes_server import bars
from personal_assistant.settings import Settings

from .test_connectors import (
    Notes,
    app,
    ask,
    client,
    obedient_app,
    server,
    wait_for_tools,
)
from .test_replies import body, client_for, user

__all__ = ["app", "client", "server"]  # Fixtures.

PNG = base64.b64encode(bars([1, 2])).decode()
PICTURE = ImageContent(type="image", data=PNG, mime_type="image/png")


def output(sent: list[dict[str, Any]]) -> Any:
    [found] = [e["output"] for e in sent if e["type"] == "tool-output-available"]
    return found


def said(sent: list[dict[str, Any]]) -> str:
    return "".join(e.get("delta", "") for e in sent if e["type"] == "text-delta")


def test_a_picture_and_its_data_both_arrive_and_are_saved(client: TestClient) -> None:
    sent = ask(client, "draw_notes {}")
    picture, data = output(sent)
    assert picture["media_type"] == "image/png"
    assert base64.urlsafe_b64decode(picture["data"]).startswith(b"\x89PNG")
    assert data == {"shopping": 13, "garage": 28}
    # The model was given both.
    assert "BinaryImage" in said(sent)
    assert "'shopping': 13" in said(sent)
    [part] = [
        part
        for message in client.get("/api/chats/chat-1").json()["messages"]
        for part in message["parts"]
        if "output" in part
    ]
    assert part["output"] == [picture, data]


def test_a_model_that_cannot_see_images_gets_words(settings: Settings, server: Notes) -> None:
    app = obedient_app(settings, server, blind="first")
    with client_for(app) as client:
        wait_for_tools(client)
        assert output(ask(client, "draw_notes {}")) == [
            "(A picture, but this model can't see images.)",
            {"shopping": 13, "garage": 28},
        ]


def test_a_chat_with_a_tools_picture_needs_a_model_that_sees_it(
    settings: Settings, server: Notes
) -> None:
    app = obedient_app(settings, server, blind="second")
    with client_for(app) as client:
        wait_for_tools(client)
        ask(client, "draw_notes {}")
        refused = client.post("/api/chat", json=body(user("Hi", "2")) | {"model": "second"})
        assert refused.status_code == 422


def test_progress_is_sent_but_not_saved(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def at_once(_: float) -> None: ...

    monkeypatch.setattr("personal_assistant.notes_server.pause", at_once)
    sent = ask(client, "count_notes {}")
    kinds = [event["type"] for event in sent]
    steps = [event for event in sent if event["type"] == "data-progress"]
    call = next(e["toolCallId"] for e in sent if e["type"] == "tool-output-available")
    assert [step["data"] for step in steps] == [
        {"call": call, "done": 1, "total": 2, "message": "shopping"},
        {"call": call, "done": 2, "total": 2, "message": "garage"},
    ]
    assert all(step["transient"] for step in steps)
    assert kinds.index("tool-input-available") < kinds.index("data-progress")
    assert kinds.index("data-progress") < kinds.index("tool-output-available")
    assert "data-progress" not in client.get("/api/chats/chat-1").text


@pytest.mark.parametrize(
    ("content", "data", "expected"),
    [
        ([TextContent(type="text", text="words")], None, "words"),
        ([TextContent(type="text", text='{"a": 1}')], {"a": 1}, {"a": 1}),
        ([TextContent(type="text", text="3")], {"result": 3}, 3),
        ([], None, "Done."),
        (
            [ImageContent(type="image", data="bm90IGEgcGljdHVyZQ==", mime_type="image/png")],
            None,
            "(A picture that can't be shown.)",
        ),
        (
            [ImageContent(type="image", data="***", mime_type="image/png")],
            None,
            "(A picture that can't be shown.)",
        ),
        (
            [
                ResourceLink(type="resource_link", name="Guide", uri="https://a.test/guide"),
                AudioContent(type="audio", data="AAAA", mime_type="audio/wav"),
                TextContent(
                    type="text", text="for people", annotations=Annotations(audience=["user"])
                ),
            ],
            None,
            [
                "Guide: https://a.test/guide",
                "(Something other than text or a picture, which can't be shown.)",
            ],
        ),
    ],
)
def test_what_each_kind_of_answer_becomes(
    settings: Settings, server: Notes, content: list[ContentBlock], data: Any, expected: Any
) -> None:
    @server.server.tool(annotations=ToolAnnotations(read_only_hint=True))
    def custom() -> CallToolResult:  # pyright: ignore[reportUnusedFunction]
        return CallToolResult(content=content, structured_content=data)

    with client_for(obedient_app(settings, server)) as client:
        wait_for_tools(client)
        assert output(ask(client, "custom {}")) == expected


def test_a_tool_that_fails_says_why(settings: Settings, server: Notes) -> None:
    @server.server.tool(annotations=ToolAnnotations(read_only_hint=True))
    def custom() -> CallToolResult:  # pyright: ignore[reportUnusedFunction]
        words = TextContent(type="text", text="The disk is full")
        return CallToolResult(content=[words, PICTURE], is_error=True)

    with client_for(obedient_app(settings, server)) as client:
        wait_for_tools(client)
        sent = ask(client, "custom {}")
        [failed] = [e for e in sent if e["type"] == "tool-output-error"]
        assert failed["errorText"] == "The disk is full"
        assert "The disk is full" in said(sent)
