"""Settings for models: the services, which of their models to show, and the default."""

from contextlib import suppress
from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StringConstraints

from personal_assistant.models import AllModels, ModelsUnavailable
from personal_assistant.providers import (
    ADDRESSES,
    Kind,
    Provider,
    ProviderProblem,
    is_address,
)

type ModelName = Annotated[str, StringConstraints(min_length=1, max_length=300)]


class NewProvider(BaseModel):
    name: Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{1,20}$")]
    kind: Kind
    url: Annotated[str, StringConstraints(max_length=2000, strip_whitespace=True)] = ""
    key: Annotated[str, StringConstraints(max_length=1000, strip_whitespace=True)] = ""


class ProviderInfo(BaseModel):
    name: str
    kind: Kind
    url: str
    has_key: bool
    models: list[str]
    enabled: bool
    """If off, its models are not offered, but it keeps its settings."""


class ChosenModels(BaseModel):
    models: list[ModelName]
    """Those to show in the menu."""


class ProviderChange(BaseModel):
    enabled: bool


class DefaultModel(BaseModel):
    model: ModelName


def info(provider: Provider) -> ProviderInfo:
    return ProviderInfo(
        name=provider.name,
        kind=provider.kind,
        url=provider.url,
        has_key=bool(provider.key),
        models=list(provider.models or ()),
        enabled=provider.enabled,
    )


def provider_routes(models: AllModels) -> APIRouter:
    router = APIRouter(prefix="/api")
    saved = models.saved

    def added(name: str) -> Provider:
        found = next((each for each in saved.all() if each.name == name), None)
        if found is None:
            raise HTTPException(404, "This service isn't in the list")
        return found

    async def ask(provider: Provider) -> list[str]:
        try:
            return await models.offered(provider)
        except ProviderProblem as problem:
            raise HTTPException(422, str(problem)) from None

    @router.get("/providers")
    async def list_providers() -> list[ProviderInfo]:  # pyright: ignore[reportUnusedFunction]
        if any(each.models is None for each in saved.all()):
            # The first time, this chooses all that Ollama has.
            with suppress(ModelsUnavailable):
                await models.available()
        return [info(each) for each in saved.all()]

    @router.post("/providers", status_code=201)
    async def add(new: NewProvider) -> ProviderInfo:  # pyright: ignore[reportUnusedFunction]
        """It is saved only if the service answers and accepts the key."""
        url = ADDRESSES.get(new.kind) or new.url.rstrip("/")
        if new.kind == "ollama":
            url = url or saved.ollama_url
            url = url if url.endswith("/v1") else f"{url}/v1"
        own = new.kind == "ollama" and url == saved.ollama_url
        if not is_address(url):
            raise HTTPException(
                422,
                "This needs a web address that starts with https:// or http://, and no password",
            )
        if new.kind in ADDRESSES and not new.key:
            raise HTTPException(422, "This service needs a key")
        if any(each.name == new.name for each in saved.all()):
            raise HTTPException(409, "There is already a service with this name")
        provider = Provider(new.name, new.kind, url, new.key, own=own)
        await ask(provider)
        saved.add(provider)
        return info(provider)

    @router.get("/providers/{name}/models")
    async def offered_models(name: str) -> list[str]:  # pyright: ignore[reportUnusedFunction]
        return await ask(added(name))

    @router.put("/providers/{name}/models")
    async def choose(  # pyright: ignore[reportUnusedFunction]
        name: str, chosen: ChosenModels
    ) -> ProviderInfo:
        added(name)
        saved.choose(name, chosen.models)
        await models.keep_default()
        return info(added(name))

    @router.patch("/providers/{name}")
    async def change(  # pyright: ignore[reportUnusedFunction]
        name: str, body: ProviderChange
    ) -> ProviderInfo:
        added(name)
        saved.switch(name, body.enabled)
        await models.keep_default()
        return info(added(name))

    @router.delete("/providers/{name}", status_code=204)
    async def remove(name: str) -> None:  # pyright: ignore[reportUnusedFunction]
        added(name)
        saved.remove(name)
        await models.keep_default()

    @router.put("/default-model", status_code=204)
    async def choose_default(  # pyright: ignore[reportUnusedFunction]
        chosen: DefaultModel,
    ) -> None:
        try:
            names = {each.name for each in await models.available()}
        except ModelsUnavailable:
            raise HTTPException(503, "Ollama isn't answering") from None
        if chosen.model not in names:
            raise HTTPException(422, "This model isn't available")
        models.preferences.set("model", chosen.model)

    return router
