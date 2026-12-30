"""HTTP entry point. It has no chat route yet: that is milestone M1a."""

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from personal_assistant import __version__


class Health(BaseModel):
    status: str
    commit: str
    version: str


def create_app(static_dir: str | None = None, commit: str = "unknown") -> FastAPI:
    # Built-in API docs load scripts from a public CDN, so they stay off.
    app = FastAPI(title="personal-assistant", docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/api/health")
    def health() -> Health:  # pyright: ignore[reportUnusedFunction]
        return Health(status="ok", commit=commit, version=__version__)

    if static_dir:
        app.mount("/", StaticFiles(directory=Path(static_dir), html=True))
    return app


app = create_app(os.environ.get("PA_STATIC_DIR"), os.environ.get("PA_COMMIT") or "unknown")
