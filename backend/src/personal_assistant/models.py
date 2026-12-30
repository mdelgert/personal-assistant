"""The models Ollama has on this machine. The owner picks one of them for each chat."""

from abc import ABC, abstractmethod
from typing import Any

import httpx2
from pydantic import BaseModel
from pydantic_ai.models import Model

from personal_assistant.agent import ollama_model


class ModelInfo(BaseModel):
    name: str
    context: int
    """How many tokens a chat can hold before the oldest are cut off."""
    images: bool = False
    """Whether it can see pictures."""


class ModelsUnavailable(Exception):
    """The list can't be read, so no model can be checked against it."""


class Models(ABC):
    def __init__(self, default: str) -> None:
        self.default = default

    @abstractmethod
    async def available(self) -> list[ModelInfo]: ...

    @abstractmethod
    def open(self, name: str) -> Model: ...

    async def listed(self) -> list[ModelInfo]:
        """The default first, then by name."""
        return sorted(await self.available(), key=lambda m: (m.name != self.default, m.name))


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
        return ollama_model(name, self.url)
