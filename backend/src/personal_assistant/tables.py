"""The app's own tables, as they are now. A change here also needs a numbered migration.

Chats aren't here: Pydantic AI's Harness makes its own tables for them.
"""

from typing import Any

from sqlalchemy import Boolean, CheckConstraint, Column, Double, MetaData, Table, Text, false, true
from sqlalchemy.ext.compiler import compiles

metadata = MetaData()
FLAG = Boolean(create_constraint=True)


# SQLite's strict tables have no other names for these two.
@compiles(Boolean, "sqlite")
def _boolean(*_: Any, **__: Any) -> str:  # pyright: ignore[reportUnusedFunction]
    return "INTEGER"


@compiles(Double, "sqlite")
def _double(*_: Any, **__: Any) -> str:  # pyright: ignore[reportUnusedFunction]
    return "REAL"


sessions = Table(
    "sessions",
    metadata,
    Column("token_hash", Text, primary_key=True),
    Column("credential", Text, nullable=False),
    Column("expires_at", Double, nullable=False),
    sqlite_strict=True,
)
feedback = Table(
    "feedback",
    metadata,
    Column("chat_id", Text, primary_key=True),
    Column("reply_id", Text, primary_key=True),
    Column("rating", Text, nullable=False),
    Column("created_at", Double, nullable=False),
    CheckConstraint("rating IN ('positive', 'negative')"),
    sqlite_strict=True,
)
tools = Table(
    "tools",
    metadata,
    Column("server", Text, primary_key=True),
    Column("name", Text, primary_key=True),
    Column("fingerprint", Text, nullable=False),
    Column("definition", Text, nullable=False),
    Column("setting", Text, nullable=False),
    Column("reviewed", FLAG, nullable=False),
    CheckConstraint("setting IN ('always_allow', 'needs_approval', 'always_ask', 'blocked')"),
    sqlite_strict=True,
)
approvals = Table(
    "approvals",
    metadata,
    Column("chat_id", Text, primary_key=True),
    Column("call_id", Text, primary_key=True),
    Column("server", Text, nullable=False),
    Column("tool", Text, nullable=False),
    Column("fingerprint", Text, nullable=False),
    Column("arguments", Text, nullable=False),
    Column("offer_always", FLAG, nullable=False),
    Column("expires_at", Double, nullable=False),
    Column("used", FLAG, nullable=False, server_default=false()),
    sqlite_strict=True,
)
servers = Table(
    "servers",
    metadata,
    Column("name", Text, primary_key=True),
    Column("url", Text, nullable=False),
    Column("trusted", FLAG, nullable=False),
    Column("token", Text, nullable=False, server_default=""),
    Column("enabled", FLAG, nullable=False, server_default=true()),
    sqlite_strict=True,
)
# Only those the owner turned off or removed.
built_in_servers = Table(
    "built_in_servers",
    metadata,
    Column("name", Text, primary_key=True),
    Column("state", Text, nullable=False),
    CheckConstraint("state IN ('off', 'removed')"),
    sqlite_strict=True,
)
providers = Table(
    "providers",
    metadata,
    Column("name", Text, primary_key=True),
    Column("kind", Text, nullable=False),
    Column("url", Text, nullable=False),
    Column("key", Text, nullable=False),
    Column("models", Text, nullable=False),
    CheckConstraint("kind IN ('openai', 'anthropic', 'openrouter', 'ollama', 'compatible')"),
    sqlite_strict=True,
)
# own: its address is the server's setting, PA_OLLAMA_URL, whatever the table says.
# new: nothing was chosen yet. Once Ollama answers, all it has is chosen.
# off: its models are not offered.
provider_notes = Table(
    "provider_notes",
    metadata,
    Column("name", Text, primary_key=True),
    Column("note", Text, primary_key=True),
    CheckConstraint("note IN ('own', 'new', 'off')"),
    sqlite_strict=True,
)
preferences = Table(
    "preferences",
    metadata,
    Column("name", Text, primary_key=True),
    Column("value", Text, nullable=False),
    sqlite_strict=True,
)
