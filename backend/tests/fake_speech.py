"""Stands in for the two speech models, which are too large for the test image."""


class FakeSpeech:
    says_at = 44100

    def __init__(self) -> None:
        self.word = "words"
        self.spoken: list[str] = []

    def hear(self, sound: bytes) -> str:
        """One word for each stretch of speech. A pause can split a sentence into two."""
        assert len(sound) > 16000
        return self.word

    def say(self, text: str) -> bytes:
        """A steady tone, a second for each sentence."""
        self.spoken.append(text)
        return b"\x00\x10\x00\xf0" * (self.says_at // 2)
