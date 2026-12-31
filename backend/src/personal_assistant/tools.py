"""What the app knows about each tool, and the setting the owner gave it."""

import hashlib
import json
from collections.abc import Iterable
from typing import Any

from pydantic import BaseModel, ConfigDict
from sqlalchemy import delete, select, update

from personal_assistant.database import Database, put
from personal_assistant.permissions import Setting
from personal_assistant.tables import tools


class Hints(BaseModel):
    """What the server says about its own tool. None means it didn't say."""

    read_only: bool | None = None
    destructive: bool | None = None
    open_world: bool | None = None


class Definition(BaseModel):
    """Everything the model or the owner is told about a tool."""

    model_config = ConfigDict(frozen=True)
    name: str
    title: str | None = None
    description: str = ""
    parameters: dict[str, Any] = {}
    returns: dict[str, Any] | None = None
    hints: Hints = Hints()

    @property
    def fingerprint(self) -> str:
        text = json.dumps(self.model_dump(mode="json"), sort_keys=True)
        return hashlib.sha256(text.encode()).hexdigest()


class Tool(BaseModel):
    server: str
    definition: Definition
    fingerprint: str
    setting: Setting
    reviewed: bool


class Choice(BaseModel):
    """A new setting for the tool as the owner saw it."""

    server: str
    name: str
    setting: Setting
    fingerprint: str
    was: Setting


class SettingChanged(Exception):
    """The tool or its setting isn't what the owner was looking at."""


def first_setting(hints: Hints, *, trusted: bool) -> tuple[Setting, bool]:
    """The setting for a tool nobody has looked at, and whether that counts as reviewed."""
    if trusted and hints.read_only:
        return "always_allow", True
    # MCP says a tool that makes changes is destructive unless it says otherwise.
    if hints.destructive or (hints.read_only is False and hints.destructive is None):
        return "always_ask", trusted
    # It may send something out, or spend.
    if hints.read_only is False and hints.open_world:
        return "always_ask", trusted
    said = hints.read_only is not None or hints.destructive is not None
    return "needs_approval", trusted and said


class Tools:
    def __init__(self, database: Database) -> None:
        self.database = database

    def learn(self, server: str, definitions: Iterable[Definition], *, trusted: bool) -> None:
        """Record what a server offers now. Anything new or different needs a new review."""
        known = {tool.definition.name: tool for tool in self.all() if tool.server == server}
        with self.database.connect() as connection:
            for definition in definitions:
                tool = known.get(definition.name)
                if tool and tool.fingerprint == definition.fingerprint:
                    continue
                setting, reviewed = first_setting(definition.hints, trusted=trusted)
                if known:
                    reviewed = False
                if tool and tool.setting in ("always_ask", "blocked"):
                    setting = tool.setting
                if setting == "always_allow" and not reviewed:
                    setting = "needs_approval"
                put(
                    connection,
                    tools,
                    server=server,
                    name=definition.name,
                    fingerprint=definition.fingerprint,
                    definition=definition.model_dump_json(),
                    setting=setting,
                    reviewed=reviewed,
                )

    def all(self) -> list[Tool]:
        with self.database.connect() as connection:
            columns = tools.c.server, tools.c.definition, tools.c.fingerprint
            query = select(*columns, tools.c.setting, tools.c.reviewed)
            rows = connection.execute(query.order_by(tools.c.server, tools.c.name)).all()
        return [
            Tool(
                server=server,
                definition=Definition.model_validate_json(definition),
                fingerprint=fingerprint,
                setting=setting,
                reviewed=reviewed,
            )
            for server, definition, fingerprint, setting, reviewed in rows
        ]

    def get(self, server: str, name: str) -> Tool | None:
        found = (t for t in self.all() if t.server == server and t.definition.name == name)
        return next(found, None)

    def forget(self, server: str) -> None:
        with self.database.connect() as connection:
            connection.execute(delete(tools).where(tools.c.server == server))

    def choose(
        self, server: str, name: str, setting: Setting, *, fingerprint: str, was: Setting
    ) -> None:
        """The owner's choice, which also reviews the tool, as long as it is still the same."""
        choice = Choice(server=server, name=name, setting=setting, fingerprint=fingerprint, was=was)
        self.choose_all([choice])

    def choose_all(self, choices: Iterable[Choice]) -> None:
        """All of them, or none if one is no longer the same."""
        with self.database.connect() as connection:
            for choice in choices:
                changed = connection.execute(
                    update(tools)
                    .where(
                        tools.c.server == choice.server,
                        tools.c.name == choice.name,
                        tools.c.fingerprint == choice.fingerprint,
                        tools.c.setting == choice.was,
                    )
                    .values(setting=choice.setting, reviewed=True)
                ).rowcount
                if not changed:
                    raise SettingChanged
