"""Choices the owner made in the app, by name."""

from personal_assistant.database import Database


class Preferences:
    def __init__(self, database: Database) -> None:
        self.database = database

    def get(self, name: str) -> str:
        """Empty if it was never set."""
        with self.database.connect() as connection:
            query = "SELECT value FROM preferences WHERE name = ?"
            row = connection.execute(query, (name,)).fetchone()
        return row[0] if row else ""

    def set(self, name: str, value: str) -> None:
        with self.database.connect() as connection:
            connection.execute("INSERT OR REPLACE INTO preferences VALUES (?, ?)", (name, value))
