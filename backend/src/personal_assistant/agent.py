"""The one agent. Chat, voice and desktop will all use it."""

from pydantic_ai import Agent
from pydantic_ai.models import Model

INSTRUCTIONS = "You are a helpful, concise personal assistant."


def create_agent(model: Model) -> Agent:
    return Agent(model, instructions=INSTRUCTIONS)
