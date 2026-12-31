"""What the owner was asked to allow. An approval covers one exact call, once, for a while."""

import json
import time
from typing import Any

from pydantic import BaseModel
from sqlalchemy import delete, select, update

from personal_assistant.database import Database, put
from personal_assistant.tables import approvals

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
    def saved(self) -> dict[str, str]:
        return {
            **self.model_dump(exclude={"arguments"}),
            "arguments": json.dumps(self.arguments, sort_keys=True),
        }


class Approvals:
    def __init__(self, database: Database) -> None:
        self.database = database

    def ask(self, call: Call, *, offer_always: bool) -> None:
        with self.database.connect() as connection:
            put(
                connection,
                approvals,
                **call.saved,
                offer_always=offer_always,
                expires_at=time.time() + APPROVAL_SECONDS,
                used=False,
            )

    def use(self, call: Call) -> bool:
        """Whether the owner was asked about exactly this call, not long ago. Works once."""
        with self.database.connect() as connection:
            used = connection.execute(
                update(approvals)
                .filter_by(**call.saved)
                .where(approvals.c.used.is_(False), approvals.c.expires_at > time.time())
                .values(used=True)
            )
            return used.rowcount == 1

    def waiting(self, chat_id: str) -> list[Approval]:
        with self.database.connect() as connection:
            query = select(*(approvals.c[name] for name in Approval.model_fields)).where(
                approvals.c.chat_id == chat_id,
                approvals.c.used.is_(False),
                approvals.c.expires_at > time.time(),
            )
            return [Approval(**row) for row in connection.execute(query).mappings()]

    def forget_server(self, server: str) -> None:
        with self.database.connect() as connection:
            connection.execute(delete(approvals).where(approvals.c.server == server))

    def forget(self, chat_id: str) -> None:
        with self.database.connect() as connection:
            connection.execute(delete(approvals).where(approvals.c.chat_id == chat_id))
