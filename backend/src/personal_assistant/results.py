"""What a tool's answer becomes for the model and the page: text, pictures and data together.

The library's own version drops the data when there is also a picture.
"""

import base64
import binascii
from typing import Any

from fastmcp.client.client import CallToolResult
from mcp.types import (
    AudioContent,
    ContentBlock,
    EmbeddedResource,
    ImageContent,
    ResourceLink,
    TextContent,
    TextResourceContents,
)
from pydantic_ai.messages import BinaryContent

from personal_assistant.images import BadImage, clean


def picture(block: ImageContent, *, sees_images: bool) -> str | BinaryContent:
    if not sees_images:
        return "(A picture, but this model can't see images.)"
    try:
        data, media_type = clean(base64.b64decode(block.data, validate=True))
    except binascii.Error, BadImage:
        return "(A picture that can't be shown.)"
    return BinaryContent.narrow_type(BinaryContent(data, media_type=media_type))


def item(block: ContentBlock, *, sees_images: bool) -> str | BinaryContent:
    match block:
        case TextContent():
            return block.text
        case ImageContent():
            return picture(block, sees_images=sees_images)
        case EmbeddedResource(resource=TextResourceContents() as resource):
            return resource.text
        case ResourceLink():
            return f"{block.title or block.name}: {block.uri}"
        case AudioContent() | EmbeddedResource():
            return "(Something other than text or a picture, which can't be shown.)"


def for_the_model(block: ContentBlock) -> bool:
    said = block.annotations.audience if block.annotations else None
    return said is None or "assistant" in said


def content_of(result: CallToolResult, *, sees_images: bool) -> Any:
    blocks = [block for block in result.content if for_the_model(block)]
    items: list[Any] = [item(block, sees_images=sees_images) for block in blocks]
    data = result.structured_content
    if data is not None:
        if all(isinstance(block, TextContent) for block in blocks):
            # The text says the same again, for programs that can't read the data.
            items = []
        # Servers put a plain value inside an object with this one name.
        items.append(data["result"] if data.keys() == {"result"} else data)
    return items[0] if len(items) == 1 else items or "Done."


def error_of(result: CallToolResult) -> str:
    texts = [block.text for block in result.content if isinstance(block, TextContent)]
    return "\n".join(texts) or "The tool failed without saying why."
