"""The MCP servers in use, and the only way to their tools: through the permission core."""

import asyncio
import logging
import re
import sys
from collections.abc import Callable, Generator, Iterable
from contextlib import contextmanager, suppress
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from typing import Any

from anyio.to_thread import run_sync
from fastmcp.client.elicitation import ElicitationHandler
from fastmcp.client.transports import ClientTransport, StdioTransport, StreamableHttpTransport
from mcp.client.oauth import AuthorizationRequiredError, UserAuth
from mcp.shared.exceptions import MCPError
from mcp.types import ElicitRequestParams, ElicitResult
from mcp.types import Tool as McpTool
from pydantic_ai import RunContext, ToolDefinition
from pydantic_ai.exceptions import ApprovalRequired, ToolFailed
from pydantic_ai.mcp import MCPToolset
from pydantic_ai.toolsets import AbstractToolset
from pydantic_ai.toolsets.abstract import ToolsetTool
from pydantic_ai.toolsets.external import TOOL_SCHEMA_VALIDATOR

from personal_assistant.approvals import Approvals, Call
from personal_assistant.permissions import Decision, LockFile, Mode, decide
from personal_assistant.questions import (
    ANSWER_SECONDS,
    QUESTIONS_PER_CALL,
    Questions,
    ShowQuestion,
    question_from,
    show_no_question,
)
from personal_assistant.results import content_of, error_of
from personal_assistant.server_sign_in import sign_in_needed
from personal_assistant.tools import Definition, Hints, Tools

REFRESH_SECONDS = 600
RETRY_SECONDS = 30
CONNECT_SECONDS = 20
CALL_SECONDS = 120
"""Without the time that the owner takes to answer a question."""
LONGEST_CALL = QUESTIONS_PER_CALL * (ANSWER_SECONDS + CALL_SECONDS)
LARGEST_ANSWER = 20 * 1024 * 1024
"""In bytes. The library's own limit is 1 MiB, which a picture passes easily."""

log = logging.getLogger(__name__)

type ShowProgress = Callable[[str, float, float | None, str | None], None]
"""Given the call, how far it is, out of how much, and what the server says about it."""


def show_nothing(call_id: str, done: float, total: float | None, message: str | None) -> None:
    pass


@dataclass(frozen=True)
class Server:
    name: str
    """Letters, digits and hyphens, so the tool names shown to the model can't be confused."""
    trusted: bool
    """Whether to believe what it says about its tools the first time they are seen."""
    connect: Callable[[], ClientTransport]
    url: str | None = None
    """Where it is, for a server the owner added. Built-in servers have none."""
    auth: UserAuth | None = None
    has_token: bool = False
    enabled: bool = True
    about: str = ""
    """What a built-in server is for."""

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[a-z0-9-]{1,20}", self.name):
            raise ValueError(f"{self.name!r} can't be a server's name")

    def model_name(self, tool: str) -> str:
        return f"{self.name}_{re.sub(r'[^A-Za-z0-9_-]', '_', tool)}"[:64]

    def session(self, asks: ElicitationHandler[Any, Any] | None = None) -> MCPToolset[None]:
        """The server may ask the owner questions only if there is something to pass them on."""
        return MCPToolset(
            self.connect(),
            id=self.name,
            cache_tools=False,
            tool_error_behavior="failed",
            init_timeout=CONNECT_SECONDS,
            read_timeout=CALL_SECONDS,
            elicitation_handler=asks,
        )


def notes(folder: Path) -> Server:
    """The built-in test server."""
    about = (
        "The built-in test server. All its tools work on the same made-up notes, and are there to "
        "try out reading, changing, deleting, pictures, progress and questions."
    )

    def connect() -> ClientTransport:
        # The server gets only these and a few harmless variables such as PATH, never the app's own.
        env = {"PYTHONPATH": str(Path(__file__).parent.parent), "PYTHONDONTWRITEBYTECODE": "1"}
        arguments = ["-m", "personal_assistant.notes_server", str(folder / "test-notes.json")]
        return StdioTransport(sys.executable, arguments, env=env, keep_alive=False)

    return Server("notes", trusted=True, connect=connect, about=about)


