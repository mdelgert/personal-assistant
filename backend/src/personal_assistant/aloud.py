"""What to say for a reply. The page shows all of its Markdown, and only its words are spoken."""

import re
from collections.abc import Iterator
from dataclasses import dataclass

from personal_assistant import pipecat_setup  # isort: skip

from pipecat.utils.string import match_endofsentence

assert pipecat_setup  # noqa: S101

CODE = "The code is on the screen."
TABLE = "The table is on the screen."

# Models also start code inside a list item.
FENCE = re.compile(r"(?:(?:[-*+>]|\d+[.)])\s+)*(`{3,}|~{3,})[^`\n]*(\n|$)")


def spoken(markdown: str) -> str:
    """The words of a sentence, without the marks around them. Empty if there is nothing to say."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", markdown)
    text = re.sub(r"https?://(www\.)?([^\s/]+)\S*", r"\2", text)
    text = re.sub(r"^\s*(#+|>|[-*+])\s+", "", text)
    text = re.sub(r"[*`~]+", "", text)
    text = re.sub(r"[|#_\\]+", " ", text)
    text = " ".join(text.split())
    return text if re.search(r"\w", text) else ""


def first_sentence(text: str, done: bool) -> str:
    """Empty if the first sentence may still go on. Once the text is done, it is all of the rest."""
    length = match_endofsentence(text)
    # The next letter shows that the sentence is over: "3." may become "3.5".
    if length >= len(text.rstrip()):
        length = 0
    if line := re.match(r"\s*[^\n]+\n", text):
        length = min(length or len(text), line.end())
    if not length and done:
        length = len(text)
    return text[:length]


@dataclass
class Sentence:
    start: int
    end: int
    """Where it is in the reply's text."""
    words: str
    """What to say for it. Empty for nothing."""
    shown: bool = False
    """The words only point at the screen, where the owner sees the code or table itself."""
    seconds: float | None = None
    """How long it takes to say. Unknown until it is made into sound."""


class Script:
    """A reply's text, taken a sentence at a time while it is still being written."""

    def __init__(self, text: str = "") -> None:
        self.text = text
        self.at = 0
        self.fence = ""
        """What the code we are in started with."""
        self.in_table = False

    def take(self, length: int, words: str, shown: bool = False) -> Sentence:
        start, self.at = self.at, self.at + length
        return Sentence(start, self.at, words, shown)

    def next(self, done: bool) -> Sentence | None:
        """Nothing if more has to be written first."""
        rest = self.text[self.at :]
        if self.fence:
            return self.skip_code(rest, done)
        bare = rest.lstrip()
        before = len(rest) - len(bare)
        new_line = "\n" in rest[:before] or self.text[: self.at].endswith("\n") or not self.at
        if fence := FENCE.match(bare):
            if not fence[2] and not done:
                return None
            self.fence = fence[1]
            return self.take(before + fence.end(), CODE, shown=True)
        if "\n" in rest[:before]:
            self.in_table = False
        if new_line and bare.startswith("|"):
            line = bare.find("\n") + 1 or (len(bare) if done else 0)
            if not line:
                return None
            words, self.in_table = "" if self.in_table else TABLE, True
            return self.take(before + line, words, shown=True)
        sentence = first_sentence(rest, done)
        if not sentence:
            return None
        self.in_table = False
        return self.take(len(sentence), spoken(sentence))

    def skip_code(self, rest: str, done: bool) -> Sentence | None:
        end = re.search(
            rf"^[ \t>]*{self.fence[0]}{{{len(self.fence)},}}[ \t]*(\n|\Z)", rest, re.MULTILINE
        )
        if end and (end[1] or done):
            length, self.fence = end.end(), ""
        elif done:
            length, self.fence = len(rest), ""
        else:
            length = rest.rfind("\n") + 1
        return self.take(length, "") if length else None


def aloud(text: str) -> Iterator[str]:
    """What to say for a finished text, a sentence at a time."""
    script = Script(text)
    while sentence := script.next(done=True):
        if sentence.words:
            yield sentence.words
