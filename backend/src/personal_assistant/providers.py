"""Model services: the Ollama on this computer, and those the owner added in Settings."""

import json
from collections.abc import AsyncGenerator, Iterable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, Literal
from urllib.parse import urlsplit

import httpx2
from pydantic_ai.exceptions import ModelAPIError, ModelHTTPError
from pydantic_ai.messages import ModelMessage, ModelResponse
from pydantic_ai.models import Model, ModelRequestParameters, StreamedResponse
from pydantic_ai.models.anthropic import AnthropicModel, AnthropicModelSettings
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.models.openrouter import OpenRouterModel
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.providers.anthropic import AnthropicProvider
from pydantic_ai.providers.ollama import OllamaProvider
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.providers.openai_compatible import OpenAICompatibleProvider
from pydantic_ai.providers.openrouter import OpenRouterProvider
from pydantic_ai.settings import ModelSettings
from pydantic_ai.tools import RunContext
from sqlalchemy import Delete, delete, insert, select, update

from personal_assistant.agent import ollama_model
from personal_assistant.database import Database, put
from personal_assistant.secret_box import SecretBox
from personal_assistant.tables import provider_notes, providers

type Kind = Literal["openai", "anthropic", "openrouter", "ollama", "compatible"]

ADDRESSES: dict[Kind, str] = {
    "openai": "https://api.openai.com/v1",
    "anthropic": "https://api.anthropic.com",
    "openrouter": "https://openrouter.ai/api/v1",
}
"""The others need an address from the owner."""

LONGEST_REPLY = 8192
"""Anthropic wants a limit with every request, in tokens."""


class ProviderProblem(Exception):
    """Its message is for the owner, so it never holds what the service said."""


@dataclass(frozen=True)
class Provider:
    name: str
    kind: Kind
    url: str
    key: str = field(default="", repr=False)
    models: tuple[str, ...] | None = ()
    """Those the owner wants in the menu. None until Ollama first says what it has."""
    enabled: bool = True
    own: bool = False
    """Whether it is the Ollama that the server was set up with."""

    @property
    def local(self) -> bool:
        return self.own or urlsplit(self.url).hostname in {"localhost", "127.0.0.1", "::1"}


def is_address(url: str) -> bool:
    """A web address with nothing secret in it. It may be plain http, which the page warns about."""
    try:
        parts = urlsplit(url)
        named = bool(parts.hostname) and parts.port != 0
    except ValueError:
        return False
    bare = parts.username is None and parts.password is None and not (parts.query or parts.fragment)
    return named and bare and parts.scheme in {"http", "https"}


def is_safe(url: str) -> bool:
    """What is sent there is encrypted, or stays on this computer."""
    if not is_address(url):
        return False
    parts = urlsplit(url)
    return parts.scheme == "https" or parts.hostname in {"localhost", "127.0.0.1", "::1"}


def notes_of(name: str, note: str | None = None) -> Delete:
    """Removes all notes about a service, or one."""
    notes = delete(provider_notes).where(provider_notes.c.name == name)
    return notes.where(provider_notes.c.note == note) if note else notes


class SavedProviders:
    def __init__(self, database: Database, box: SecretBox, ollama_url: str) -> None:
        self.database = database
        self.box = box
        self.ollama_url = ollama_url.rstrip("/")
        """Of the Ollama here. Not from the database, so a change of the setting counts."""

    def all(self) -> list[Provider]:
        with self.database.connect() as connection:
<<<<<<< HEAD
            columns = providers.c.name, providers.c.kind, providers.c.url
            query = select(*columns, providers.c.key, providers.c.models)
            rows = connection.execute(query.order_by(providers.c.name)).all()
            query = select(provider_notes.c.name, provider_notes.c.note)
            notes = {(name, note) for name, note in connection.execute(query)}
=======
            rows = connection.execute(
                "SELECT name, kind, url, key, models FROM providers ORDER BY name"
            ).fetchall()
            notes = set(connection.execute("SELECT name, note FROM provider_notes").fetchall())
>>>>>>> origin/main
        return [
            Provider(
                name,
                kind,
                self.ollama_url if (name, "own") in notes else url,
                self.box.open(key),
                None if (name, "new") in notes else tuple(json.loads(models)),
                enabled=(name, "off") not in notes,
                own=(name, "own") in notes,
            )
            for name, kind, url, key, models in rows
        ]

    def add(self, provider: Provider) -> None:
