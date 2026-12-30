"""The real app with a fake model, for the browser tests. The question picks the answer."""

import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import FastAPI
from pydantic_ai.messages import ModelMessage, ModelRequest, ModelResponse, TextPart, UserPromptPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel

from personal_assistant.api import create_app
from personal_assistant.settings import Settings

from .fake_models import FakeModels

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

failed: set[str] = set()


async def answer(messages: list[ModelMessage], _: AgentInfo) -> AsyncIterator[str]:
    questions = [
        str(part.content)
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, UserPromptPart)
    ]
    question = questions[-1]
    if question.startswith("Fail once") and question not in failed:
        failed.add(question)
        raise RuntimeError("the model is down")
    if question == "Rich":
        for start in range(0, len(RICH), 7):
            yield RICH[start : start + 7]
    elif question == "Never finish":
        yield "The beginning"
        await asyncio.Event().wait()
    else:
        yield "You said: "
        await asyncio.sleep(0.5)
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
    return create_app(Settings.from_env(), FakeModels(models))
