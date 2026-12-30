import base64
import sqlite3
from collections.abc import AsyncIterator
from io import BytesIO
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pydantic_ai.messages import BinaryContent, ModelMessage, ModelRequest, UserPromptPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from personal_assistant import images
from personal_assistant.api import create_app
from personal_assistant.images import BadImage, clean
from personal_assistant.settings import Settings
from personal_assistant.suggestions import excerpt

from .conftest import BASE_URL, PASSWORD
from .fake_models import FakeModels

GPS = 0x8825
ORIENTATION = 0x0112


def picture(kind: str = "PNG", size: tuple[int, int] = (40, 20), **options: Any) -> bytes:
    out = BytesIO()
    Image.effect_noise(size, 100).convert("RGB").save(out, kind, **options)
    return out.getvalue()


def opened(data: bytes) -> Image.Image:
    return Image.open(BytesIO(data))


def test_a_photo_loses_its_location_but_stays_upright() -> None:
    exif = Image.Exif()
    exif[ORIENTATION] = 6
    exif.get_ifd(GPS)[2] = (40.0, 46.0, 13.0)
    photo = picture("JPEG", exif=exif, comment=b"secret comment")
    assert opened(photo).getexif().get_ifd(GPS)
    cleaned, media_type = clean(photo)
    assert media_type == "image/jpeg"
    result = opened(cleaned)
    assert result.size == (20, 40)
    assert not result.getexif()
    assert b"secret" in photo and b"secret" not in cleaned


@pytest.mark.parametrize("kind", ["PNG", "WEBP", "GIF"])
def test_other_kinds_become_png(kind: str) -> None:
    cleaned, media_type = clean(picture(kind))
    assert media_type == "image/png"
    assert opened(cleaned).size == (40, 20)


def test_large_pictures_shrink() -> None:
    cleaned, _ = clean(picture(size=(4096, 1024)))
    assert opened(cleaned).size == (2048, 512)


def test_what_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    for data in (b"", b"<svg xmlns='http://www.w3.org/2000/svg'/>", picture()[:60], picture("BMP")):
        with pytest.raises(BadImage, match="Only PNG"):
            clean(data)
    monkeypatch.setattr(images, "MOST_PIXELS", 100)
    with pytest.raises(BadImage, match="too many pixels"):
        clean(picture())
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
    sent = file_part(picture("JPEG", comment=b"secret comment"), "image/jpeg")
    assert "I see 1" in ask(client, "a", sent).text
    [kept] = saved_files(client, "a")
    data = base64.b64decode(kept["url"].partition(",")[2])
    assert opened(data).size == (40, 20)
    assert b"secret" not in data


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
        "blind can't see images. Choose another model",
    )
    assert "I see 0" in ask(client, "b", model="blind").text
    # Later messages send the picture again.
    assert ask(client, "a", file_part(picture())).status_code == 200
    assert ask(client, "a", model="blind").status_code == 422


def test_suggestions_use_only_the_words_beside_a_picture() -> None:
    content = ["What is this?", BinaryContent(picture(), media_type="image/png")]
    assert excerpt([ModelRequest([UserPromptPart(content)])]).startswith("User: What is this?\n")
