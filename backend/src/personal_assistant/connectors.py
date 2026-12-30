"""MCP servers, and the only way to their tools: through the permission core."""

import asyncio
import logging
import re
import sys
from collections.abc import Callable, Sequence
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastmcp.client.transports import ClientTransport, StdioTransport
from mcp.types import Tool as McpTool
from pydantic_ai import RunContext, ToolDefinition
from pydantic_ai.exceptions import ApprovalRequired, ModelRetry, ToolFailed
from pydantic_ai.mcp import MCPToolset
from pydantic_ai.toolsets import AbstractToolset
from pydantic_ai.toolsets.abstract import ToolsetTool
from pydantic_ai.toolsets.external import TOOL_SCHEMA_VALIDATOR

from personal_assistant.approvals import Approvals, Call
from personal_assistant.permissions import Decision, LockFile, Mode, decide
from personal_assistant.tools import Definition, Hints, Tools

REFRESH_SECONDS = 600
RETRY_SECONDS = 30
CONNECT_SECONDS = 20
CALL_SECONDS = 120

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Server:
    name: str
    """Letters, digits and hyphens, so the tool names shown to the model can't be confused."""
    trusted: bool
    """Whether to believe what it says about its tools the first time they are seen."""
    connect: Callable[[], ClientTransport]

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[a-z0-9-]{1,20}", self.name):
            raise ValueError(f"{self.name!r} can't be a server's name")

    def model_name(self, tool: str) -> str:
        return f"{self.name}_{re.sub(r'[^A-Za-z0-9_-]', '_', tool)}"[:64]

    def session(self) -> MCPToolset[None]:
        return MCPToolset(
            self.connect(),
            id=self.name,
            cache_tools=False,
            tool_error_behavior="failed",
            init_timeout=CONNECT_SECONDS,
            read_timeout=CALL_SECONDS,
        )


def notes(folder: Path) -> Server:
    """The built-in test server."""

    def connect() -> ClientTransport:
        # The server gets only these and a few harmless variables such as PATH, never the app's own.
        env = {"PYTHONPATH": str(Path(__file__).parent.parent), "PYTHONDONTWRITEBYTECODE": "1"}
        arguments = ["-m", "personal_assistant.notes_server", str(folder / "test-notes.json")]
        return StdioTransport(sys.executable, arguments, env=env, keep_alive=False)

    return Server("notes", trusted=True, connect=connect)


def definition_of(tool: McpTool) -> Definition:
    said = tool.annotations
    return Definition(
        name=tool.name,
        title=tool.title or (said.title if said else None),
        description=tool.description or "",
        parameters=tool.input_schema,
        returns=tool.output_schema,
        hints=Hints(
            read_only=said.read_only_hint,
            destructive=said.destructive_hint,
            open_world=said.open_world_hint,
        )
        if said
        else Hints(),
    )


class Connectors:
    def __init__(
        self, servers: Sequence[Server], tools: Tools, approvals: Approvals, locks: LockFile
    ) -> None:
        self.servers = servers
        self.tools = tools
        self.approvals = approvals
        self.locks = locks
        self.offered: dict[str, list[Definition]] = {}
        """What each server offered when last asked. A server that never answered isn't here."""

    async def ask(self, server: Server, session: MCPToolset[None]) -> dict[str, Definition]:
        found = [definition_of(tool) for tool in await session.list_tools()]
        self.tools.learn(server.name, found, trusted=server.trusted)
        self.offered[server.name] = found
        return {definition.name: definition for definition in found}

    async def refresh(self) -> bool:
        """Ask every server for its tools. Whether they all answered."""

        async def one(server: Server) -> bool:
            try:
                async with server.session() as session:
                    await self.ask(server, session)
            except Exception as error:
                log.warning("%s didn't answer: %s", server.name, error)
                return False
            return True

        return all(await asyncio.gather(*(one(server) for server in self.servers)))

    async def keep_fresh(self) -> None:
        while self.servers:
            answered = await self.refresh()
            await asyncio.sleep(REFRESH_SECONDS if answered else RETRY_SECONDS)

    def toolsets(self) -> list[AbstractToolset[None]]:
        """For one reply. A server that hasn't answered yet has no tools."""
        return [GuardedTools(self, s) for s in self.servers if s.name in self.offered]


class GuardedTools(AbstractToolset[None]):
    """One server's tools. Every call is decided here, just before it would run."""

    def __init__(self, connectors: Connectors, server: Server) -> None:
        self.connectors = connectors
        self.server = server
        self.tools = {server.model_name(d.name): d for d in connectors.offered[server.name]}
        # Auto isn't available until its checker passes the evals, so nothing can choose it yet.
        self.mode: Mode = "manual"

    @property
    def id(self) -> str:
        return self.server.name

    async def get_tools(self, ctx: RunContext[None]) -> dict[str, ToolsetTool[None]]:
        return {
            name: ToolsetTool(
                toolset=self,
                tool_def=ToolDefinition(
                    name=name,
                    description=definition.description,
                    parameters_json_schema=definition.parameters,
                ),
                max_retries=1,
                args_validator=TOOL_SCHEMA_VALIDATOR,
            )
            for name, definition in self.tools.items()
        }

    async def call_tool(
        self, name: str, tool_args: dict[str, Any], ctx: RunContext[None], tool: ToolsetTool[None]
    ) -> Any:
        wanted = self.tools[name].name
        reached = False
        try:
            async with self.server.session() as session:
                # The tool as it is now, which may not be what the model or the owner saw.
                offered = await self.connectors.ask(self.server, session)
                if wanted not in offered:
                    raise ToolFailed("This tool no longer exists, so nothing was done.")
                self.permit(offered[wanted], tool_args, ctx)
                reached = True
                return await session.direct_call_tool(wanted, tool_args)
        except ApprovalRequired, ToolFailed, ModelRetry:
            raise
        except Exception as error:
            log.warning("%s/%s failed: %s", self.server.name, wanted, type(error).__name__)
            if reached:
                raise ToolFailed(
                    "The tool stopped answering. It may or may not have run."
                ) from None
            raise ToolFailed("The tool's server isn't answering, so nothing was done.") from None

    def permit(
        self, definition: Definition, arguments: dict[str, Any], ctx: RunContext[None]
    ) -> None:
        """Return if the call may run now. Otherwise ask the owner, or refuse."""
        known = self.connectors.tools.get(self.server.name, definition.name)
        if known is None or ctx.conversation_id is None or ctx.tool_call_id is None:
            raise ToolFailed("This call can't be checked, so it did not run.")
        decision = decide(
            known.setting,
            reviewed=known.reviewed,
            mode=self.mode,
            lock=self.connectors.locks.lock(self.server.name, definition.name),
        )
        if decision is Decision.RUN:
            return
        if decision is Decision.REFUSE:
            raise ToolFailed("The owner has blocked this tool, so it did not run.")
        call = Call(
            chat_id=ctx.conversation_id,
            call_id=ctx.tool_call_id,
            server=self.server.name,
            tool=definition.name,
            fingerprint=known.fingerprint,
            arguments=arguments,
        )
        if not ctx.tool_call_approved:
            self.connectors.approvals.ask(call, offer_always=decision is Decision.ASK)
            raise ApprovalRequired
        if not self.connectors.approvals.use(call):
            raise ToolFailed("The approval expired or the tool has changed, so it did not run.")


async def stop(task: asyncio.Task[None]) -> None:
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task
