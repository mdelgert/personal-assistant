"""Import this before anything from Pipecat."""

import os
import sys
from types import ModuleType

from loguru import logger

# Pipecat writes what is said to its log.
logger.disable("pipecat")
# ONNX Runtime reports to Microsoft unless this is set before it is imported.
os.environ["ORT_DISABLE_TELEMETRY"] = "1"

# Parts of Pipecat this app never uses import Pillow. It isn't installed: see pyproject.toml.
pillow = ModuleType("PIL")
pillow.Image = None  # pyright: ignore[reportAttributeAccessIssue]
sys.modules.setdefault("PIL", pillow)
