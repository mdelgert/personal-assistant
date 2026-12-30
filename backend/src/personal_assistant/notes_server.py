"""A small MCP server for tests and staging. It needs no outside service.

It has a tool of each kind the permission core must handle: read-only, write, destructive and one
that says nothing about itself. Three more return a picture with data, show progress, and ask the
owner a question. Its notes are in one file, so a test can see what really ran.

    python -m personal_assistant.notes_server FILE [PORT]

With a port it is a web server at /mcp, otherwise it uses standard input and output.
"""

import asyncio
import base64
import json
import struct
import sys
import zlib
from pathlib import Path
from typing import Annotated, Literal

from mcp.server import MCPServer
from mcp.server.mcpserver import Context, Elicit, ElicitationResult, Resolve
from mcp.types import CallToolResult, ImageContent, ToolAnnotations
from pydantic import BaseModel, Field

FIRST_NOTES = {"shopping": "milk and eggs", "garage": "The spare key is on the hook"}


pause = asyncio.sleep


class Printing(BaseModel):
    """What the server asks the owner before it prints."""

    copies: int = Field(1, title="Copies", ge=1, le=9)
    paper: Literal["A4", "Letter"] = Field(title="Paper")
    both_sides: bool = Field(False, title="Print on both sides")


def bars(lengths: list[int]) -> bytes:
    """A PNG with a dark bar on white for each number."""
    width, rows = 200, b""
    for length in lengths:
        dark = min(length * 6, width)
        rows += (b"\0" + bytes(dark) + b"\xff" * (width - dark)) * 16
        rows += (b"\0" + b"\xff" * width) * 8
    header = struct.pack(">IIBBBBB", width, 24 * len(lengths), 8, 0, 0, 0, 0)
    chunks = [(b"IHDR", header), (b"IDAT", zlib.compress(rows)), (b"IEND", b"")]
    return b"\x89PNG\r\n\x1a\n" + b"".join(
        struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
        for kind, body in chunks
    )


def notes_server(path: Path) -> MCPServer:
    server = MCPServer("notes", log_level="ERROR")

    def read() -> dict[str, str]:
        return json.loads(path.read_text()) if path.exists() else dict(FIRST_NOTES)

    def write(notes: dict[str, str]) -> None:
        path.write_text(json.dumps(notes))

    reads = ToolAnnotations(read_only_hint=True, open_world_hint=False)
    changes = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)
    destroys = ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False)

    @server.tool(title="List notes", annotations=reads)
    def list_notes() -> str:  # pyright: ignore[reportUnusedFunction]
        """List the names of the saved notes."""
        return ", ".join(read()) or "There are no notes."

    @server.tool(title="Read a note", annotations=reads)
    def read_note(name: str) -> str:  # pyright: ignore[reportUnusedFunction]
        """Read one saved note by name."""
        return read().get(name, "There is no note with that name.")

    @server.tool(title="Save a note", annotations=changes)
    def save_note(name: str, text: str) -> str:  # pyright: ignore[reportUnusedFunction]
        """Save a new note, or add to one that exists."""
        notes = read()
        write({**notes, name: f"{notes[name]}\n{text}" if name in notes else text})
        return f"Saved {name}."

    @server.tool(title="Delete a note", annotations=destroys)
    def delete_note(name: str) -> str:  # pyright: ignore[reportUnusedFunction]
        """Delete one saved note by name."""
        notes = read()
        if notes.pop(name, None) is None:
            return "There is no note with that name."
        write(notes)
        return f"Deleted {name}."

    @server.tool(title="Draw notes", annotations=reads)
    def draw_notes() -> CallToolResult:  # pyright: ignore[reportUnusedFunction]
        """Draw a bar for each note, as long as its text."""
        lengths = {name: len(text) for name, text in read().items()}
        drawn = base64.b64encode(bars(list(lengths.values()))).decode()
        return CallToolResult(
            content=[ImageContent(type="image", data=drawn, mime_type="image/png")],
            structured_content=lengths,
        )

    @server.tool(title="Count notes slowly", annotations=reads)
    async def count_notes(context: Context) -> str:  # pyright: ignore[reportUnusedFunction]
        """Count the notes one by one."""
        names = list(read())
        for number, name in enumerate(names, 1):
            await context.report_progress(number, len(names), name)
            await pause(1)
        return f"There are {len(names)} notes."

    def ask_how(name: str) -> Elicit[Printing]:
        return Elicit(f"How should {name} be printed?", Printing)

    @server.tool(title="Print a note", annotations=reads)
    def print_note(  # pyright: ignore[reportUnusedFunction]
        name: str, answer: Annotated[ElicitationResult[Printing], Resolve(ask_how)]
    ) -> str:
        """Pretend to print a note. The server asks the owner how."""
        if answer.action != "accept":
            return f"Nothing was printed. The owner's answer was {answer.action}."
        how = answer.data
        sides = "both sides" if how.both_sides else "one side"
        return f"Printed {name}: {how.copies} on {how.paper}, {sides}."

    # It has no hints on purpose, like many real tools.
    @server.tool(title="Tidy notes")
    def tidy_notes() -> str:  # pyright: ignore[reportUnusedFunction]
        """Put the notes in alphabetical order."""
        write(dict(sorted(read().items())))
        return "The notes are in order."

    return server


if __name__ == "__main__":
    server = notes_server(Path(sys.argv[1]))
    if len(sys.argv) > 2:
        server.run("streamable-http", port=int(sys.argv[2]))
    else:
        server.run("stdio")
