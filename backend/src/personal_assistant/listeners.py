"""The models that can listen, and their files. Those that are missing are downloaded when chosen.

scripts/get-speech-models.sh has the same list, and a test compares them.
"""

import hashlib
import json
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import httpx2

type Device = Literal["cpu", "gpu"]

NAMES = {
    "parakeet": "Parakeet",
    "whisper-base": "Whisper base",
    "whisper-small": "Whisper small",
    "whisper-large-v3-turbo": "Whisper large-v3-turbo",
}


@dataclass(frozen=True)
class Choice:
    listener: str
    device: Device

    @property
    def folder(self) -> str:
        """The GPU needs the same Whisper models in another format, for faster-whisper."""
        return f"faster-{self.listener}" if self.device == "gpu" else self.listener

    def __str__(self) -> str:
        return f"{NAMES[self.listener]} on the {self.device.upper()}"


@dataclass(frozen=True)
class Files:
    source: str
    size: int
    sums: dict[str, str]


HUGGING_FACE = "https://huggingface.co/"


def read_table() -> dict[str, Files]:
    """Which files each model has, with their checksums written like sha256sum does."""
    table = json.loads(Path(__file__).with_suffix(".json").read_text())
    return {
        name: Files(
            source=files["source"],
            size=files["size"],
            sums={path: checksum for checksum, path in map(str.split, files["sums"])},
        )
        for name, files in table.items()
    }


FILES = read_table()


def runs_on_gpu(listener: str) -> bool:
    return Choice(listener, "gpu").folder in FILES


@dataclass
class Download:
    choice: Choice
    size: int
    done: int = 0
    problem: str = ""
    """Why it failed, for the owner."""
    stopped: threading.Event = field(default_factory=threading.Event)


class Library:
    def __init__(self, shared: Path | None, own: Path, transport: Any = None) -> None:
        """`shared` is only read. Downloads go to `own`."""
        self.folders = [folder for folder in (shared, own) if folder]
        self.own = own
        self.transport = transport
        self.download: Download | None = None
        """The one that is running, or that failed."""

    def find(self, choice: Choice) -> Path | None:
        for folder in self.folders:
            place = folder / choice.folder
            if all((place / name).is_file() for name in FILES[choice.folder].sums):
                return place
        return None

    def get(self, choice: Choice, then: Callable[[], None]) -> None:
        """Downloads it in the background. A new choice ends the download from before."""
        if self.download:
            if self.download.choice == choice and not self.download.problem:
                return
            self.download.stopped.set()
        self.download = download = Download(choice, FILES[choice.folder].size)
        # A daemon, so that a slow download doesn't keep the app from stopping.
        threading.Thread(target=self.fetch, args=(download, then), daemon=True).start()

    def cancel(self) -> None:
        if self.download:
            self.download.stopped.set()
        self.download = None

    def fetch(self, download: Download, then: Callable[[], None]) -> None:
        try:
            with httpx2.Client(
                transport=self.transport, follow_redirects=True, timeout=30
            ) as client:
                for name, checksum in FILES[download.choice.folder].sums.items():
                    self.fetch_file(client, download, name, checksum)
        except httpx2.HTTPError:
            download.problem = "The download failed. Is this computer online?"
        except ValueError:
            download.problem = "The download isn't what was expected, so it isn't used."
        except OSError:
            download.problem = "The download can't be saved. Is the disk full?"
        if download.problem or download.stopped.is_set():
            return
        self.download = None
        then()

    def fetch_file(
        self, client: httpx2.Client, download: Download, name: str, checksum: str
    ) -> None:
        target = self.own / download.choice.folder / name
        if download.stopped.is_set():
            return
        if target.is_file():
            download.done += target.stat().st_size
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        # Its own name for each try, because one that was stopped may still be writing.
        part = target.with_name(f"{target.name}.{id(download)}.part")
        address = f"{HUGGING_FACE}{FILES[download.choice.folder].source}/{name}"
        found = hashlib.sha256()
        try:
            with client.stream("GET", address) as response, part.open("wb") as file:
                response.raise_for_status()
                for piece in response.iter_bytes(1 << 20):
                    if download.stopped.is_set():
                        return
                    file.write(piece)
                    found.update(piece)
                    download.done += len(piece)
            if found.hexdigest() != checksum:
                raise ValueError(name)
            part.rename(target)
        finally:
            part.unlink(missing_ok=True)
