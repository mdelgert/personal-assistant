"""The tables as 0001 to 0010 left them, for a new database. An older one is only marked."""

from alembic import op
from sqlalchemy import Boolean, CheckConstraint, Column, Double, Text, false, true

revision = "0010"
down_revision = None


def upgrade() -> None:
    op.create_table(
        "sessions",
        Column("token_hash", Text, primary_key=True),
        Column("credential", Text, nullable=False),
        Column("expires_at", Double, nullable=False),
        sqlite_strict=True,
    )
    op.create_table(
        "feedback",
        Column("chat_id", Text, primary_key=True),
        Column("reply_id", Text, primary_key=True),
        Column("rating", Text, nullable=False),
        Column("created_at", Double, nullable=False),
        CheckConstraint("rating IN ('positive', 'negative')"),
        sqlite_strict=True,
    )
    op.create_table(
        "tools",
        Column("server", Text, primary_key=True),
        Column("name", Text, primary_key=True),
        Column("fingerprint", Text, nullable=False),
        Column("definition", Text, nullable=False),
        Column("setting", Text, nullable=False),
        Column("reviewed", Boolean(create_constraint=True), nullable=False),
        CheckConstraint("setting IN ('always_allow', 'needs_approval', 'always_ask', 'blocked')"),
        sqlite_strict=True,
    )
    op.create_table(
        "approvals",
        Column("chat_id", Text, primary_key=True),
        Column("call_id", Text, primary_key=True),
        Column("server", Text, nullable=False),
        Column("tool", Text, nullable=False),
        Column("fingerprint", Text, nullable=False),
        Column("arguments", Text, nullable=False),
        Column("offer_always", Boolean(create_constraint=True), nullable=False),
        Column("expires_at", Double, nullable=False),
        Column("used", Boolean(create_constraint=True), nullable=False, server_default=false()),
        sqlite_strict=True,
    )
    op.create_table(
        "servers",
        Column("name", Text, primary_key=True),
        Column("url", Text, nullable=False),
        Column("trusted", Boolean(create_constraint=True), nullable=False),
        Column("token", Text, nullable=False, server_default=""),
        Column("enabled", Boolean(create_constraint=True), nullable=False, server_default=true()),
        sqlite_strict=True,
    )
    op.create_table(
        "built_in_servers",
        Column("name", Text, primary_key=True),
        Column("state", Text, nullable=False),
        CheckConstraint("state IN ('off', 'removed')"),
        sqlite_strict=True,
    )
    op.create_table(
        "providers",
        Column("name", Text, primary_key=True),
        Column("kind", Text, nullable=False),
        Column("url", Text, nullable=False),
        Column("key", Text, nullable=False),
        Column("models", Text, nullable=False),
        CheckConstraint("kind IN ('openai', 'anthropic', 'openrouter', 'ollama', 'compatible')"),
        sqlite_strict=True,
    )
    op.create_table(
        "provider_notes",
        Column("name", Text, primary_key=True),
        Column("note", Text, primary_key=True),
        CheckConstraint("note IN ('own', 'new', 'off')"),
        sqlite_strict=True,
    )
    op.create_table(
        "preferences",
        Column("name", Text, primary_key=True),
        Column("value", Text, nullable=False),
        sqlite_strict=True,
    )
    # The Ollama on this computer is there from the start.
    op.execute(
        "INSERT INTO providers (name, kind, url, key, models)"
        " VALUES ('ollama', 'ollama', 'http://127.0.0.1:11434/v1', '', '[]')"
    )
    op.execute(
        "INSERT INTO provider_notes (name, note) VALUES ('ollama', 'own'), ('ollama', 'new')"
    )
    if op.get_bind().dialect.name == "sqlite":
        # So that a version of the app from before Alembic leaves these tables alone.
        op.execute("PRAGMA user_version = 10")