def web(
    name: str,
    url: str,
    auth: UserAuth,
    *,
    trusted: bool,
    token: str | None = None,
    enabled: bool = True,
) -> Server:
    """With a token, the owner never signs in."""

    def connect() -> ClientTransport:
        if token is None:
            return StreamableHttpTransport(url, auth=auth, max_sse_event_size=LARGEST_ANSWER)
        headers = {"Authorization": f"Bearer {token}"}
        return StreamableHttpTransport(url, headers=headers, max_sse_event_size=LARGEST_ANSWER)

    signs_in = auth if token is None else None
    return Server(name, trusted, connect, url, signs_in, token is not None, enabled)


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
        self, servers: Iterable[Server], tools: Tools, approvals: Approvals, locks: LockFile
    ) -> None:
        self.servers = {server.name: server for server in servers}
        self.tools = tools
        self.approvals = approvals
        self.locks = locks
        self.questions = Questions()
        self.offered: dict[str, list[Definition]] = {}
        """What each server offered when last asked. A server that never answered isn't here."""
        self.failing: set[str] = set()
        """The servers that didn't answer when last asked."""
        self.locked: dict[str, AuthorizationRequiredError] = {}
        """Those among them that want the owner to sign in."""

    def ready(self) -> set[str]:
        """The servers whose tools can be used now."""
        return set(self.offered) - self.failing

    def add(self, server: Server) -> None:
        self.servers[server.name] = server

    def remove(self, name: str) -> None:
        """Forget the server, its tools and any approvals that wait for them."""
        self.forget_answers(name)
        del self.servers[name]
        self.tools.forget(name)

    def switch(self, server: Server, on: bool) -> Server:
        """Off, it has no tools and is never contacted, but their settings are kept."""
        self.forget_answers(server.name)
        # A call that is under way holds the old one, and stops when it sees that.
        self.servers[server.name] = switched = replace(server, enabled=on)
        return switched

    def forget_answers(self, name: str) -> None:
        self.offered.pop(name, None)
        self.failing.discard(name)
        self.locked.pop(name, None)
        self.approvals.forget_server(name)

    async def ask(self, server: Server, session: MCPToolset[None]) -> dict[str, Definition]:
        found = [definition_of(tool) for tool in await session.list_tools()]
        if self.servers.get(server.name) is not server:
            raise ToolFailed("The owner removed this server or turned it off, so nothing was done.")
        self.tools.learn(server.name, found, trusted=server.trusted)
        self.offered[server.name] = found
        return {definition.name: definition for definition in found}

    async def check(self, server: Server) -> bool:
        """Ask one server for its tools. Whether it answered."""
        if not server.enabled:
            return True
        try:
            async with server.session() as session:
                await self.ask(server, session)
        except Exception as error:
            log.warning("%s didn't answer: %s", server.name, type(error).__name__)
            self.failed(server, error)
            return False
        self.failing.discard(server.name)
        self.locked.pop(server.name, None)
        return True

    def failed(self, server: Server, error: Exception) -> bool:
        """Remember that it failed. Whether the owner has to sign in."""
        needed = sign_in_needed(error)
        if self.servers.get(server.name) is server:
            self.failing.add(server.name)
            if needed:
                self.locked[server.name] = needed
            else:
                self.locked.pop(server.name, None)
        return needed is not None

    async def refresh(self) -> bool:
        """Ask every server for its tools. Whether they all answered."""
        return all(await asyncio.gather(*map(self.check, list(self.servers.values()))))

    async def keep_fresh(self) -> None:
        while True:
            await self.refresh()
            for _ in range(int(REFRESH_SECONDS / RETRY_SECONDS)):
                await asyncio.sleep(RETRY_SECONDS)
                again = [server for name, server in self.servers.items() if name in self.failing]
                await asyncio.gather(*map(self.check, again))

    def toolsets(
        self,
        *,
        sees_images: bool = True,
        show: ShowProgress = show_nothing,
        show_question: ShowQuestion = show_no_question,
    ) -> list[AbstractToolset[None]]:
        """For one reply. A server that hasn't answered yet has no tools."""
        return [
            GuardedTools(self, server, sees_images, show, show_question)
            for server in self.servers.values()
            if server.name in self.offered
        ]


class CallLimit:
    """How long a call may take. The clock stops while the owner thinks about a question."""

    def __init__(self) -> None:
        self.timeout = asyncio.timeout(CALL_SECONDS)
        self.open = 0

    @contextmanager
    def paused(self) -> Generator[None]:
        self.open += 1
        self.timeout.reschedule(None)
        try:
            yield
        finally:
            self.open -= 1
            # The call can have ended meanwhile, and then there is nothing left to limit.
            if not self.open:
                with suppress(RuntimeError):
                    self.timeout.reschedule(asyncio.get_running_loop().time() + CALL_SECONDS)


class GuardedTools(AbstractToolset[None]):
    """One server's tools. Every call is decided here, just before it would run."""

    def __init__(
        self,
        connectors: Connectors,
        server: Server,
        sees_images: bool,
        show: ShowProgress,
        show_question: ShowQuestion,
    ) -> None:
        self.connectors = connectors
        self.server = server
        self.sees_images = sees_images
        self.show = show
        self.show_question = show_question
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
        limit = CallLimit()
        asked = 0

        async def pass_on(
            _message: str, _type: object, question: ElicitRequestParams, _context: object
        ) -> ElicitResult:
            nonlocal asked
            asked += 1
            if not reached or asked > QUESTIONS_PER_CALL:
                return ElicitResult(action="cancel")
            mine = question_from(self.server.name, ctx.tool_call_id or "", question)
            with limit.paused():
                return await self.connectors.questions.ask(mine, self.show_question)

        try:
            async with self.server.session(pass_on) as session:
                # The tool as it is now, which may not be what the model or the owner saw.
                offered = await self.connectors.ask(self.server, session)
                if wanted not in offered:
                    raise ToolFailed("This tool no longer exists, so nothing was done.")
                self.permit(offered[wanted], tool_args, ctx)
                reached = True

                async def report(progress: float, total: float | None, message: str | None) -> None:
                    self.show(ctx.tool_call_id or "", progress, total, message)

                async with limit.timeout:
                    result = await session.client.call_tool(
                        wanted,
                        tool_args,
                        progress_handler=report,
                        raise_on_error=False,
                        timeout=LONGEST_CALL,
                    )
                if result.is_error:
                    raise ToolFailed(error_of(result))
                return await run_sync(partial(content_of, result, sees_images=self.sees_images))
        except ApprovalRequired, ToolFailed:
            raise
        except MCPError as error:
            # The server understood the call and refused it.
            raise ToolFailed(str(error)) from None
        except Exception as error:
            log.warning("%s/%s failed: %s", self.server.name, wanted, type(error).__name__)
            if self.connectors.failed(self.server, error):
                raise ToolFailed(
                    "The owner has to sign in to this server first, under Settings and "
                    "MCP connectors. Nothing was done."
                ) from None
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
