"""HTTP routes. Sign-in is enforced in security.py, not route by route."""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Annotated, Any, Literal

from fastapi import APIRouter, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StringConstraints

from personal_assistant.agent import create_agent
from personal_assistant.approvals import Approvals
from personal_assistant.auth import SESSION_SECONDS, WAIT_SECONDS, Auth, TooManyAttempts
from personal_assistant.backup import Backups
from personal_assistant.chat_routes import chat_routes
from personal_assistant.chats import Chats, open_store
from personal_assistant.clock import Clock
from personal_assistant.connectors import Connectors, Server, notes, stop
from personal_assistant.database import database_for
from personal_assistant.docs_routes import docs_routes
from personal_assistant.instruction_routes import instruction_routes
from personal_assistant.models import AllModels, Models
from personal_assistant.permissions import LockFile
from personal_assistant.preferences import Preferences
from personal_assistant.provider_routes import provider_routes
from personal_assistant.providers import SavedProviders
from personal_assistant.questions import question_routes
from personal_assistant.replies import Replies, reply_routes
from personal_assistant.secret_box import SecretBox
from personal_assistant.security import (
    SecurityMiddleware,
    cookie_name,
    is_loopback,
    session_token,
)
from personal_assistant.server_sign_in import CALLBACK, SignIns
from personal_assistant.servers import SavedServers, server_routes
from personal_assistant.settings import Settings
from personal_assistant.starter_routes import starter_routes
from personal_assistant.tool_routes import tool_routes
from personal_assistant.tools import Tools
from personal_assistant.voice_routes import Voices, voice_routes


class Health(BaseModel):
    status: str
    commit: str
    version: str
    environment: str
    sign_in: bool
    """False if no password is set, so everyone on this computer is the owner."""


class Storage(BaseModel):
    database: Literal["SQLite", "PostgreSQL"]


class SignIn(BaseModel):
    password: Annotated[str, StringConstraints(max_length=1000)]


def auth_routes(auth: Auth, environment: str) -> APIRouter:
    router = APIRouter(prefix="/api")
    cookie = cookie_name(environment)

    @router.post("/sign-in", status_code=204)
    def sign_in(  # pyright: ignore[reportUnusedFunction]
        body: SignIn, request: Request, response: Response
    ) -> None:
        if not auth.configured:
            raise HTTPException(503, "No password has been set on the server")
        try:
            token = auth.sign_in(body.password)
        except TooManyAttempts:
            raise HTTPException(
                429, "Too many attempts", headers={"Retry-After": str(WAIT_SECONDS)}
            ) from None
        if token is None:
            raise HTTPException(401, "Wrong password")
        response.set_cookie(
            cookie,
            token,
            max_age=SESSION_SECONDS,
            httponly=True,
            samesite="strict",
            secure=request.url.scheme == "https",
            path="/",
        )

    @router.get("/session", status_code=204)
    def session() -> None:  # pyright: ignore[reportUnusedFunction]
        """Answers 204 when signed in. The security layer answers 401 otherwise."""

    @router.post("/sign-out", status_code=204)
    def sign_out(request: Request, response: Response) -> None:  # pyright: ignore[reportUnusedFunction]
        if token := session_token(request.headers, cookie):
            auth.sign_out(token)
        response.delete_cookie(cookie, path="/")

    return router


def create_app(
    settings: Settings,
    models: Models | None = None,
    servers: list[Server] | None = None,
    speech: Any = None,
    transport: Any = None,
) -> FastAPI:
    """Tests pass fake models, servers, speech or a network."""
    if not settings.password_hash and not is_loopback(settings.host):
        raise SystemExit(
            f"Refusing to start: without PA_PASSWORD_HASH anyone who can reach {settings.host} "
            "could use the app. Set a password, or UVICORN_HOST=127.0.0.1."
        )
    if not settings.password_hash and settings.allowed_hosts:
        raise SystemExit(
            "Refusing to start: without PA_PASSWORD_HASH anyone who can open a name in "
            "PA_ALLOWED_HOSTS could use the app. Set a password, or remove PA_ALLOWED_HOSTS."
        )
    # The keys are here, wherever the database is.
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    database = database_for(settings)
    database.migrate()
    auth = Auth(database, settings.password_hash)
    preferences = Preferences(database)
    box = SecretBox(settings.data_dir)
    every_model = AllModels(
        SavedProviders(database, box, settings.ollama_url),
        preferences,
        settings.model,
        transport,
        models,
    )
    approvals = Approvals(database)
    chats = Chats(open_store(database), database, approvals)
    clock = Clock()
    if servers is None:
        servers = [clock.connector()]
        # The test server isn't useful for real work.
        if settings.environment != "production":
            servers.append(notes(settings.data_dir))
    connectors = Connectors([], Tools(database), approvals, LockFile(settings.lock_file))
    saved = SavedServers(database, SignIns(settings.data_dir), box, servers)
    for server in saved.all():
        connectors.add(server)
    replies = Replies(chats, create_agent(), every_model, connectors, preferences, clock)
    voices = Voices(settings, preferences, replies, speech, transport)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        # A database elsewhere is backed up where it is.
        daily = (
            asyncio.create_task(Backups(settings.data_dir).run_daily()) if database.path else None
        )
        fresh = asyncio.create_task(connectors.keep_fresh())
        yield
        if daily:
            daily.cancel()
        await voices.stop()
        await replies.stop()
        await stop(fresh)
        database.close()

    # The built-in API docs load scripts from a public CDN. docs_routes.py has its own.
    app = FastAPI(
        title="personal-assistant",
        version=settings.version,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.add_middleware(
        SecurityMiddleware,
        auth=auth,
        environment=settings.environment,
        allowed_hosts=settings.allowed_hosts,
    )

    @app.get("/api/health")
    def health() -> Health:  # pyright: ignore[reportUnusedFunction]
        return Health(
            status="ok",
            commit=settings.commit,
            version=settings.version,
            environment=settings.environment,
            sign_in=auth.configured,
        )

    @app.get("/api/storage")
    def storage() -> Storage:  # pyright: ignore[reportUnusedFunction]
        """Not part of health, which strangers can read. It never says where the database is."""
        return Storage(database="SQLite" if database.path else "PostgreSQL")

    app.include_router(auth_routes(auth, settings.environment))
    app.include_router(chat_routes(chats, every_model, replies))
    app.include_router(reply_routes(replies))
    app.include_router(provider_routes(every_model))
    app.include_router(instruction_routes(preferences))
    app.include_router(starter_routes(preferences, connectors))
    app.include_router(docs_routes())
    app.include_router(voice_routes(voices))
    app.include_router(tool_routes(connectors))
    app.include_router(question_routes(connectors.questions))
    app.include_router(server_routes(connectors, saved, cookie_name(settings.environment)))
    if static := settings.static_dir:

        @app.get(CALLBACK + "{service}", include_in_schema=False)
        def connected(service: str) -> FileResponse:  # pyright: ignore[reportUnusedFunction]
            """The page itself hands in the answer. This request comes from another site, so the
            browser doesn't say who is signed in here."""
            return FileResponse(static / "index.html")

        app.mount("/", StaticFiles(directory=settings.static_dir, html=True))
    return app


def app() -> FastAPI:
    """For `uvicorn --factory`."""
    return create_app(Settings.from_env())
