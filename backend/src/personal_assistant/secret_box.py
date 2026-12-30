"""Encrypts keys and tokens before they go into the database.

The key for that is in a file and in no database, so it is in no backup.
"""

from base64 import urlsafe_b64encode
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from personal_assistant.server_sign_in import key_in


class SecretBox:
    def __init__(self, data_dir: Path) -> None:
        secret = bytes.fromhex(key_in(data_dir / "provider-keys.key"))
        self.box = Fernet(urlsafe_b64encode(secret))

    def close(self, secret: str) -> str:
        return self.box.encrypt(secret.encode()).decode() if secret else ""

    def open(self, closed: str) -> str:
        try:
            return self.box.decrypt(closed).decode() if closed else ""
        except InvalidToken:
            # The database came from a backup, which never has the key. The service will refuse.
            return ""
