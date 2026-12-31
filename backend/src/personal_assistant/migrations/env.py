"""Alembic runs this for each migration. The app starts it: see Database.migrate."""

from alembic import context

from personal_assistant.tables import metadata

context.configure(
    connection=context.config.attributes["connection"],
    target_metadata=metadata,
    # SQLite can't change most things about a table, so Alembic makes a new one and copies the rows.
    render_as_batch=True,
)
with context.begin_transaction():
    context.run_migrations()
