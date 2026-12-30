"""Import this before anything from Pipecat."""

import os
import sys
from types import ModuleType

from loguru import logger

# Pipecat writes what is said to its log.
logger.disable("pipecat")
# ONNX Runtime reports to Microsoft unless this is set before it is imported.
os.environ["ORT_DISABLE_TELEMETRY"] = "1"

# Parts of Pipecat this app never uses import these two. They aren't installed: see pyproject.toml.
for package, wanted in {"PIL": "Image", "num2words": "num2words"}.items():
    stand_in = ModuleType(package)
    setattr(stand_in, wanted, None)
    sys.modules.setdefault(package, stand_in)
