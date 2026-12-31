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

    noise_suppression: bool = True
    """The browser does this one and the next two, so only the page looks at them."""
    echo_cancellation: bool = True
    auto_gain: bool = True

    sensitivity: int = Field(default=40, ge=0, le=100)
    """How quiet a sound may be and still count as speech, in percent. 60 is Pipecat's default,
    which also hears people further away."""
    shortest: float = Field(default=0.3, ge=0.1, le=1)
    """Seconds. Anything shorter isn't speech, like a cough."""
    pause: float = Field(default=0.5, ge=0.2, le=2)
    """Seconds of silence that end a stretch of speech. A shorter one splits sentences, which are
    then understood less well. A longer one delays each answer."""

    @property
    def quietest(self) -> float:
        """The same as `sensitivity`, on Pipecat's scale of loudness from 0 to 1."""
        return round(0.9 - self.sensitivity / 200, 3)
