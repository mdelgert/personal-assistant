"""What the assistant is told in every chat. What it may do is never decided here."""

from typing import Annotated

from fastapi import APIRouter
from pydantic import BaseModel, StringConstraints

from personal_assistant.agent import INSTRUCTIONS
from personal_assistant.preferences import Preferences

NAME = "instructions"


class Instructions(BaseModel):
    text: Annotated[str, StringConstraints(max_length=6000, strip_whitespace=True)]
    """All the assistant is told. Empty for the default."""


class SavedInstructions(BaseModel):
    text: str
    default: str


def instructions(preferences: Preferences) -> str:
    return preferences.get(NAME) or INSTRUCTIONS


def instruction_routes(preferences: Preferences) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/instructions")
    def read() -> SavedInstructions:  # pyright: ignore[reportUnusedFunction]
        return SavedInstructions(text=instructions(preferences), default=INSTRUCTIONS)

    @router.put("/instructions")
    def save(new: Instructions) -> SavedInstructions:  # pyright: ignore[reportUnusedFunction]
        # The default is never saved, so an owner who keeps it also gets a later, better one.
        preferences.set(NAME, "" if new.text == INSTRUCTIONS else new.text)
        return read()

    return router
