"""The models the owner can pick for a chat: those Ollama has here, and those of added services."""

from abc import ABC, abstractmethod
from typing import Any

import httpx2
from pydantic import BaseModel
from pydantic_ai.models import Model
from pydantic_ai.providers.ollama import OllamaProvider

from personal_assistant.agent import ollama_model
from personal_assistant.preferences import Preferences
from personal_assistant.providers import SavedProviders, service_model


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
    def __init__(self, default: str) -> None:
        self.default = default

    @abstractmethod
    async def available(self) -> list[ModelInfo]: ...

    @abstractmethod
    def open(self, name: str) -> Model: ...


class OllamaModels(Models):
    def __init__(self, default: str, url: str, transport: Any = None) -> None:
        super().__init__(default)
        self.url = url
        self.client = httpx2.AsyncClient(
            base_url=url.removesuffix("/").removesuffix("/v1"), timeout=5, transport=transport
        )
        self.loaded: dict[str, int] = {}

    async def available(self) -> list[ModelInfo]:
        try:
            installed = (await self.client.get("/api/tags")).raise_for_status().json()["models"]
            running = (await self.client.get("/api/ps")).raise_for_status().json()["models"]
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
        return ollama_model(name, OllamaProvider(base_url=self.url))


class AllModels:
    """Those on this computer, and those the owner chose from services.

    A service's models are named after it, such as openrouter/some-model.
    """

    def __init__(
        self,
        local: Models,
        saved: SavedProviders,
        preferences: Preferences,
        transport: Any = None,
    ) -> None:
        self.local = local
        self.saved = saved
        self.preferences = preferences
        self.client = httpx2.AsyncClient(timeout=600, transport=transport)

    @property
    def default(self) -> str:
        """For new chats."""
        return self.preferences.get("model") or self.local.default

    async def available(self) -> list[ModelInfo]:
        """The default first, then those on this computer, then by name."""
        added = [
            ModelInfo(name=f"{each.name}/{model}", context=0, images=True, cloud=not each.local)
            for each in self.saved.all()
            for model in each.models
        ]
        try:
            models = [*await self.local.available(), *added]
        except ModelsUnavailable:
            if not added:
                raise
            models = added
        default = self.default
        for model in models:
            model.default = model.name == default
        return sorted(models, key=lambda m: (not m.default, m.cloud, m.name))

    def open(self, name: str) -> Model:
        # Ollama's own names can hold a slash too.
        service, _, model = name.partition("/")
        for each in self.saved.all():
            if each.name == service and model in each.models:
                return service_model(each, model, self.client)
        return self.local.open(name)


def fallback(models: list[ModelInfo], new_chat: bool) -> ModelInfo | None:
    """For a chat whose own model is gone. It never moves to the cloud without the owner."""
    return next((m for m in models if (new_chat and m.default) or not m.cloud), None)
