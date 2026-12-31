"""Sign-in for the one owner: a password hash in the environment, sessions in app.db."""

import hashlib
import hmac
import secrets
import sys
import time
from collections.abc import Callable
from getpass import getpass
from threading import Lock

from sqlalchemy import delete, insert, select

from personal_assistant.database import Database
from personal_assistant.tables import sessions

SESSION_SECONDS = 30 * 24 * 3600
FREE_ATTEMPTS = 5
WAIT_SECONDS = 30
MIN_PASSWORD_LENGTH = 12


class TooManyAttempts(Exception):
    pass


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(
        password.encode(), salt=salt, n=2**15, r=8, p=3, maxmem=64 * 1024 * 1024, dklen=32
    )


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    # No "$": Compose would try to expand it in an env file.
    return f"scrypt:{salt.hex()}:{_scrypt(password, salt).hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt, expected = stored.split(":")
        matches = hmac.compare_digest(
            _scrypt(password, bytes.fromhex(salt)), bytes.fromhex(expected)
        )
    except ValueError:
        return False
    return scheme == "scrypt" and matches


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class Auth:
    def __init__(
        self, database: Database, password_hash: str, clock: Callable[[], float] = time.time
    ) -> None:
        self._database = database
        self._password_hash = password_hash
        # Stored with each session, so changing the password ends them all.
        self._credential = _sha256(password_hash)
        self._clock = clock
        self._lock = Lock()
        self._failures = 0
        self._blocked_until = 0.0

    @property
    def configured(self) -> bool:
        return bool(self._password_hash)

    def sign_in(self, password: str) -> str | None:
        """A new session token, or None for a wrong password."""
        # One attempt at a time, so parallel guesses can't get around the wait.
        with self._lock:
            now = self._clock()
            if now < self._blocked_until:
                raise TooManyAttempts
            if not self.configured or not verify_password(password, self._password_hash):
                self._failures += 1
                if self._failures >= FREE_ATTEMPTS:
                    self._blocked_until = now + WAIT_SECONDS
                return None
            self._failures = 0
        token = secrets.token_urlsafe(32)
        with self._database.connect() as connection:
            connection.execute(delete(sessions).where(sessions.c.expires_at <= now))
            connection.execute(
                insert(sessions).values(
                    token_hash=_sha256(token),
                    credential=self._credential,
                    expires_at=now + SESSION_SECONDS,
                )
            )
        return token

    def is_signed_in(self, token: str | None) -> bool:
        if not token or not self.configured:
            return False
        with self._database.connect() as connection:
            query = select(sessions.c.token_hash).where(
                sessions.c.token_hash == _sha256(token),
                sessions.c.credential == self._credential,
                sessions.c.expires_at > self._clock(),
            )
            return connection.execute(query).first() is not None

    def sign_out(self, token: str) -> None:
        with self._database.connect() as connection:
            connection.execute(delete(sessions).where(sessions.c.token_hash == _sha256(token)))


if __name__ == "__main__":
    # A script can send the password as one line. The owner may insist on a short one.
    from_script = not sys.stdin.isatty()
    shortest = 1 if "--any-length" in sys.argv[1:] else MIN_PASSWORD_LENGTH
    chosen = sys.stdin.readline().rstrip("\r\n") if from_script else getpass("New password: ")
    if len(chosen) < shortest:
        raise SystemExit(f"Use at least {shortest} characters.")
    if not from_script and chosen != getpass("Again: "):
        raise SystemExit("The two passwords differ.")
    print(f"PA_PASSWORD_HASH={hash_password(chosen)}")
