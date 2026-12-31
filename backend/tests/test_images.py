import base64
import random
import sqlite3
import struct
import zlib
from collections.abc import AsyncIterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.messages import BinaryContent, ModelMessage, ModelRequest, UserPromptPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from personal_assistant import images
from personal_assistant.api import create_app
from personal_assistant.images import PNG_START, BadImage, clean
from personal_assistant.settings import Settings
from personal_assistant.suggestions import excerpt

from .conftest import BASE_URL, PASSWORD
from .fake_models import FakeModels

# 24 by 16 pixels, in several scans.
JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAA0JCgsKCA0LCgsODg0PEyAVExISEyccHhcgLikxMC4pLSwzOko+MzZG"
    "NywtQFdBRkxOUlNSMj5aYVpQYEpRUk//2wBDAQ4ODhMREyYVFSZPNS01T09PT09PT09PT09PT09PT09PT09PT09P"
    "T09PT09PT09PT09PT09PT09PT09PT09PT0//wgARCAAQABgDASIAAhEBAxEB/8QAFgABAQEAAAAAAAAAAAAAAAAA"
    "AAMF/8QAFQEBAQAAAAAAAAAAAAAAAAAAAAT/2gAMAwEAAhADEAAAActBZfdAf//EABUQAQEAAAAAAAAAAAAAAAAA"
    "AAAR/9oACAEBAAEFAqqqqv/EABURAQEAAAAAAAAAAAAAAAAAAAAU/9oACAEDAQE/AbVr/8QAFREBAQAAAAAAAAAA"
    "AAAAAAAAABT/2gAIAQIBAT8BgQP/xAAUEAEAAAAAAAAAAAAAAAAAAAAg/9oACAEBAAY/Al//xAAUEAEAAAAAAAAA"
    "AAAAAAAAAAAg/9oACAEBAAE/IV//AP/aAAwDAQACAAMAAAAQxx//xAAVEQEBAAAAAAAAAAAAAAAAAAAAcf/aAAgB"
    "AwEBPxClP//EABURAQEAAAAAAAAAAAAAAAAAAABx/9oACAECAQE/EIQ//8QAFhABAQEAAAAAAAAAAAAAAAAAcQAg"
    "/9oACAEBAAE/EFKWB//Z"
)
SECRET = b"secret place"


def chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def picture(size: tuple[int, int] = (40, 20), extra: bytes = b"") -> bytes:
    """A PNG of noise, which doesn't compress."""
    width, height = size
    rows = b"".join(b"\0" + random.randbytes(width * 3) for _ in range(height))  # noqa: S311
    header = chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    return PNG_START + header + extra + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def segment(marker: int, body: bytes) -> bytes:
    return struct.pack(">BBH", 0xFF, marker, len(body) + 2) + body


def photo(extra: bytes = b"") -> bytes:
    return JPEG[:2] + extra + JPEG[2:]


def test_a_png_keeps_only_the_picture() -> None:
    random.seed(1)
    plain = picture()
    random.seed(1)
    marked = picture(extra=chunk(b"tEXt", SECRET) + chunk(b"eXIf", SECRET))
    assert SECRET in marked
    assert clean(marked + SECRET) == (plain, "image/png")


def test_a_photo_keeps_only_the_picture() -> None:
    plain, media_type = clean(photo())
    assert media_type == "image/jpeg"
    assert JPEG.count(b"\xff\xda") == plain.count(b"\xff\xda") > 1
    marks = [segment(marker, SECRET) for marker in (0xE0, 0xE1, 0xED, 0xFE)]
    marked = photo(b"".join(marks) + b"\xff")
    assert SECRET in marked
    assert clean(marked + SECRET) == (plain, "image/jpeg")
    # A second pass changes nothing.
    assert clean(plain)[0] == plain


@pytest.mark.parametrize("whole", [picture(), JPEG], ids=["png", "jpeg"])
def test_a_file_cut_short_anywhere_is_refused(whole: bytes) -> None:
    for length in range(8, len(whole), 7):
        with pytest.raises(BadImage, match="damaged"):
            clean(whole[:length])


def test_what_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    for data in (b"", b"<svg xmlns='http://www.w3.org/2000/svg'/>", b"GIF89a", b"BM"):
        with pytest.raises(BadImage, match="Only PNG"):
            clean(data)
    for data in (
        PNG_START + chunk(b"IEND", b""),
        picture().replace(b"IDAT", b"IDAX"),
        JPEG[:2] + b"\xff\xd9",
        JPEG[:2] + b"no segment",
    ):
        with pytest.raises(BadImage, match="damaged"):
            clean(data)
    huge = PNG_START + chunk(b"IHDR", struct.pack(">IIBBBBB", 60_000, 60_000, 8, 2, 0, 0, 0))
    with pytest.raises(BadImage, match="too many pixels"):
        clean(huge)
    monkeypatch.setattr(images, "MOST_PIXELS", 100)
    with pytest.raises(BadImage, match="too many pixels"):
        clean(JPEG)
    monkeypatch.setattr(images, "LARGEST_FILE", 10)
    with pytest.raises(BadImage, match="at most"):
        clean(picture())


