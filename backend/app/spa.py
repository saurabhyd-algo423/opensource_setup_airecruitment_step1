import os

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles


FRONTEND_DIST_DIR = os.getenv(
    "FRONTEND_DIST_DIR",
    os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "dist")),
)

SPA_EXCLUDED_PREFIXES = (
    "/docs",
    "/redoc",
    "/openapi.json",
    "/assets/",
    "/ws",
    "/api/",
)

DOWNLOAD_SUFFIXES = (
    "/download",
)


def is_spa_navigation_request(request: Request) -> bool:
    """
    Determines if an incoming HTTP request is a browser page navigation (refresh, link click, URL entry)
    aimed at the React Single Page Application, rather than an API or file download request.
    """
    if request.method not in ("GET", "HEAD"):
        return False

    path = request.url.path

    # Never intercept documentation, static assets, websocket, or explicit API endpoints
    if (
        path in {"/docs", "/redoc", "/openapi.json"}
        or path.startswith(SPA_EXCLUDED_PREFIXES)
        or path.endswith(DOWNLOAD_SUFFIXES)
    ):
        return False

    # Never intercept paths targeting files with file extensions (e.g., .js, .css, .ico, .png)
    last_segment = path.rsplit("/", 1)[-1]
    if "." in last_segment:
        return False

    # If the Authorization header is present, it's an authenticated API call from fetch/curl
    if request.headers.get("authorization"):
        return False

    sec_fetch_dest = request.headers.get("sec-fetch-dest")
    sec_fetch_mode = request.headers.get("sec-fetch-mode")
    accept = request.headers.get("accept", "")

    # Standard browser navigation (when user refreshes or enters a URL)
    if sec_fetch_dest == "document" or sec_fetch_mode == "navigate":
        return True

    # Fallback for browser navigation: requesting HTML without JSON and without auth
    if "text/html" in accept and "application/json" not in accept:
        return True

    return False


def setup_spa_serving(app: FastAPI) -> None:
    if not os.path.exists(FRONTEND_DIST_DIR):
        return

    assets_dir = os.path.join(FRONTEND_DIST_DIR, "assets")
    if os.path.exists(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    index_path = os.path.join(FRONTEND_DIST_DIR, "index.html")

    @app.middleware("http")
    async def spa_navigation_middleware(request: Request, call_next):
        if os.path.isfile(index_path) and is_spa_navigation_request(request):
            return FileResponse(
                index_path,
                headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
            )
        return await call_next(request)

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        if full_path in {"docs", "redoc", "openapi.json"} or full_path.startswith(("docs/", "redoc/")):
            raise HTTPException(status_code=404, detail="Not Found")

        file_path = os.path.join(FRONTEND_DIST_DIR, full_path)
        if os.path.isfile(file_path):
            headers = (
                {"Cache-Control": "no-cache, no-store, must-revalidate"}
                if file_path.lower().endswith(".html")
                else None
            )
            return FileResponse(file_path, headers=headers)

        if os.path.isfile(index_path):
            return FileResponse(
                index_path,
                headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
            )

        raise HTTPException(status_code=404, detail="Not Found")

