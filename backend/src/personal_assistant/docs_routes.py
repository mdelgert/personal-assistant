"""The API's documentation. FastAPI's own page loads its scripts from a public server."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse

PAGE = """<!doctype html>
<html lang="en" class="dark-mode">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark">
<title>API - Personal assistant</title>
<link rel="icon" href="/icon.svg">
<link rel="stylesheet" href="/api-docs/swagger-ui.css">
</head>
<body>
<div id="swagger-ui"></div>
<script src="/api-docs/swagger-ui-bundle.js"></script>
<script src="/api-docs/start.js"></script>
</body>
</html>
"""


def docs_routes() -> APIRouter:
    """Under /api, so they need sign-in like every other route there."""
    router = APIRouter(prefix="/api", include_in_schema=False)

    @router.get("/docs")
    def docs() -> HTMLResponse:  # pyright: ignore[reportUnusedFunction]
        return HTMLResponse(PAGE)

    @router.get("/openapi.json")
    def openapi(request: Request) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        return JSONResponse(request.app.openapi())

    return router
