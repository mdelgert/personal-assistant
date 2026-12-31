"""The suggestions on an empty chat. The owner can replace them in Settings."""

from typing import Annotated

from fastapi import APIRouter
from pydantic import BaseModel, Field, StringConstraints, TypeAdapter

from personal_assistant.connectors import Connectors
from personal_assistant.preferences import Preferences

NAME = "starters"
MOST_STARTERS = 16


class Starter(BaseModel):
    label: Annotated[str, StringConstraints(min_length=1, max_length=40, strip_whitespace=True)]
    prompt: Annotated[str, StringConstraints(min_length=1, max_length=4000, strip_whitespace=True)]
    """What it sends."""


STARTERS = [
    Starter(
        label="Plan a road trip",
        prompt="Plan a four-day road trip from San Francisco to Los Angeles along the coast. "
        "Tell me where to stay each night, how long each day's drive is, and one thing "
        "worth stopping for each day.",
    ),
    Starter(
        label="Plan a dinner party",
        prompt="I'm hosting a Sunday lamb roast for six people. Plan the menu, a cooking timeline "
        "and a shopping list.",
    ),
    Starter(
        label="Explain Monty Hall",
        prompt="I don't get the Monty Hall problem. Explain why switching doors is better.",
    ),
    Starter(label="Compare in a table", prompt="Compare tea and coffee in a table."),
    Starter(
        label="Write some code",
        prompt="Write a short Python function that says if a word is a palindrome.",
    ),
]

# For the MCP demo kit. Each is there only while the servers with these names are connected. The
# prompts are also in docs/MCP_TOOL_SERVERS.md, and were tried with the default model.
DEMO_STARTERS = [
    (
        {"search"},
        Starter(
            label="Search the web",
            prompt="Search the web for the Omarchy Linux distribution and tell me what it is.",
        ),
    ),
    (
        {"files"},
        Starter(
            label="Read my trip file",
            prompt="Read the file trip.md, and tell me when we leave.",
        ),
    ),
    ({"time"}, Starter(label="Time in Tokyo", prompt="Get the current time in Tokyo.")),
    (
        {"memory"},
        Starter(label="Remember my car", prompt="Remember that my car is a blue Volvo."),
    ),
    (
        {"search", "files"},
        Starter(
            label="Search and save",
            prompt="Search the web for the Omarchy Linux distribution, and save one sentence "
            "about it in a file called omarchy.txt.",
        ),
    ),
    (
        {"shell"},
        Starter(
            label="Container's IP and ping",
            prompt="Run ip addr and ping -c 3 1.1.1.1. "
            "Then tell me this container's IP, and if any pings were lost.",
        ),
    ),
    (
        {"agents"},
        Starter(
            label="Code with OpenCode",
            prompt="Ask OpenCode to write a program that adds up the numbers from 1 to 1000, "
            "run it, and tell me the result.",
        ),
    ),
    (
        {"agents"},
        Starter(
            label="Code with Pi",
            prompt="Ask Pi to write a program that adds up the first ten prime numbers, run it, "
            "and tell me the sum.",
        ),
    ),
    (
        {"sqlite"},
        Starter(
            label="My chats and models",
            prompt="Look in the SQLite database: how many chats do I have, and which models "
            "did they use?",
        ),
    ),
    (
        {"sqlite"},
        Starter(
            label="Tools on Always allow",
            prompt="Look in the SQLite database: which tools are set to Always allow?",
        ),
    ),
    (
        {"postgres"},
        Starter(
            label="Chats in PostgreSQL",
            prompt="Look in the PostgreSQL database: how many chats do I have, and which models "
            "did they use?",
        ),
    ),
]


class Starters(BaseModel):
    starters: Annotated[list[Starter], Field(max_length=MOST_STARTERS)]


class SavedStarters(BaseModel):
    starters: list[Starter]
    default: list[Starter]
    most: int
    """How many there can be."""


def starter_routes(preferences: Preferences, connectors: Connectors) -> APIRouter:
    router = APIRouter(prefix="/api")
    several = TypeAdapter(list[Starter])

    def default() -> list[Starter]:
        ready = connectors.ready()
        return STARTERS + [starter for servers, starter in DEMO_STARTERS if servers <= ready]

    @router.get("/starters")
    def read() -> SavedStarters:  # pyright: ignore[reportUnusedFunction]
        saved = preferences.get(NAME)
        starters = several.validate_json(saved) if saved else default()
        return SavedStarters(starters=starters, default=default(), most=MOST_STARTERS)

    @router.put("/starters")
    def save(new: Starters) -> SavedStarters:  # pyright: ignore[reportUnusedFunction]
        # The default is never saved, so an owner who keeps it also gets a later one. An empty
        # list is a choice too: no starters.
        same = new.starters == default()
        preferences.set(NAME, "" if same else several.dump_json(new.starters).decode())
        return read()

    return router
