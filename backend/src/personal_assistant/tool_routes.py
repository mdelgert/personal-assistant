"""Routes for the tools, their settings and the approvals that are waiting."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from personal_assistant.approvals import Approval
from personal_assistant.connectors import Connectors
from personal_assistant.permissions import Lock, Setting
from personal_assistant.tools import Choice, Hints, SettingChanged, first_setting


class ToolInfo(BaseModel):
    server: str
    name: str
    model_name: str
    title: str
    description: str
    hints: Hints
    read_only: bool
    """A server the owner trusts says so. Anything else may write or delete."""
    setting: Setting
    reviewed: bool
    lock: Lock | None
    fingerprint: str


def tool_routes(connectors: Connectors) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/tools")
    def list_tools() -> list[ToolInfo]:  # pyright: ignore[reportUnusedFunction]
        """Those the servers offer now."""
        servers = connectors.servers
        return [
            ToolInfo(
                server=tool.server,
                name=tool.definition.name,
                model_name=servers[tool.server].model_name(tool.definition.name),
                title=tool.definition.title or tool.definition.name,
                description=tool.definition.description,
                hints=tool.definition.hints,
                read_only=first_setting(
                    tool.definition.hints, trusted=servers[tool.server].trusted
                )[0]
                == "always_allow",
                setting=tool.setting,
                reviewed=tool.reviewed,
                lock=connectors.locks.lock(tool.server, tool.definition.name),
                fingerprint=tool.fingerprint,
            )
            for tool in connectors.tools.all()
            if tool.server in servers and tool.definition in connectors.offered.get(tool.server, [])
        ]

    @router.put("/tools", status_code=204)
    def choose(choices: list[Choice]) -> None:  # pyright: ignore[reportUnusedFunction]
        """One tool, or a whole group at once. It only saves each tool's own setting."""
        try:
            connectors.tools.choose_all(choices)
        except SettingChanged:
            raise HTTPException(409, "A tool changed. Reload the page and look again") from None

    @router.get("/chats/{chat_id}/approvals")
    def waiting(chat_id: str) -> list[Approval]:  # pyright: ignore[reportUnusedFunction]
        return connectors.approvals.waiting(chat_id)

    return router
