"""Stands in for the two speech models, which are too large for the test image."""

import time

from personal_assistant.tuning import Tuning


class FakeSpeech:
    says_at = 44100

    def __init__(self) -> None:
        self.word = "words"
        self.spoken: list[str] = []
        self.tuning = Tuning()
        self.slowness = 0.0

    def hear(self, sound: bytes) -> str:
        """One word for each stretch of speech. A pause can split a sentence into two."""
        assert len(sound) > 16000
        time.sleep(self.slowness)
        return self.word

    def close(self) -> None:
        pass

    def say(self, text: str, tuning: Tuning) -> bytes:
        """A steady, audible tone, a second for each sentence."""
        self.spoken.append(text)
        self.tuning = tuning
        return (b"\x00\x10" * 50 + b"\x00\xf0" * 50) * (self.says_at // 100)
