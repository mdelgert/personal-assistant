"""A small MCP server for tests and staging. It needs no outside service.

It has one tool of each kind the permission core must handle: read-only, write, destructive and
one that says nothing about itself. Its notes are in one file, so a test can see what really ran.

    python -m personal_assistant.notes_server FILE [PORT]

With a port it is a web server at /mcp, otherwise it uses standard input and output.
"""

import json
import sys
from pathlib import Path

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

FIRST_NOTES = {"shopping": "milk and eggs", "garage": "The spare key is on the hook"}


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
