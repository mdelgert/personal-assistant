"""Makes the pictures the owner attaches safe to keep and to show to a model."""

import base64
import binascii
import warnings
from io import BytesIO
from typing import Any, cast

from PIL import Image, ImageOps

MOST_IMAGES = 5
LARGEST_FILE = 10 * 1024 * 1024
LARGEST_BODY = MOST_IMAGES * LARGEST_FILE * 4 // 3 + 1024 * 1024
"""The browser sends pictures as text, which takes a third more space."""

MOST_PIXELS = 50_000_000
LONGEST_SIDE = 2048
"""Models shrink larger pictures themselves."""

FORMATS = ("PNG", "JPEG", "WEBP", "GIF")


class BadImage(ValueError):
    """Its text is for the owner."""


def clean(data: bytes) -> tuple[bytes, str]:
    """The picture drawn again, so that nothing else in the file is kept, and its type.

    Photos can hold where they were taken. An animation keeps only its first picture.
    """
    if len(data) > LARGEST_FILE:
        raise BadImage(f"An image can be at most {LARGEST_FILE // 1024 // 1024} MB")
    try:
        with warnings.catch_warnings():
            # The size is checked here, before anything is unpacked.
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data), formats=FORMATS) as opened:
                if opened.width * opened.height > MOST_PIXELS:
                    raise BadImage("This image has too many pixels")
                kind = "JPEG" if opened.format == "JPEG" else "PNG"
                # The way up a photo should be shown is one of the details that go.
                upright = ImageOps.exif_transpose(opened)
                drawn = upright.convert("RGB" if kind == "JPEG" else "RGBA")
    except BadImage:
        raise
    except Exception as error:
        # A damaged file can fail in many ways inside the library.
        raise BadImage("Only PNG, JPEG, WebP and GIF images can be attached") from error
    drawn.thumbnail((LONGEST_SIDE, LONGEST_SIDE))
    # Pillow copies some of these into the new file.
    drawn.info.clear()
    out = BytesIO()
    drawn.save(out, kind, quality=90)
    return out.getvalue(), f"image/{kind.lower()}"


def clean_part(part: dict[str, Any]) -> dict[str, Any]:
    head, _, text = str(part.get("url")).partition(",")
    if not (head.startswith("data:") and head.endswith(";base64")):
        raise BadImage("Attach the image itself, not a link")
    try:
        data = base64.b64decode(text, validate=True)
    except binascii.Error:
        raise BadImage("This image arrived damaged") from None
    cleaned, media_type = clean(data)
    url = f"data:{media_type};base64,{base64.b64encode(cleaned).decode()}"
    return {"type": "file", "mediaType": media_type, "url": url}


def clean_message(message: dict[str, Any]) -> int:
    """Cleans the pictures in a message from the owner, and says how many there are."""
    parts = cast(list[dict[str, Any]], message.get("parts") or [])
    images = [index for index, part in enumerate(parts) if part.get("type") == "file"]
    if len(images) > MOST_IMAGES:
        raise BadImage(f"A message can have at most {MOST_IMAGES} images")
    for index in images:
        parts[index] = clean_part(parts[index])
    return len(images)
