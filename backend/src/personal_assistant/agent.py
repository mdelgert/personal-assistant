"""The one agent. Chat, voice and desktop will all use it."""

from pydantic_ai import Agent, DeferredToolRequests
from pydantic_ai.models import Model
from pydantic_ai.models.ollama import OllamaModel
from pydantic_ai.models.openai import OpenAIChatModelSettings
from pydantic_ai.providers.ollama import OllamaProvider

INSTRUCTIONS = "You are a helpful, concise personal assistant."


type Output = str | DeferredToolRequests
"""A reply ends with text, or with tool calls that wait for the owner."""


def create_agent() -> Agent[None, Output]:
    """The model and the tools are chosen for each reply."""
    return Agent(instructions=INSTRUCTIONS, output_type=[str, DeferredToolRequests])


def ollama_model(name: str, url: str) -> Model:
    # Small models think at length about simple questions, which delays every reply. The library's
    # general `thinking=False` setting has no effect on Ollama.
    return OllamaModel(
        name,
        provider=OllamaProvider(base_url=url),
        settings=OpenAIChatModelSettings(openai_reasoning_effort="none"),
    )
