"""Choices the owner made in the app, by name."""

from sqlalchemy import select

from personal_assistant.database import Database, put
from personal_assistant.tables import preferences


class Preferences:
    def __init__(self, database: Database) -> None:
        self.database = database

    def get(self, name: str) -> str:
        """Empty if it was never set."""
        with self.database.connect() as connection:
            query = select(preferences.c.value).where(preferences.c.name == name)
            return connection.execute(query).scalar() or ""

    def set(self, name: str, value: str) -> None:
        with self.database.connect() as connection:
            put(connection, preferences, name=name, value=value)
