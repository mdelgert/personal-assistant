"""The models the owner can pick for a chat: those Ollama has here, and perhaps one in the cloud."""

from abc import ABC, abstractmethod
from typing import Any

import httpx2
from pydantic import BaseModel
from pydantic_ai.models import Model

from personal_assistant.agent import ollama_model
from personal_assistant.cloud import Cloud, cloud_model


class ModelInfo(BaseModel):
    name: str
    context: int
    """How many tokens a chat can hold before the oldest are cut off."""
    images: bool = False
    """Whether it can see pictures."""
    cloud: bool = False
    """Whether chats with it leave this computer."""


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
        """The default first, then by name. The page starts with the first, so never the cloud's."""
        return sorted(
            await self.available(), key=lambda m: (m.cloud, m.name != self.default, m.name)
        )


class OllamaModels(Models):
    def __init__(
        self, default: str, url: str, transport: Any = None, cloud: Cloud | None = None
    ) -> None:
        super().__init__(default)
        self.url = url
        self.client = httpx2.AsyncClient(
            base_url=url.removesuffix("/").removesuffix("/v1"), timeout=5, transport=transport
        )
        self.cloud = cloud
        self.cloud_client = httpx2.AsyncClient(transport=transport) if transport else None
        self.loaded: dict[str, int] = {}

    async def available(self) -> list[ModelInfo]:
        try:
            installed = (await self.client.get("/api/tags")).raise_for_status().json()["models"]
            running = (await self.client.get("/api/ps")).raise_for_status().json()["models"]
            # Ollama gives a model less context than it supports, to fit the graphics card, and
            # says how much only while the model is loaded.
            self.loaded |= {m["name"]: m["context_length"] for m in running}
            local = [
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
        if not self.cloud:
            return local
        return [*local, ModelInfo(name=self.cloud.name, context=0, images=True, cloud=True)]

    def open(self, name: str) -> Model:
        if self.cloud and name == self.cloud.name:
            return cloud_model(self.cloud, self.cloud_client)
        return ollama_model(name, self.url)
