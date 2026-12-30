"""Decides whether a tool call runs, asks or is refused. Instructions to the model never do."""

from collections.abc import Mapping
from enum import Enum
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

type Setting = Literal["always_allow", "needs_approval", "always_ask", "blocked"]
type Mode = Literal["manual", "auto"]
type Lock = Literal["ask", "block"]


class Decision(Enum):
    RUN = "run"
    ASK = "ask"
    ASK_EACH_TIME = "ask each time"
    """The prompt has no "Always allow"."""
    REFUSE = "refuse"


def decide(
    setting: Setting, *, reviewed: bool, mode: Mode, lock: Lock | None, safe: bool = False
) -> Decision:
    """The strictest layer wins. `safe` is Auto's risk check, and false if it is unsure or fails."""
    if setting == "blocked" or lock == "block":
        return Decision.REFUSE
    if lock == "ask" or setting == "always_ask" or not reviewed:
        return Decision.ASK_EACH_TIME
    if setting == "always_allow" or (mode == "auto" and safe):
        return Decision.RUN
    return Decision.ASK


class Locks(BaseModel):
    """`{"tools": {"notes/delete_note": "block", "notes/*": "ask", "*": "ask"}}`"""

    model_config = ConfigDict(extra="forbid", strict=True)
    tools: Mapping[str, Lock]


class LockFile:
    """Rules the app can only read. Whoever runs the server edits them there."""

    def __init__(self, path: Path | None) -> None:
        self.path = path

    def read(self) -> Locks | None:
        """Read again for each decision, so an edit counts at once. None if it can't be used."""
        if self.path is None:
            return Locks(tools={})
        try:
            return Locks.model_validate_json(self.path.read_bytes())
        except OSError, ValidationError:
            return None

    def lock(self, server: str, tool: str) -> Lock | None:
        locks = self.read()
        if locks is None:
            return "block"
        found = {locks.tools.get(name) for name in (f"{server}/{tool}", f"{server}/*", "*")}
        return "block" if "block" in found else "ask" if "ask" in found else None
