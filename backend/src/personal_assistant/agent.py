"""The one agent. Chat, voice and desktop will all use it."""

from pydantic_ai import Agent
from pydantic_ai.models import Model
from pydantic_ai.models.ollama import OllamaModel
from pydantic_ai.models.openai import OpenAIChatModelSettings
from pydantic_ai.providers.ollama import OllamaProvider

INSTRUCTIONS = "You are a helpful, concise personal assistant."


def create_agent() -> Agent:
    """The model is chosen for each reply."""
    return Agent(instructions=INSTRUCTIONS)


def ollama_model(name: str, url: str) -> Model:
    # Small models think at length about simple questions, which delays every reply. The library's
    # general `thinking=False` setting has no effect on Ollama.
    return OllamaModel(
        name,
        provider=OllamaProvider(base_url=url),
        settings=OpenAIChatModelSettings(openai_reasoning_effort="none"),
    )
