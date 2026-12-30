"""One optional model from a service on the internet, chosen by the owner for each chat."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

import httpx2
from pydantic_ai.exceptions import ModelAPIError, ModelHTTPError
from pydantic_ai.messages import ModelMessage, ModelResponse
from pydantic_ai.models import Model, ModelRequestParameters, StreamedResponse
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.providers.openai_compatible import OpenAICompatibleProvider
from pydantic_ai.settings import ModelSettings
from pydantic_ai.tools import RunContext

PREFIX = "cloud/"
"""Sets it apart from a local model with the same name."""


@dataclass(frozen=True)
class Cloud:
    """Any service that works like OpenAI's chat completions."""

    url: str
    model: str
    key: str = field(repr=False)

    def __post_init__(self) -> None:
        if not (self.url and self.model and self.key):
            raise ValueError("A cloud model needs PA_CLOUD_URL, PA_CLOUD_MODEL and PA_CLOUD_KEY")
        address = urlsplit(self.url)
        local = address.scheme == "http" and address.hostname in {"localhost", "127.0.0.1"}
        if address.scheme != "https" and not local:
            raise ValueError("PA_CLOUD_URL must start with https://")

    @property
    def name(self) -> str:
        return PREFIX + self.model


class CloudModel(WrapperModel):
    """Hides what the service says when it fails, because it can repeat the key or the chat."""

    async def request(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
    ) -> ModelResponse:
        async with quiet():
            return await super().request(messages, model_settings, model_request_parameters)

    @asynccontextmanager
    async def request_stream(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
        run_context: RunContext[Any] | None = None,
    ) -> AsyncGenerator[StreamedResponse]:
        async with (
            quiet(),
            super().request_stream(
                messages, model_settings, model_request_parameters, run_context
            ) as response,
        ):
            yield response


@asynccontextmanager
async def quiet() -> AsyncGenerator[None]:
    try:
        yield
    except ModelHTTPError as error:
        reason = f"The cloud service answered with error {error.status_code}"
    except ModelAPIError:
        reason = "The cloud service can't be reached"
    else:
        return
    raise RuntimeError(reason)


def cloud_model(cloud: Cloud, client: httpx2.AsyncClient | None = None) -> Model:
    provider = OpenAICompatibleProvider(
        "cloud", base_url=cloud.url, api_key=cloud.key, http_client=client
    )
    return CloudModel(OpenAIChatModel(cloud.model, provider=provider))
