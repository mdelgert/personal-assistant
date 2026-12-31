"""Two coding agents as tools, for the MCP demo kit: neither is an MCP server itself."""

import asyncio
import json
import os
import re
import signal
from contextlib import suppress
from pathlib import Path
from urllib.parse import urlsplit

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import PlainTextResponse

MODEL, OLLAMA, PORT = os.environ["AGENT_MODEL"], os.environ["OLLAMA_URL"], int(os.environ["PORT"])
SECONDS = 100  # The app gives up on a call after 120.
MOST_BYTES = 16_000
HOME = Path("/tmp")  # The only place that can be written to.
WORK = HOME / "work"
one_at_a_time = asyncio.Lock()  # They share a folder and the graphics card.
server = MCPServer("agents")


def configure() -> None:
    """OpenCode is told not to think first: with a small model that took longer than the work."""
    provider = {
        "settings": {"baseURL": OLLAMA, "apiKey": "ollama"},
        "models": {MODEL: {"body": {"reasoning_effort": "none"}}},
    }
    opencode = {
        "update": "disable",
        "share": "disabled",
        "snapshots": False,
        "providers": {"ollama": provider},
    }
    model = {"id": MODEL, "contextWindow": 32768}
    pi = {"baseUrl": OLLAMA, "api": "openai-completions", "apiKey": "ollama", "models": [model]}
    for path, settings in (
        (HOME / ".config/opencode/opencode.jsonc", opencode),
        (HOME / ".pi/agent/models.json", {"providers": {"ollama": pi}}),
    ):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(settings))
    WORK.mkdir(exist_ok=True)


async def ollama_answers() -> bool:
    address = urlsplit(OLLAMA)
    try:
        async with asyncio.timeout(3):
            _, writer = await asyncio.open_connection(address.hostname, address.port)
    except OSError:  # A timeout is one too.
        return False
    writer.close()
    return True


async def run(*command: str) -> str:
    if not await ollama_answers():
        raise ToolError(
            f"Can't reach Ollama at {OLLAMA}. A firewall may be in the way: see the guide."
        )
    async with one_at_a_time:
        process = await asyncio.create_subprocess_exec(
            *command,
            cwd=WORK,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        assert process.stdout
        output, note = b"", ""
        try:
            async with asyncio.timeout(SECONDS):
                while part := await process.stdout.read(4096):
                    output = (output + part)[-MOST_BYTES:]  # The answer comes last.
                if code := await process.wait():
                    note = f"\nIt failed with exit status {code}."
        except TimeoutError:
            note = f"\nStopped after {SECONDS} seconds, before it was done."
        finally:
            # Everything else in this container, because agents start commands that outlive them.
            with suppress(ProcessLookupError):
                os.kill(-1, signal.SIGKILL)
            await process.wait()
        text = re.sub(r"\x1b\[[0-9;]*m", "", output.decode(errors="replace"))  # Colours.
        return text.strip() + note or "It said nothing."


@server.tool()
async def ask_opencode(prompt: str) -> str:
    """Give the OpenCode coding agent a task, such as writing and running a small program. It works
    in a folder of its own, can't see the user's files, and remembers nothing, so say everything it
    needs."""
    return await run(
        "opencode", "run", "--standalone", "--auto", "-m", f"ollama/{MODEL}", "--", prompt
    )


@server.tool()
async def ask_pi(prompt: str) -> str:
    """Give the Pi coding agent a task, such as writing and running a small program. It works in a
    folder of its own, can't see the user's files, and remembers nothing, so say everything it
    needs."""
    options = ["--no-session", "--offline", "--no-mcp", "--no-approve", "--thinking", "off"]
    return await run("pi", "-p", *options, "--provider", "ollama", "--model", MODEL, "--", prompt)


@server.custom_route("/healthz", methods=["GET"])
async def health(_: Request) -> PlainTextResponse:
    return PlainTextResponse("ok")


if __name__ == "__main__":
    if not Path("/.dockerenv").exists():  # Because of what run() kills.
        raise SystemExit("Only for its own container.")
    configure()
    hosts = [f"127.0.0.1:{PORT}", f"localhost:{PORT}"]
    server.run(
        "streamable-http",
        host="0.0.0.0",
        port=PORT,
        transport_security=TransportSecuritySettings(allowed_hosts=hosts),
    )
