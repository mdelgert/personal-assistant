"""Whether Whisper can use an NVIDIA GPU. The image with the tag "gpu" has what that needs."""

import ctypes
from functools import cached_property
from importlib.util import find_spec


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


class Gpu:
    @cached_property
    def installed(self) -> bool:
        return find_spec("faster_whisper") is not None

    @cached_property
    def problem(self) -> str:
        """Why it can't be used, for the owner. Empty if it can."""
        if not self.installed:
            return "To use an NVIDIA GPU, run the installer with --gpu."
        return "" if cards() else "No NVIDIA GPU was found."
