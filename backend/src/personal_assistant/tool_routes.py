"""Routes for the tools, their settings and the approvals that are waiting."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from personal_assistant.approvals import Approval
from personal_assistant.connectors import Connectors
from personal_assistant.permissions import Lock, Setting
from personal_assistant.tools import Hints, SettingChanged


class ToolInfo(BaseModel):
    server: str
    name: str
    model_name: str
    title: str
    description: str
    hints: Hints
    setting: Setting
    reviewed: bool
    lock: Lock | None
    fingerprint: str


class ToolChoice(BaseModel):
    server: str
    name: str
    setting: Setting
    fingerprint: str
    was: Setting


def tool_routes(connectors: Connectors) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/tools")
    def list_tools() -> list[ToolInfo]:  # pyright: ignore[reportUnusedFunction]
        """Those the servers offer now."""
        servers = {server.name: server for server in connectors.servers}
        return [
            ToolInfo(
                server=tool.server,
                name=tool.definition.name,
                model_name=servers[tool.server].model_name(tool.definition.name),
                title=tool.definition.title or tool.definition.name,
                description=tool.definition.description,
                hints=tool.definition.hints,
                setting=tool.setting,
                reviewed=tool.reviewed,
                lock=connectors.locks.lock(tool.server, tool.definition.name),
                fingerprint=tool.fingerprint,
            )
            for tool in connectors.tools.all()
            if tool.server in servers and tool.definition in connectors.offered.get(tool.server, [])
        ]

    @router.put("/tools", status_code=204)
    def choose(choice: ToolChoice) -> None:  # pyright: ignore[reportUnusedFunction]
        try:
            connectors.tools.choose(
                choice.server,
                choice.name,
                choice.setting,
                fingerprint=choice.fingerprint,
                was=choice.was,
            )
        except SettingChanged:
            raise HTTPException(409, "This tool changed. Reload the page and look again") from None

    @router.get("/chats/{chat_id}/approvals")
    def waiting(chat_id: str) -> list[Approval]:  # pyright: ignore[reportUnusedFunction]
        return connectors.approvals.waiting(chat_id)

    return router
