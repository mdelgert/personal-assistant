"""Turns speech into text and text into speech, on this computer.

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

from personal_assistant.ears import Ears, Listener
from personal_assistant.gpu import Gpu
from personal_assistant.listeners import Choice, Device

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


class Mouth(Protocol):
    """An engine that speaks."""

    says_at: int
    """Samples per second that `say` returns."""

    def say(self, text: str, voice: str) -> bytes: ...


class Speech:
    def __init__(self, ears: Ears, mouth: Mouth) -> None:
        self.hear = ears.hear
        self.mouth = mouth
        self.says_at = mouth.says_at
        # Two sentences at once would only slow each other down.
        self.speaking = threading.Lock()

    def say(self, text: str, voice: str) -> bytes:
        with self.speaking:
            return self.mouth.say(text, voice)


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


def samples(sound: bytes) -> Any:
    return np.frombuffer(sound, "<i2").astype(np.float32) / 32768


class OnnxListener:
    def __init__(self, name: str, folder: Path) -> None:
        self.model: Any = listening.load_model(
            name,
            folder,
            quantization="int8",
            sess_options=options(),
            providers=["CPUExecutionProvider"],
        )

    def close(self) -> None:
        self.model = None


class Parakeet(OnnxListener):
    def __init__(self, folder: Path) -> None:
        super().__init__("nemo-parakeet-tdt-0.6b-v3", folder)

    def hear(self, sound: bytes) -> str:
        return str(self.model.recognize(samples(sound), sample_rate=HEARS_AT)).strip()


class Whisper(OnnxListener):
    """Slower than Parakeet on a processor, and it needs to be told the language."""

    LONGEST = 30 * HEARS_AT

    def __init__(self, folder: Path) -> None:
        super().__init__("onnx-community/" + folder.name, folder)

    def hear(self, sound: bytes) -> str:
        wave = samples(sound)
        # It ignores everything after 30 seconds.
        parts = [wave[at : at + self.LONGEST] for at in range(0, len(wave), self.LONGEST)]
        heard = [self.model.recognize(part, sample_rate=HEARS_AT, language="en") for part in parts]
        return " ".join(str(text).strip() for text in heard).strip()


class FasterWhisper:
    """Whisper on the GPU. If that fails it runs the same files on the CPU."""

    NO_SPEECH = 0.4
    """Pipecat's limit. Whisper makes up words for a part that is more likely silence than this."""

    def __init__(self, folder: Path, gpu: Gpu, device: Device) -> None:
        kind, numbers = ("cuda", "int8_float16") if device == "gpu" else ("cpu", "int8")
        self.model: Any = gpu.faster_whisper().WhisperModel(
            str(folder), device=kind, compute_type=numbers, cpu_threads=THREADS
        )
        # The first time is slow, and shows whether it works.
        self.hear(bytes(2 * HEARS_AT))

    def hear(self, sound: bytes) -> str:
        parts, _ = self.model.transcribe(samples(sound), language="en")
        return " ".join(
            part.text.strip() for part in parts if part.no_speech_prob < self.NO_SPEECH
        ).strip()

    def close(self) -> None:
        self.model.model.unload_model()
        self.model = None


def load_listener(gpu: Gpu, choice: Choice, folder: Path) -> Listener:
    if folder.name.startswith("faster-"):
        return FasterWhisper(folder, gpu, choice.device)
    return Parakeet(folder) if choice.listener == "parakeet" else Whisper(folder)
