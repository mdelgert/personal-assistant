"""The built-in clock. A tool, because the time in the instructions would slow down every reply."""

import re
from datetime import UTC, datetime, timedelta, timezone
from typing import Any, cast

from fastmcp.client.transports import FastMCPTransport
from mcp.server import MCPServer
from mcp.types import ToolAnnotations

from personal_assistant.connectors import Server

DAY = 24 * 60


class Clock:
    """Runs in a container that doesn't know where the owner is, so the page says so."""

    def __init__(self) -> None:
        self.zone = UTC
        self.server = MCPServer("clock", log_level="ERROR")
        annotations = ToolAnnotations(
            read_only_hint=True, destructive_hint=False, open_world_hint=False
        )
        self.server.tool(title="Tell the time", annotations=annotations)(self.get_time)

    def get_time(self) -> str:
        """Get the current date, weekday and time where the user is."""
        now = datetime.now(UTC).astimezone(self.zone)
        return f"{now:%A, %B} {now.day}, {now.year}, {now:%H:%M} ({self.zone.tzname(now)})"

    def set_zone(self, sent: object) -> None:
        """`sent` is for example {"name": "Europe/Paris", "minutes": 60}. The rest is ignored."""
        given = cast(dict[str, Any], sent) if isinstance(sent, dict) else {}
        name, minutes = given.get("name"), given.get("minutes")
        if type(minutes) is not int or not -DAY < minutes < DAY:
            return
        # The model reads the name, so it can't be just any text.
        if isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_+/-]{1,64}", name):
            self.zone = timezone(timedelta(minutes=minutes), name)

    def connector(self) -> Server:
        about = "Built in. It tells the assistant the date and time where you are."
        return Server(
            "clock", trusted=True, connect=lambda: FastMCPTransport(self.server), about=about
        )
