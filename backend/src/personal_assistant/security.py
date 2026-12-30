"""Checks that run before every route. New API routes need sign-in unless listed here."""

import ipaddress
from http.cookies import CookieError, SimpleCookie

from anyio.to_thread import run_sync
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from personal_assistant.auth import Auth

PUBLIC_API = {("GET", "/api/health"), ("POST", "/api/sign-in")}
HOSTS = {"localhost", "127.0.0.1"}
HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; "
        "font-src 'self'; connect-src 'self'; manifest-src 'self'; form-action 'self'; "
        "base-uri 'none'; frame-ancestors 'none'"
    ),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


def cookie_name(environment: str) -> str:
    # Browsers share cookies between ports on localhost, so each environment needs its own name.
    return f"pa_session_{environment}"


def session_token(headers: Headers, name: str) -> str | None:
    try:
        cookie = SimpleCookie(headers.get("cookie", "")).get(name)
    except CookieError:
        return None
    return cookie.value if cookie else None


def is_loopback(address: str) -> bool:
    """Whether only this computer can reach the address."""
    if address == "localhost":
        return True
    try:
        return ipaddress.ip_address(address).is_loopback
    except ValueError:
        return False


class SecurityMiddleware:
    """Plain ASGI, because wrapping responses any other way would hold back streaming."""

    def __init__(self, app: ASGIApp, auth: Auth, environment: str) -> None:
        self.app = app
        self.auth = auth
        self.cookie = cookie_name(environment)

    async def refusal(self, scope: Scope) -> tuple[int, str] | None:
        headers = Headers(scope=scope)
        host = headers.get("host", "")
        # Stops a web page whose domain was pointed at 127.0.0.1 from reaching the app.
        if host.rsplit(":", 1)[0] not in HOSTS:
            return 400, "Unknown host"
        path = scope["path"]
        # A web socket always says where it comes from, and only the app's own page may open one.
        method = "SOCKET" if scope["type"] == "websocket" else scope["method"]
        origin = headers.get("origin", "none" if method == "SOCKET" else None)
        if method not in {"GET", "HEAD"} and origin not in {None, f"http://{host}"}:
            return 403, "Requests from another site are refused"
        is_api = path == "/api" or path.startswith("/api/")
        if is_api and (method, path) not in PUBLIC_API:
            if not self.auth.configured:
                return self.refusal_without_password(scope, headers)
            token = session_token(headers, self.cookie)
            if not await run_sync(self.auth.is_signed_in, token):
                return 401, "Sign in first"
        return None

    def refusal_without_password(self, scope: Scope, headers: Headers) -> tuple[int, str] | None:
        """Everyone on this computer is the owner, but nobody else is."""
        reached_at = scope.get("server")
        if not reached_at or not is_loopback(reached_at[0]):
            return 403, "Without a password only this computer can use the app"
        # With a password, the cookie isn't sent along with another site's requests.
        if headers.get("sec-fetch-site") == "cross-site":
            return 403, "Requests from another site are refused"
        return None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            return await self.app(scope, receive, send)
        if scope["type"] == "websocket":
            if await self.refusal(scope):
                return await send({"type": "websocket.close", "code": 1008})
            return await self.app(scope, receive, send)

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in HEADERS.items():
                    headers[name] = value
                if scope["path"].startswith("/api/"):
                    headers["Cache-Control"] = "no-store"
            await send(message)

        if refused := await self.refusal(scope):
            response = JSONResponse({"detail": refused[1]}, status_code=refused[0])
            return await response(scope, receive, send_with_headers)
        await self.app(scope, receive, send_with_headers)
