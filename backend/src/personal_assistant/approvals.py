"""What the owner was asked to allow. An approval covers one exact call, once, for a while."""

import json
import time
from typing import Any

from pydantic import BaseModel

from personal_assistant.database import Database

APPROVAL_SECONDS = 60 * 60


class Approval(BaseModel):
    """One question that is still open."""

    call_id: str
    server: str
    tool: str
    fingerprint: str
    offer_always: bool
    expires_at: float


class Call(BaseModel):
    """One exact tool call."""

    chat_id: str
    call_id: str
    server: str
    tool: str
    fingerprint: str
    arguments: dict[str, Any]

    @property
    def key(self) -> tuple[str, ...]:
        arguments = json.dumps(self.arguments, sort_keys=True)
        ids = (self.chat_id, self.call_id)
        return (*ids, self.server, self.tool, self.fingerprint, arguments)


class Approvals:
    def __init__(self, database: Database) -> None:
        self.database = database

    def ask(self, call: Call, *, offer_always: bool) -> None:
        with self.database.connect() as connection:
            connection.execute(
                "INSERT OR REPLACE INTO approvals VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (*call.key, offer_always, time.time() + APPROVAL_SECONDS),
            )

    def use(self, call: Call) -> bool:
        """Whether the owner was asked about exactly this call, not long ago. Works once."""
        with self.database.connect() as connection:
            used = connection.execute(
                "UPDATE approvals SET used = 1 WHERE chat_id = ? AND call_id = ? AND server = ?"
                " AND tool = ? AND fingerprint = ? AND arguments = ? AND used = 0"
                " AND expires_at > ?",
                (*call.key, time.time()),
            )
            return used.rowcount == 1

    def waiting(self, chat_id: str) -> list[Approval]:
        with self.database.connect() as connection:
            rows = connection.execute(
                "SELECT call_id, server, tool, fingerprint, offer_always, expires_at"
                " FROM approvals WHERE chat_id = ? AND used = 0 AND expires_at > ?",
                (chat_id, time.time()),
            ).fetchall()
        return [
            Approval(
                call_id=call_id,
                server=server,
                tool=tool,
                fingerprint=fingerprint,
                offer_always=offer_always,
                expires_at=expires_at,
            )
            for call_id, server, tool, fingerprint, offer_always, expires_at in rows
        ]

    def forget_server(self, server: str) -> None:
        with self.database.connect() as connection:
            connection.execute("DELETE FROM approvals WHERE server = ?", (server,))

    def forget(self, chat_id: str) -> None:
        with self.database.connect() as connection:
            connection.execute("DELETE FROM approvals WHERE chat_id = ?", (chat_id,))
