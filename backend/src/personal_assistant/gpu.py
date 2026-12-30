"""What faster-whisper needs to use an NVIDIA GPU. It is not in the image, because it is large.

python -m personal_assistant.gpu FOLDER    downloads it there (about 1.5 GB). The installer runs it.

The packages and their checksums are pinned in uv.lock, group "gpu". The image has that list.
"""

import ctypes
import hashlib
import importlib
import os
import re
import subprocess
import sys
import tempfile
from functools import cached_property
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

LIST = Path("/app/gpu.txt")
LIBRARIES = (
    "nvidia/cublas/lib/libcublasLt.so.12",
    "nvidia/cublas/lib/libcublas.so.12",
    "nvidia/cudnn/lib/libcudnn.so.9",
)


def cards() -> int:
    """How many NVIDIA GPUs the driver shows to the app."""
    try:
        driver = ctypes.CDLL("libcuda.so.1")
    except OSError:
        return 0
    count = ctypes.c_int()
    if driver.cuInit(0) or driver.cuDeviceGetCount(ctypes.byref(count)):
        return 0
    return count.value


def place(root: Path, wanted: str) -> Path:
    """Each list has a folder of its own, so two versions of the app can share the root."""
    return root / hashlib.sha256(wanted.encode()).hexdigest()[:16]


class Gpu:
    def __init__(self, root: Path | None, cache: Path) -> None:
        self.root = root
        self.cache = cache

    @cached_property
    def problem(self) -> str:
        """Why it can't be used, for the owner. Empty if it can."""
        if not cards():
            return "No NVIDIA GPU was found."
        if not self.folder:
            return "The files for the GPU are missing. Run the installer again with --gpu."
        return ""

    @cached_property
    def folder(self) -> Path | None:
        if not self.root or not LIST.is_file():
            return None
        folder = place(self.root, LIST.read_text())
        return folder if folder.is_dir() else None

    def faster_whisper(self) -> Any:
        assert self.folder  # noqa: S101
        if str(self.folder) not in sys.path:
            # Last, so that the app's own packages always come first.
            sys.path.append(str(self.folder))
            # NVIDIA's driver builds programs for this card once, which takes 10 seconds.
            os.environ.setdefault("CUDA_CACHE_PATH", str(self.cache))
            for library in LIBRARIES:
                # Loaded by their full names, faster-whisper finds them by their short ones.
                ctypes.CDLL(str(self.folder / library), ctypes.RTLD_GLOBAL)
        return importlib.import_module("faster_whisper")


def is_here(requirement: str) -> bool:
    """Whether the image has this very version, so that it isn't downloaded a second time."""
    found = re.match(r"([\w.-]+)==([^\s;]+)", requirement)
    try:
        return bool(found) and version(found[1]) == found[2]
    except PackageNotFoundError:
        return False


def missing(wanted: str) -> str:
    entries = re.split(r"\n(?=[\w-])", re.sub(r"^\s*#.*\n", "", wanted, flags=re.MULTILINE))
    return "\n".join(entry for entry in entries if entry.strip() and not is_here(entry))


def main(root: Path) -> None:
    wanted = LIST.read_text()
    folder = place(root, wanted)
    if folder.is_dir():
        print("The files for the GPU are there.")
        return
    with tempfile.TemporaryDirectory(dir=root, prefix=".new-") as work:
        chosen = Path(work) / "list.txt"
        chosen.write_text(missing(wanted))
        pip = [f"{sys.base_prefix}/bin/python3", "-I", "-m", "pip", "install", "--no-deps"]
        pip += [
            "--require-hashes",
            "--only-binary=:all:",
            "--no-cache-dir",
            "--root-user-action=ignore",
        ]
        subprocess.run([*pip, "--target", f"{work}/files", "-r", str(chosen)], check=True)  # noqa: S603
        (Path(work) / "files").rename(folder)
    print("The files for the GPU are ready.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]))
