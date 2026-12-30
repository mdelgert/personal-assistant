"""What the owner wants the assistant to know or do. What it may do is never decided here."""

from typing import Annotated

from fastapi import APIRouter
from pydantic import BaseModel, StringConstraints

from personal_assistant.preferences import Preferences

NAME = "instructions"


class Instructions(BaseModel):
    text: Annotated[str, StringConstraints(max_length=6000, strip_whitespace=True)]
    """Added to the app's own. Empty for none."""


def instruction_routes(preferences: Preferences) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/instructions")
    def read() -> Instructions:  # pyright: ignore[reportUnusedFunction]
        return Instructions(text=preferences.get(NAME))

    @router.put("/instructions", status_code=204)
    def save(new: Instructions) -> None:  # pyright: ignore[reportUnusedFunction]
        preferences.set(NAME, new.text)

    return router
