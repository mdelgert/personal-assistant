"""What the owner can change about voice. The page keeps it, and sends it along each time."""

from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field

from personal_assistant.voice_names import DEFAULT_VOICE, VOICES


def known(voice: str) -> str:
    if voice not in VOICES:
        raise ValueError("There is no such voice")
    return voice


class Tuning(BaseModel):
    """The defaults here are the ones that Restore defaults goes back to."""

    voice: Annotated[str, AfterValidator(known)] = DEFAULT_VOICE
    second: Annotated[str, AfterValidator(lambda voice: voice and known(voice))] = ""
    """A voice to mix in. Empty for none."""
    share: int = Field(default=70, ge=0, le=100)
    """How much of the mix is the first voice, in percent."""
    speed: float = Field(default=1, ge=0.5, le=2)
