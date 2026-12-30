"""Signing in to MCP servers with OAuth. The MCP library does the protocol and keeps the tokens."""

import os
import secrets
from pathlib import Path

from mcp.client.oauth import (
    AuthorizationRequiredError,
    FileOAuthStore,
    OAuthApp,
    UserAuth,
)

from personal_assistant.chats import OWNER

CALLBACK = "/connected/"
"""The page a sign-in comes back to. The rest of the path names the service that did it."""


def key_in(path: Path) -> str:
    """The key for the tokens, made on first use. It is in no database, so it is in no backup."""
    try:
        file = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return path.read_text()
    with os.fdopen(file, "w") as opened:
        opened.write(secrets.token_hex(32))
    return path.read_text()


class SignIns:
    """The owner's sign-ins, each kept under the name of its server."""

    def __init__(self, data_dir: Path) -> None:
        data_dir.mkdir(parents=True, exist_ok=True)
        store = FileOAuthStore(
            data_dir / "server-sign-ins", encryption_key=key_in(data_dir / "server-sign-ins.key")
        )
        self.app = OAuthApp("Personal assistant", store=store)

    def auth(self, name: str, url: str) -> UserAuth:
        return self.app.auth(url, user_id=OWNER, account=name)

    async def start(self, needed: AuthorizationRequiredError, *, origin: str, session: str) -> str:
        """The address to send the owner's browser to."""
        assert needed.auth  # noqa: S101
        request = await needed.auth.start_authorization(
            needed.challenge,
            session_id=session,
            redirect_uri=f"{origin}{CALLBACK}{{issuer_hash}}",
        )
        return request.url

    async def finish(self, callback_url: str, *, session: str) -> str:
        """The name of the server that is now signed in."""
        done = await self.app.finish_authorization(callback_url, user_id=OWNER, session_id=session)
        assert done.account  # noqa: S101
        return done.account


def sign_in_needed(error: BaseException) -> AuthorizationRequiredError | None:
    """The request for a sign-in inside an error. The layers in between wrap it."""
    waiting: list[BaseException] = [error]
    seen: set[int] = set()
    while waiting:
        each = waiting.pop()
        if id(each) in seen:
            continue
        seen.add(id(each))
        if isinstance(each, AuthorizationRequiredError):
            return each
        if isinstance(each, BaseExceptionGroup):
            waiting.extend(each.exceptions)  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
        waiting.extend(inner for inner in (each.__cause__, each.__context__) if inner)
    return None
