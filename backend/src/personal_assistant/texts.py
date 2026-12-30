"""Text files the owner attaches. Each becomes text with its name, so any model can read it."""

import base64
import re
from html import escape, unescape

LARGEST_TEXT = 256 * 1024
MOST_TEXTS = 10

# The way assistant-ui's own text attachments are written.
SAVED = re.compile(r'<attachment name="([^"]*)">\n(.*)\n</attachment>', re.DOTALL)


class BadText(ValueError):
    """Its text is for the owner."""


def as_text(name: str, data: bytes) -> str:
    if len(data) > LARGEST_TEXT:
        raise BadText(f"A text file can be at most {LARGEST_TEXT // 1024} KB")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = "\0"
    if "\0" in text:
        raise BadText(f"{name} isn't a text file")
    return f'<attachment name="{escape(name)}">\n{text}\n</attachment>'


def as_file(text: str) -> tuple[str, str] | None:
    """A saved file's name, and its address for the page. Nothing if the owner wrote this."""
    found = SAVED.fullmatch(text)
    if not found:
        return None
    return unescape(
        found[1]
    ), f"data:text/plain;base64,{base64.b64encode(found[2].encode()).decode()}"
