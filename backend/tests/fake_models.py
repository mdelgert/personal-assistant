"""Models that answer without Ollama."""

from pydantic_ai.models import Model

from personal_assistant.models import ModelInfo, Models


class FakeModels(Models):
    """The first is the default."""

    def __init__(self, models: dict[str, Model]) -> None:
        super().__init__(next(iter(models)))
        self.models = models

    async def available(self) -> list[ModelInfo]:
        return [ModelInfo(name=name, context=1000) for name in self.models]

    def open(self, name: str) -> Model:
        return self.models[name]
