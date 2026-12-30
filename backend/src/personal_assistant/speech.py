"""Turns speech into text and text into speech, on this computer's processor.

The models are files that scripts/get-speech-models.sh downloads once. Without them voice is off.
"""

import ctypes
import re
import threading
from pathlib import Path
from typing import Any, Protocol

from personal_assistant import pipecat_setup  # isort: skip

import espeakng_loader  # pyright: ignore[reportMissingTypeStubs]
import kokoro_onnx
import numpy as np
import onnx_asr
import onnxruntime  # pyright: ignore[reportMissingTypeStubs]

assert pipecat_setup  # noqa: S101
runtime: Any = onnxruntime
listening: Any = onnx_asr
kokoro: Any = kokoro_onnx
espeak_files: Any = espeakng_loader

HEARS_AT = 16000
"""Samples per second that `hear` expects."""

THREADS = 4
# A mark ends a phrase only before a space, so 3.5 and 5:30 stay whole.
PAUSE = re.compile(
    r"""(\s*[;:,.!?\u2026]+["')\u201d\u2019]*(?:\s+|$)|\s*[\u2014\u2013]\s*|\s+-\s+)"""
)
# Its own names for them. It has no voice called en-gb.
ACCENTS = {"en-us": b"gmw/en-US", "en-gb": b"gmw/en"}

PRICE = re.compile(r"\$(\d[\d,]*(?:\.\d+)?)")
TITLE = re.compile(r"\b(Dr|Mr|Mrs|Ms|Prof|St)\.")


class Speech(Protocol):
    says_at: int
    """Samples per second that `say` returns."""

    def hear(self, sound: bytes) -> str: ...
    def say(self, text: str, voice: str) -> bytes: ...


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


class Pronunciation:
    """eSpeak NG works out how each word sounds.

    Phonemizer could do this, but it loads eSpeak from a copy in /tmp, and the server may not run
    code from there. eSpeak keeps one state for the whole program, so use it from one thread.
    """

    def __init__(self) -> None:
        self.espeak = ctypes.CDLL(espeak_files.get_library_path())
        self.espeak.espeak_TextToPhonemes.restype = ctypes.c_char_p
        # 2: make no sound. 0x8000: report a problem instead of ending the program.
        if self.espeak.espeak_Initialize(2, 0, espeak_files.get_data_path().encode(), 0x8000) < 0:
            raise RuntimeError("eSpeak NG could not start")

    def sounds(self, text: str, language: str) -> str:
        """The marks between words stay, because the voice model pauses at them."""
        if self.espeak.espeak_SetVoiceByName(ACCENTS[language]) != 0:
            raise RuntimeError(f"eSpeak NG has no {language}")
        text = PRICE.sub(r"\1 dollars", TITLE.sub(r"\1", text))
        return "".join(
            part if number % 2 else self.words(part)
            for number, part in enumerate(PAUSE.split(text))
        ).strip()

    def words(self, text: str) -> str:
        rest = ctypes.c_char_p(text.encode())
        found: list[str] = []
        while rest.value:
            # 1: the text is UTF-8. 2: answer in the phonetic alphabet.
            found.append(self.espeak.espeak_TextToPhonemes(ctypes.byref(rest), 1, 2).decode())
        # It marks words from another language, like (fr).
        return re.sub(r"\([a-z-]+\)", "", " ".join(found)).strip()


class Kokoro:
    says_at = 24000

    def __init__(self, folder: Path) -> None:
        model = str(folder / "kokoro-v1.0.onnx")
        session = runtime.InferenceSession(model, options(), ["CPUExecutionProvider"])
        self.pronunciation = Pronunciation()
        self.model: Any = kokoro.Kokoro.from_session(session, str(folder / "voices-v1.0.bin"))

    def say(self, text: str, voice: str) -> bytes:
        language = "en-gb" if voice.startswith("b") else "en-us"
        sounds = self.pronunciation.sounds(text, language)
        if not re.search(r"\w", sounds):
            return b""
        wave, _ = self.model.create(sounds, voice=voice, is_phonemes=True)
        return (wave.clip(-1, 1) * 32767).astype("<i2").tobytes()


class Parakeet:
    def __init__(self, folder: Path) -> None:
        self.model = load_ears("nemo-parakeet-tdt-0.6b-v3", folder)

    def hear(self, sound: Any) -> str:
        return str(self.model.recognize(sound, sample_rate=HEARS_AT))


class Whisper:
    """Slower than Parakeet on a processor, and it needs to be told the language."""

    LONGEST = 30 * HEARS_AT

    def __init__(self, folder: Path) -> None:
        self.model = load_ears("onnx-community/" + folder.name, folder)

    def hear(self, sound: Any) -> str:
        # It ignores everything after 30 seconds.
        parts = [sound[at : at + self.LONGEST] for at in range(0, len(sound), self.LONGEST)]
        heard = [self.model.recognize(part, sample_rate=HEARS_AT, language="en") for part in parts]
        return " ".join(str(text).strip() for text in heard)


def load_ears(name: str, folder: Path) -> Any:
    return listening.load_model(
        name,
        folder,
        quantization="int8",
        sess_options=options(),
        providers=["CPUExecutionProvider"],
    )


class LocalSpeech:
    def __init__(self, folder: Path, listener: str = "parakeet") -> None:
        ears = Parakeet if listener == "parakeet" else Whisper
        self.ears = ears(folder / listener)
        self.voice = Kokoro(folder / "kokoro")
        self.says_at = self.voice.says_at
        # Two sentences at once would only slow each other down.
        self.speaking = threading.Lock()

    def hear(self, sound: bytes) -> str:
        return self.ears.hear(np.frombuffer(sound, "<i2").astype(np.float32) / 32768).strip()

    def say(self, text: str, voice: str) -> bytes:
        with self.speaking:
            return self.voice.say(text, voice)