<<<<<<< HEAD
        with self.database.connect() as connection:
            connection.execute(notes_of(provider.name))
            connection.execute(
                insert(providers).values(
                    name=provider.name,
                    kind=provider.kind,
                    url=provider.url,
                    key=self.box.close(provider.key),
                    models=json.dumps(provider.models),
                )
            )
            if provider.own:
                put(connection, provider_notes, name=provider.name, note="own")

    def choose(self, name: str, models: Iterable[str], first: bool = False) -> None:
        """`first` is what the app chose itself. It never replaces the owner's choice."""
        with self.database.connect() as connection:
            was_new = connection.execute(notes_of(name, "new")).rowcount
            if was_new or not first:
                connection.execute(
                    update(providers)
                    .where(providers.c.name == name)
                    .values(models=json.dumps(list(models)))
                )

    def switch(self, name: str, on: bool) -> None:
        with self.database.connect() as connection:
            if on:
                connection.execute(notes_of(name, "off"))
            else:
                put(connection, provider_notes, name=name, note="off")

    def remove(self, name: str) -> None:
        with self.database.connect() as connection:
            connection.execute(delete(providers).where(providers.c.name == name))
            connection.execute(notes_of(name))
=======
        key = self.box.close(provider.key)
        row = (provider.name, provider.kind, provider.url, key, json.dumps(provider.models))
        with self.database.connect() as connection:
            connection.execute("DELETE FROM provider_notes WHERE name = ?", (provider.name,))
            connection.execute("INSERT INTO providers VALUES (?, ?, ?, ?, ?)", row)
            if provider.own:
                connection.execute("INSERT INTO provider_notes VALUES (?, 'own')", (provider.name,))

    def choose(self, name: str, models: Iterable[str], first: bool = False) -> None:
        """`first` is what the app chose itself. It never replaces the owner's choice."""
        with self.database.connect() as connection:
            query = "DELETE FROM provider_notes WHERE name = ? AND note = 'new'"
            was_new = connection.execute(query, (name,)).rowcount
            if was_new or not first:
                connection.execute(
                    "UPDATE providers SET models = ? WHERE name = ?",
                    (json.dumps(list(models)), name),
                )

    def switch(self, name: str, on: bool) -> None:
        change = (
            "DELETE FROM provider_notes WHERE name = ? AND note = 'off'"
            if on
            else "INSERT OR IGNORE INTO provider_notes VALUES (?, 'off')"
        )
        with self.database.connect() as connection:
            connection.execute(change, (name,))

    def remove(self, name: str) -> None:
        with self.database.connect() as connection:
            connection.execute("DELETE FROM providers WHERE name = ?", (name,))
            connection.execute("DELETE FROM provider_notes WHERE name = ?", (name,))
>>>>>>> origin/main


async def offered(provider: Provider, client: httpx2.AsyncClient) -> list[str]:
    """The models the service has. This also shows whether it accepts the key."""
    headers = {"Authorization": f"Bearer {provider.key}"} if provider.key else {}
    address = provider.url.rstrip("/") + "/models"
    if provider.kind == "anthropic":
        headers = {"x-api-key": provider.key, "anthropic-version": "2023-06-01"}
        address = provider.url.rstrip("/") + "/v1/models?limit=1000"
    try:
        if provider.kind == "openrouter":
            # It lists its models to anyone, so ask about the key first.
            await ask(client, provider.url.rstrip("/") + "/key", headers)
        listed = await ask(client, address, headers)
        return sorted(str(model["id"]) for model in listed["data"])
    except httpx2.HTTPError:
        raise ProviderProblem("The service can't be reached") from None
    except KeyError, TypeError, ValueError:
        raise ProviderProblem("The service didn't answer with a list of models") from None


async def ask(client: httpx2.AsyncClient, url: str, headers: dict[str, str]) -> Any:
    answer = await client.get(url, headers=headers, timeout=15)
    if answer.status_code in {401, 403}:
        raise ProviderProblem("The service didn't accept the key")
    if answer.status_code != 200:
        raise ProviderProblem(f"The service answered with error {answer.status_code}")
    return answer.json()


class ServiceModel(WrapperModel):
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
        reason = f"The model service answered with error {error.status_code}"
    except ModelAPIError:
        reason = "The model service can't be reached"
    else:
        return
    raise RuntimeError(reason)


def service_model(
    provider: Provider, model: str, client: httpx2.AsyncClient | None = None
) -> Model:
    # Without a key the libraries would look for one in the environment.
    url, key = provider.url, provider.key or "none"
    match provider.kind:
        case "openai":
            service = OpenAIProvider(base_url=url, api_key=key, http_client=client)
            return ServiceModel(OpenAIChatModel(model, provider=service))
        case "anthropic":
            service = AnthropicProvider(base_url=url, api_key=key, http_client=client)
            limit = AnthropicModelSettings(max_tokens=LONGEST_REPLY)
            return ServiceModel(AnthropicModel(model, provider=service, settings=limit))
        case "openrouter":
            service = OpenRouterProvider(base_url=url, api_key=key, http_client=client)
            return ServiceModel(OpenRouterModel(model, provider=service))
        case "ollama":
            service = OllamaProvider(base_url=url, api_key=key, http_client=client)
            return ServiceModel(ollama_model(model, service))
        case "compatible":
            service = OpenAICompatibleProvider(
                provider.name, base_url=url, api_key=key, http_client=client
            )
            return ServiceModel(OpenAIChatModel(model, provider=service))
