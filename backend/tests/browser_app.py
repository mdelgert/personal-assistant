"""The real app with a fake model, for the browser tests. The question picks the answer."""

import asyncio
import hashlib
import json
from collections.abc import AsyncIterator
from dataclasses import replace
from typing import Any, cast
from uuid import uuid4

from fastapi import FastAPI
from httpx2 import MockTransport
from pydantic_ai.messages import (
    BinaryContent,
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel

from personal_assistant import listeners
from personal_assistant.api import create_app
from personal_assistant.settings import Settings

from .fake_models import FakeModels
from .fake_service import SMALL_MODEL, Service
from .fake_speech import FakeSpeech

RICH = """**Bold** and `code`.

| Fruit | Colour |
|---|---|
| Lime | Green |

```python
print("hello")
```

<img src="x" onerror="document.title='hacked'"><script>document.title = "hacked"</script>

![A cat](https://example.com/cat.png) and [a bad link](javascript:alert(1))
"""

NUMBERS = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
COUNT = " ".join(f"This is sentence number {number}." for number in NUMBERS)

failed: set[str] = set()


def text_of(content: Any) -> str:
    items = cast(list[Any], content if isinstance(content, list) else [content])
    return " ".join(
        f"({item.media_type})" if isinstance(item, BinaryContent) else str(item) for item in items
    )


async def answer(messages: list[ModelMessage], _: AgentInfo) -> AsyncIterator[str | DeltaToolCalls]:
    questions = [
        text_of(part.content)
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, UserPromptPart)
    ]
    question = questions[-1]
    newest = messages[-1].parts
    results = [part.content for part in newest if isinstance(part, ToolReturnPart)]
    # A question sent instead of an answer comes with a note that the waiting call didn't run.
    if results and not any(isinstance(part, UserPromptPart) for part in newest):
        yield f"The tool said: {text_of(results[0])}"
        return
    if question.startswith("Use "):
        # For example: Use delete_note {"name": "garage"}, or Use web:delete_note {...}
        name, arguments = question.removeprefix("Use ").split(" ", 1)
        server, tool = name.split(":") if ":" in name else ("notes", name)
        yield {0: DeltaToolCall(f"{server}_{tool}", arguments, tool_call_id=str(uuid4()))}
        return
    if question.startswith("Fail once") and question not in failed:
        failed.add(question)
        raise RuntimeError("the model is down")
    if question == "Rich":
        for start in range(0, len(RICH), 7):
            yield RICH[start : start + 7]
    elif question.startswith("Count"):
        yield COUNT
    elif question == "Never finish":
        yield "The beginning"
        await asyncio.Event().wait()
    else:
        yield "You said: "
        # The browser tests look once a second, so this one is sure to see the first half.
        await asyncio.sleep(2 if question == "First question" else 0.5)
        yield " / ".join(questions)


def follow_ups(_: list[ModelMessage], __: AgentInfo) -> ModelResponse:
    return ModelResponse(parts=[TextPart(json.dumps({"messages": ["Tell me more", "Why?"]}))])


async def second_answer(_: list[ModelMessage], __: AgentInfo) -> AsyncIterator[str]:
    yield "The second model answered"


def app() -> FastAPI:
    models: dict[str, Model] = {
        "first-model": FunctionModel(follow_ups, stream_function=answer),
        "second-model": FunctionModel(follow_ups, stream_function=second_answer),
    }
    speech = FakeSpeech()
    # The real models are too large for a test.
    checksum = hashlib.sha256(SMALL_MODEL).hexdigest()
    for name, files in listeners.FILES.items():
        listeners.FILES[name] = replace(files, size=len(SMALL_MODEL), sums={"model": checksum})
    speech.word = "Count"
    return create_app(
        Settings.from_env(),
        FakeModels(models, blind="second-model"),
        speech=speech,
        transport=MockTransport(Service()),
    )
