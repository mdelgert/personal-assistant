"""An MCP server behind a small OAuth service, for tests. It approves every sign-in at once.

python -m tests.oauth_server PORT
"""

import base64
import hashlib
import secrets
import socket
import sys
import threading
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass
from urllib.parse import urlencode

import uvicorn
from mcp.server import MCPServer
from mcp.types import ToolAnnotations
from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send


@dataclass
class WebServer:
    url: str


@contextmanager
def running(make: Callable[[str], ASGIApp]) -> Generator[WebServer]:
    """The app at a real address on this computer. `make` is given the address."""
    with socket.create_server(("127.0.0.1", 0)) as listener:
        url = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(make(url), log_config=None))
        thread = threading.Thread(target=server.run, args=([listener],))
        thread.start()
        try:
            yield WebServer(url)
        finally:
            server.should_exit = True
            thread.join()


class OAuthServer:
    def __init__(self, base: str) -> None:
        self.base = base
        self.codes: dict[str, tuple[str, str]] = {}
        self.access: set[str] = set()
        self.refresh: set[str] = set()
        self.registration = True
        self.denies = False
        self.refreshed = 0
        server = MCPServer("account", log_level="ERROR")

        @server.tool(title="Who am I", annotations=ToolAnnotations(read_only_hint=True))
        def who_am_i() -> str:  # pyright: ignore[reportUnusedFunction]
            """Say who is signed in."""
            return "You are the test user."

        self.mcp = server.streamable_http_app()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and (answer := await self.answer(Request(scope, receive))):
            return await answer(scope, receive, send)
        await self.mcp(scope, receive, send)

    async def answer(self, request: Request) -> Response | None:
        path = request.url.path
        if path.startswith("/.well-known/oauth-protected-resource"):
            servers = {"resource": f"{self.base}/mcp", "authorization_servers": [self.base]}
            return JSONResponse(servers)
        if path == "/.well-known/oauth-authorization-server":
            return JSONResponse(self.metadata())
        if path == "/register":
            body = {**await request.json(), "token_endpoint_auth_method": "none"}
            return JSONResponse({**body, "client_id": "test-client"}, 201)
        if path == "/authorize":
            return self.authorize(request)
        if path == "/token":
            return await self.token(request)
        if path == "/revoke":
            # Like real services, it ends the whole sign-in with the refresh token.
            if str((await request.form())["token"]) in self.refresh:
                self.access.clear()
                self.refresh.clear()
            return Response()
        if request.headers.get("authorization", "").removeprefix("Bearer ") in self.access:
            return None
        where = f"{self.base}/.well-known/oauth-protected-resource/mcp"
        hint = {"www-authenticate": f'Bearer resource_metadata="{where}"'}
        return JSONResponse({"error": "invalid_token"}, 401, headers=hint)

    def metadata(self) -> dict[str, object]:
        metadata: dict[str, object] = {
            "issuer": self.base,
            "authorization_endpoint": f"{self.base}/authorize",
            "token_endpoint": f"{self.base}/token",
            "revocation_endpoint": f"{self.base}/revoke",
            "response_types_supported": ["code"],
            "code_challenge_methods_supported": ["S256"],
            "grant_types_supported": ["authorization_code", "refresh_token"],
            "token_endpoint_auth_methods_supported": ["none"],
            "authorization_response_iss_parameter_supported": True,
        }
        if self.registration:
            metadata["registration_endpoint"] = f"{self.base}/register"
        return metadata

    def authorize(self, request: Request) -> Response:
        query = request.query_params
        back = {"state": query["state"], "iss": self.base}
        if self.denies:
            back["error"] = "access_denied"
        else:
            back["code"] = secrets.token_urlsafe(16)
            self.codes[back["code"]] = (query["code_challenge"], query["redirect_uri"])
        return RedirectResponse(f"{query['redirect_uri']}?{urlencode(back)}", 302)

    async def token(self, request: Request) -> Response:
        form = await request.form()
        if form["grant_type"] == "refresh_token":
            valid = str(form["refresh_token"]) in self.refresh
            self.refresh.discard(str(form["refresh_token"]))
            self.refreshed += valid
        else:
            digest = hashlib.sha256(str(form["code_verifier"]).encode()).digest()
            challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
            # The same browser, and exactly the address the approval was for.
            valid = self.codes.pop(str(form["code"]), None) == (challenge, form["redirect_uri"])
        if not valid:
            return JSONResponse({"error": "invalid_grant"}, 400)
        access, refresh = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
        self.access.add(access)
        self.refresh.add(refresh)
        return JSONResponse(
            {
                "access_token": access,
                "refresh_token": refresh,
                "token_type": "Bearer",
                "expires_in": 3600,
            }
        )


if __name__ == "__main__":
    port = int(sys.argv[1])
    uvicorn.run(OAuthServer(f"http://127.0.0.1:{port}"), port=port, log_level="warning")
