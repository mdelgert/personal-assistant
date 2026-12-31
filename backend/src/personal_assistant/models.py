"""The models the owner can pick for a chat, from every service that is on."""

import asyncio
from abc import ABC, abstractmethod
from typing import Any

import httpx2
from pydantic import BaseModel
from pydantic_ai.models import Model

from personal_assistant.preferences import Preferences
from personal_assistant.providers import Provider, SavedProviders, offered, service_model


class ModelInfo(BaseModel):
    name: str
    context: int
    """How many tokens a chat can hold before the oldest are cut off."""
    images: bool = False
    """Whether it can see pictures."""
    cloud: bool = False
    """Whether chats with it leave this computer."""
    default: bool = False
    """Whether new chats start with it."""


class ModelsUnavailable(Exception):
    """The list can't be read, so no model can be checked against it."""


class Models(ABC):
    """What one Ollama has."""

    default = ""
    """For new chats, instead of the server's setting."""

    @abstractmethod
    async def available(self) -> list[ModelInfo]: ...

    @abstractmethod
    def open(self, name: str) -> Model: ...


class OllamaModels(Models):
    def __init__(self, provider: Provider, client: httpx2.AsyncClient) -> None:
        self.provider = provider
        self.client = client
        self.loaded: dict[str, int] = {}

    async def read(self, path: str) -> list[dict[str, Any]]:
        key = self.provider.key
        answer = await self.client.get(
            self.provider.url.removesuffix("/v1") + path,
            headers={"Authorization": f"Bearer {key}"} if key else {},
            timeout=httpx2.Timeout(5, connect=2),
        )
        return answer.raise_for_status().json()["models"]

    async def available(self) -> list[ModelInfo]:
        try:
            installed = await self.read("/api/tags")
            running = await self.read("/api/ps")
            # Ollama gives a model less context than it supports, to fit the graphics card, and
            # says how much only while the model is loaded.
            self.loaded |= {m["name"]: m["context_length"] for m in running}
            return [
                ModelInfo(
                    name=m["name"],
                    context=self.loaded.get(m["name"]) or m["details"].get("context_length") or 0,
                    images="vision" in m["capabilities"],
                )
                for m in installed
                if "completion" in m.get("capabilities", [])
            ]
        except (httpx2.HTTPError, KeyError, TypeError, ValueError) as error:
            raise ModelsUnavailable from error

    def open(self, name: str) -> Model:
        return service_model(self.provider, name, self.client)


class AllModels:
    """Those the owner chose from the services that are on.

    They are named after their service, such as openrouter/some-model.
    """

    def __init__(
        self,
        saved: SavedProviders,
        preferences: Preferences,
        first: str,
        transport: Any = None,
        own: Models | None = None,
    ) -> None:
        """`first` is the default until the owner picks one. Tests pass their `own` Ollama."""
        self.saved = saved
        self.preferences = preferences
        self.first = (own and own.default) or first
        self.client = httpx2.AsyncClient(timeout=600, transport=transport)
        self.own = own
        self.ollamas: dict[tuple[str, str], Models] = {}

    def ollama(self, provider: Provider) -> Models:
        if provider.own and self.own:
            return self.own
        # Kept, because it remembers how much context each model has.
        new = OllamaModels(provider, self.client)
        return self.ollamas.setdefault((provider.url, provider.key), new)

    def renamed(self, name: str) -> str:
        """The models of the Ollama here had no service in their name before it was a service."""
        services = self.saved.all()
        if not any(name.startswith(f"{each.name}/") for each in services):
            for each in services:
                if each.own and (each.models is None or name in each.models):
                    return f"{each.name}/{name}"
        return name

    @property
    def default(self) -> str:
        """For new chats."""
        return self.renamed(self.preferences.get("model") or self.first)

    async def details(self, provider: Provider) -> dict[str, ModelInfo] | None:
        """Only Ollama tells. None if it doesn't answer."""
        if provider.kind != "ollama":
            return None
        try:
            return {each.name: each for each in await self.ollama(provider).available()}
        except ModelsUnavailable:
            return None

    async def offered(self, provider: Provider) -> list[str]:
        """What there is to choose from."""
        details = await self.details(provider)
        return await offered(provider, self.client) if details is None else sorted(details)

    async def available(self) -> list[ModelInfo]:
        """The default first, then those on this computer, then by name."""
        services = [each for each in self.saved.all() if each.enabled]
        every = await asyncio.gather(*(self.details(each) for each in services))
        models: list[ModelInfo] = []
        unknown = False
        for service, details in zip(services, every, strict=True):
            chosen = service.models
            if chosen is None:
                unknown = unknown or details is None
                chosen = tuple(details or ())
                if chosen:
                    self.saved.choose(service.name, sorted(chosen), first=True)
            for model in chosen:
                if details is None:
                    info = ModelInfo(name=model, context=0, images=True)
                elif model in details:
                    info = details[model]
                else:
                    # It was deleted from Ollama.
                    continue
                named = {"name": f"{service.name}/{model}", "cloud": not service.local}
                models.append(info.model_copy(update=named))
        if unknown and not models:
            raise ModelsUnavailable
        default = self.default
        for model in models:
            model.default = model.name == default
        return sorted(models, key=lambda m: (not m.default, m.cloud, m.name))

    async def keep_default(self) -> None:
        """If the default was removed or turned off, take another. One on this computer first."""
        service, _, model = self.default.partition("/")
        for each in self.saved.all():
            if each.name == service and each.enabled:
                if each.models is None or model in each.models:
                    return
        try:
            models = await self.available()
        except ModelsUnavailable:
            return
        if models:
            self.preferences.set("model", models[0].name)

    async def free(self) -> str | None:
        """One on this computer, which costs nothing."""
        names = [each.name for each in await self.available() if not each.cloud]
        first = self.renamed(self.first)
        return first if first in names else next(iter(names), None)

    def open(self, name: str) -> Model:
        service, _, model = name.partition("/")
        provider = next(each for each in self.saved.all() if each.name == service)
        if provider.kind == "ollama":
            return self.ollama(provider).open(model)
        return service_model(provider, model, self.client)


def fallback(models: list[ModelInfo], new_chat: bool) -> ModelInfo | None:
    """For a chat whose own model is gone. It never moves to the cloud without the owner."""
    return next((m for m in models if (new_chat and m.default) or not m.cloud), None)
