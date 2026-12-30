"""Holds the one model that listens. Never two, because a graphics card has little room."""

import gc
import logging
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from personal_assistant.listeners import Choice

log = logging.getLogger("uvicorn.error")


class Listener(Protocol):
    def hear(self, sound: bytes) -> str: ...
    def close(self) -> None:
        """Gives its memory back."""
        ...


type Load = Callable[[Choice, Path], Listener]


class Ears:
    def __init__(self, load: Load) -> None:
        self.load = load
        self.model: Listener | None = None
        self.folder = Path()
        self.using: Choice | None = None
        """What is in memory now."""
        self.note = ""
        """Why that isn't what was asked for."""
        self.lock = threading.RLock()

    def use(self, choice: Choice, folder: Path) -> None:
        with self.lock:
            if self.using == choice:
                return
            self.unload()
            try:
                self.start(choice, folder)
            except Exception as problem:
                if choice.device != "gpu":
                    raise
                self.leave_gpu(choice, folder, problem)

    def start(self, choice: Choice, folder: Path) -> None:
        self.model = self.load(choice, folder)
        self.using, self.folder = choice, folder
        log.info("Listening with %s", choice)

    def leave_gpu(self, choice: Choice, folder: Path, problem: Exception) -> None:
        """faster-whisper runs the same files on the CPU, so nothing else has to be there."""
        full = "out of memory" in str(problem).lower()
        # Without the message: it could hold what was said.
        log.warning("%s failed (%s, out of memory: %s)", choice, type(problem).__name__, full)
        self.unload()
        self.start(Choice(choice.listener, "cpu"), folder)
        why = "is out of memory" if full else "didn't work"
        self.note = f"The GPU {why}, so the CPU is used."

    def hear(self, sound: bytes) -> str:
        with self.lock:
            assert self.model and self.using  # noqa: S101
            try:
                return self.model.hear(sound)
            except RuntimeError as problem:
                if self.using.device != "gpu":
                    raise
                self.leave_gpu(self.using, self.folder, problem)
            return self.model.hear(sound)

    def unload(self) -> None:
        with self.lock:
            model, self.model, self.using, self.note = self.model, None, None, ""
            if model:
                model.close()
                del model
                gc.collect()
