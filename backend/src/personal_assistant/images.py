"""Checks the pictures the owner attaches, and keeps nothing in the file but the picture.

Photos can hold where they were taken. The page already draws each picture again, which turns photos
the right way up and makes other kinds PNG. This is the part that counts: it copies only the pieces
that make up the picture, without unpacking it, so no image library is exposed to the file.
"""

import base64
import binascii
import struct
import zlib
from typing import Any, cast

from personal_assistant.texts import MOST_TEXTS, BadText, as_text

MOST_IMAGES = 5
LARGEST_FILE = 10 * 1024 * 1024
LARGEST_BODY = MOST_IMAGES * LARGEST_FILE * 4 // 3 + 1024 * 1024
"""The browser sends pictures as text, which takes a third more space."""

MOST_PIXELS = 50_000_000

PNG_START = b"\x89PNG\r\n\x1a\n"
PNG_KEPT = {b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND"}
JPEG_START = b"\xff\xd8"
JPEG_END = 0xD9
JPEG_SCAN = 0xDA
JPEG_SIZES = {*range(0xC0, 0xD0)} - {0xC4, 0xC8, 0xCC}
"""The segments that hold the width and height."""
JPEG_KEPT = {*range(0xC0, 0xD0), 0xDA, 0xDB, 0xDD}


class BadImage(ValueError):
    """Its text is for the owner."""


def check_size(width: int, height: int) -> None:
    if not 0 < width * height <= MOST_PIXELS:
        raise BadImage("This image has too many pixels")


def clean_png(data: bytes) -> bytes:
    kept = bytearray(PNG_START)
    at = len(PNG_START)
    while True:
        length, kind = struct.unpack_from(">I4s", data, at)
        end = at + 12 + length
        (checksum,) = struct.unpack_from(">I", data, end - 4)
        if checksum != zlib.crc32(data[at + 4 : end - 4]):
            raise ValueError("Damaged chunk")
        if (at == len(PNG_START)) != (kind == b"IHDR"):
            raise ValueError("The size comes first, and once")
        if kind == b"IHDR":
            check_size(*struct.unpack_from(">II", data, at + 8))
        if kind in PNG_KEPT:
            kept += data[at:end]
        if kind == b"IEND":
            return bytes(kept)
        at = end


def clean_jpeg(data: bytes) -> bytes:
    kept = bytearray(JPEG_START)
    at = len(JPEG_START)
    sized = False
    while True:
        start, marker = data[at], data[at + 1]
        if start != 0xFF:
            raise ValueError("A segment should start here")
        if marker == 0xFF:
            # Any number of these may come before a marker.
            at += 1
            continue
        if marker == JPEG_END:
            if not sized:
                raise ValueError("No picture")
            return bytes(kept + data[at : at + 2])
        (length,) = struct.unpack_from(">H", data, at + 2)
        end = at + 2 + length
        if marker in JPEG_SIZES:
            height, width = struct.unpack_from(">HH", data, at + 5)
            check_size(width, height)
            sized = True
        if marker == JPEG_SCAN:
            # The picture's data follows, up to the next marker that isn't part of it.
            while data[end] != 0xFF or data[end + 1] == 0 or 0xD0 <= data[end + 1] <= 0xD7:
                end = data.index(0xFF, end + 1)
        if marker in JPEG_KEPT:
            kept += data[at:end]
        at = end


def clean(data: bytes) -> tuple[bytes, str]:
    """The picture without anything else that was in its file, and its type."""
    if len(data) > LARGEST_FILE:
        raise BadImage(f"An image can be at most {LARGEST_FILE // 1024 // 1024} MB")
    try:
        if data.startswith(PNG_START):
            return clean_png(data), "image/png"
        if data.startswith(JPEG_START):
            return clean_jpeg(data), "image/jpeg"
    except (struct.error, IndexError, ValueError) as error:
        if isinstance(error, BadImage):
            raise
        raise BadImage("This image is damaged") from None
    raise BadImage("Only PNG, JPEG, WebP and GIF images can be attached")


def clean_part(part: dict[str, Any]) -> dict[str, Any]:
    """A picture stays a file. A text file becomes text."""
    head, _, text = str(part.get("url")).partition(",")
    if not (head.startswith("data:") and head.endswith(";base64")):
        raise BadImage("Attach the file itself, not a link")
    try:
        data = base64.b64decode(text, validate=True)
    except binascii.Error:
        raise BadImage("This file is damaged") from None
    if head == "data:text/plain;base64":
        name = " ".join(str(part.get("filename") or "file").split())[:200]
        return {"type": "text", "text": as_text(name, data)}
    cleaned, media_type = clean(data)
    url = f"data:{media_type};base64,{base64.b64encode(cleaned).decode()}"
    return {"type": "file", "mediaType": media_type, "url": url}


def clean_message(message: dict[str, Any]) -> int:
    """Cleans the files in a message from the owner, and says how many pictures there are."""
    parts = cast(list[dict[str, Any]], message.get("parts") or [])
    files = [index for index, part in enumerate(parts) if part.get("type") == "file"]
    if len(files) > MOST_IMAGES + MOST_TEXTS:
        raise BadImage(f"A message can have at most {MOST_IMAGES + MOST_TEXTS} files")
    for index in files:
        parts[index] = clean_part(parts[index])
    images = sum(parts[index]["type"] == "file" for index in files)
    if images > MOST_IMAGES:
        raise BadImage(f"A message can have at most {MOST_IMAGES} images")
    if len(files) - images > MOST_TEXTS:
        raise BadText(f"A message can have at most {MOST_TEXTS} text files")
    return images