async def describe(messages: list[ModelMessage], _: AgentInfo) -> AsyncIterator[str]:
    found = [
        item
        for message in messages
        for part in message.parts
        if isinstance(part, UserPromptPart) and not isinstance(part.content, str)
        for item in part.content
        if isinstance(item, BinaryContent)
    ]
    yield f"I see {len(found)}"


@pytest.fixture
def client(settings: Settings) -> TestClient:
    model = FunctionModel(stream_function=describe)
    models = FakeModels({"sees": model, "blind": model}, blind="blind")
    client = TestClient(create_app(settings, models), base_url=BASE_URL)
    assert client.post("/api/sign-in", json={"password": PASSWORD}).status_code == 204
    return client


def file_part(data: bytes, media_type: str = "image/png") -> dict[str, Any]:
    url = f"data:{media_type};base64,{base64.b64encode(data).decode()}"
    return {"type": "file", "mediaType": media_type, "url": url}


def ask(client: TestClient, chat: str, *parts: dict[str, Any], model: str = "sees") -> Any:
    text = {"type": "text", "text": "What is this?"}
    message = {"id": f"m-{chat}-{len(parts)}", "role": "user", "parts": [text, *parts]}
    body = {"id": chat, "trigger": "submit-message", "messages": [message], "model": model}
    return client.post("/api/chat", json=body)


def saved_files(client: TestClient, chat: str) -> list[dict[str, Any]]:
    messages = client.get(f"/api/chats/{chat}").json()["messages"]
    return [part for message in messages for part in message["parts"] if part["type"] == "file"]


def test_the_model_sees_a_clean_picture_and_it_is_saved(client: TestClient) -> None:
    sent = file_part(photo(segment(0xE1, SECRET)), "image/jpeg")
    assert "I see 1" in ask(client, "a", sent).text
    [kept] = saved_files(client, "a")
    assert base64.b64decode(kept["url"].partition(",")[2]) == clean(JPEG)[0]


def test_deleting_a_chat_deletes_its_pictures(client: TestClient, settings: Settings) -> None:
    # Noise doesn't compress, so this is far above the size the library would keep apart.
    large = file_part(picture(size=(600, 600)))
    for chat in ("a", "b"):
        assert ask(client, chat, large).status_code == 200
    assert client.delete("/api/chats/a").status_code == 204
    assert len(saved_files(client, "b")) == 1
    assert client.delete("/api/chats/b").status_code == 204
    with sqlite3.connect(settings.data_dir / "conversations.db") as database:
        tables = [
            name
            for (name,) in database.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        ]
        left = [n for n in tables if database.execute(f'SELECT 1 FROM "{n}" LIMIT 1').fetchone()]  # noqa: S608
    database.close()
    assert not [name for name in left if "message" in name or "media" in name]


@pytest.mark.parametrize(
    ("part", "problem"),
    [
        ({"type": "file", "mediaType": "image/png", "url": "http://10.0.0.1/a.png"}, "not a link"),
        ({"type": "file", "mediaType": "image/png", "url": "data:image/png;base64,@@"}, "damaged"),
        (file_part(b"%PDF-1.7", "application/pdf"), "Only PNG"),
    ],
)
def test_other_files_are_refused(client: TestClient, part: dict[str, Any], problem: str) -> None:
    refused = ask(client, "a", part)
    assert refused.status_code == 422
    assert problem in refused.json()["detail"]
    assert client.get("/api/chats").json() == []


def test_limits_on_a_message(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    refused = ask(client, "a", *[file_part(picture())] * 6)
    assert (refused.status_code, refused.json()["detail"]) == (
        422,
        "A message can have at most 5 images",
    )
    monkeypatch.setattr("personal_assistant.replies.LARGEST_BODY", 100)
    assert ask(client, "a", file_part(picture())).status_code == 413


def test_a_model_that_cant_see_is_refused(client: TestClient) -> None:
    refused = ask(client, "a", file_part(picture()), model="blind")
    assert (refused.status_code, refused.json()["detail"]) == (
        422,
        "ollama/blind can't see images. Choose another model",
    )
    assert "I see 0" in ask(client, "b", model="blind").text
    # Later messages send the picture again.
    assert ask(client, "a", file_part(picture())).status_code == 200
    assert ask(client, "a", model="blind").status_code == 422


def test_suggestions_use_only_the_words_beside_a_picture() -> None:
    content = ["What is this?", BinaryContent(picture(), media_type="image/png")]
    assert excerpt([ModelRequest([UserPromptPart(content)])]).startswith("User: What is this?\n")
