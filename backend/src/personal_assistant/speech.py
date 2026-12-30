"""Turns speech into text and text into speech, on this computer's processor.

The models are files that scripts/get-speech-models.sh downloads once. Without them voice is off.
"""

import json
import re
import threading
from pathlib import Path
from typing import Any, Protocol
from unicodedata import normalize

from personal_assistant import pipecat_setup  # isort: skip

import numpy as np
import onnx_asr
import onnxruntime  # pyright: ignore[reportMissingTypeStubs]

assert pipecat_setup  # noqa: S101
runtime: Any = onnxruntime
listening: Any = onnx_asr

HEARS_AT = 16000
"""Samples per second that `hear` expects."""

THREADS = 4
STEPS = 8
"""More steps sound a little better and take longer."""
SPEED = 1.05
VOICE = "F1"

# What the voice model can't say, or would say wrongly.
SAID_AS = {"\u2013": "-", "\u2014": " - ", "\u2011": "-", "\u201c": '"', "\u201d": '"'} | {
    "\u2018": "'",
    "\u2019": "'",
    "&": " and ",
    "@": " at ",
    "%": " percent",
    "\u00b0C": " degrees Celsius",
    "\u00b0F": " degrees Fahrenheit",
    "\u00b0": " degrees",
}


class Speech(Protocol):
    says_at: int
    """Samples per second that `say` returns."""

    def hear(self, sound: bytes) -> str: ...
    def say(self, text: str) -> bytes: ...


def options() -> Any:
    chosen = runtime.SessionOptions()
    chosen.intra_op_num_threads = THREADS
    chosen.log_severity_level = 3
    return chosen


def spoken(markdown: str) -> str:
    """The words of a sentence, without the marks around them. Empty if there is nothing to say."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", markdown)
    text = re.sub(r"https?://(www\.)?([^\s/]+)\S*", r"\2", text)
    text = re.sub(r"^\s*(#+|>|[-*+]|```\w*)\s+", "", text)
    text = re.sub(r"[*`~]+", "", text)
    text = re.sub(r"[|#_\\]+", " ", text)
    text = " ".join(text.split())
    return text if re.search(r"\w", text) else ""


class Voice:
    """Supertonic 3, a small model that needs no separate pronunciation program."""

    def __init__(self, folder: Path) -> None:
        def load(name: str) -> Any:
            path = str(folder / "onnx" / f"{name}.onnx")
            return runtime.InferenceSession(path, options(), ["CPUExecutionProvider"])

        settings = json.loads((folder / "onnx" / "tts.json").read_text())
        self.rate = int(settings["ae"]["sample_rate"])
        squeeze = settings["ttl"]["chunk_compress_factor"]
        self.step = settings["ae"]["base_chunk_size"] * squeeze
        """Samples in each step of the sound that the model draws."""
        self.width = settings["ttl"]["latent_dim"] * squeeze
        self.letters: list[int] = json.loads((folder / "onnx" / "unicode_indexer.json").read_text())
        style = json.loads((folder / "voice_styles" / f"{VOICE}.json").read_text())
        self.style, self.pace = (
            np.array(style[key]["data"], np.float32).reshape(style[key]["dims"])
            for key in ("style_ttl", "style_dp")
        )
        self.duration, self.encoder, self.painter, self.vocoder = (
            load(name)
            for name in ("duration_predictor", "text_encoder", "vector_estimator", "vocoder")
        )
        self.random = np.random.default_rng()

    def ids(self, text: str) -> Any:
        for written, said in SAID_AS.items():
            text = text.replace(written, said)
        text = " ".join(normalize("NFKD", text).split())
        if text[-1:].isalnum():
            text += "."
        known = [
            self.letters[ord(letter)] for letter in f"<en>{text}</en>" if ord(letter) < 0x10000
        ]
        return np.array([[letter for letter in known if letter >= 0]], np.int64)

    def say(self, text: str) -> bytes:
        ids = self.ids(text)
        mask = np.ones((1, 1, ids.shape[1]), np.float32)
        given = {"text_ids": ids, "text_mask": mask}
        seconds: Any = self.duration.run(None, given | {"style_dp": self.pace})[0]
        samples = int(seconds[0] / SPEED * self.rate)
        meaning = self.encoder.run(None, given | {"style_ttl": self.style})[0]
        length = -(-samples // self.step)
        sound: Any = self.random.standard_normal((1, self.width, length), np.float32)
        for step in range(STEPS):
            sound = self.painter.run(
                None,
                {
                    "noisy_latent": sound,
                    "text_emb": meaning,
                    "style_ttl": self.style,
                    "text_mask": mask,
                    "latent_mask": np.ones((1, 1, length), np.float32),
                    "current_step": np.array([step], np.float32),
                    "total_step": np.array([STEPS], np.float32),
                },
            )[0]
        wave: Any = self.vocoder.run(None, {"latent": sound})[0]
        return (wave.reshape(-1)[:samples].clip(-1, 1) * 32767).astype("<i2").tobytes()


class LocalSpeech:
    def __init__(self, folder: Path) -> None:
        self.ears = listening.load_model(
            "nemo-parakeet-tdt-0.6b-v3",
            folder / "parakeet",
            quantization="int8",
            sess_options=options(),
            providers=["CPUExecutionProvider"],
        )
        self.voice = Voice(folder / "supertonic")
        self.says_at = self.voice.rate
        # Two sentences at once would only slow each other down.
        self.speaking = threading.Lock()

    def hear(self, sound: bytes) -> str:
        samples = np.frombuffer(sound, "<i2").astype(np.float32) / 32768
        return str(self.ears.recognize(samples, sample_rate=HEARS_AT)).strip()

    def say(self, text: str) -> bytes:
        with self.speaking:
            return self.voice.say(text)
