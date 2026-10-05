import os

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles


FRONTEND_DIST_DIR = os.getenv(
    "FRONTEND_DIST_DIR",
    os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "dist")),
)


def setup_spa_serving(app: FastAPI) -> None:
    if not os.path.exists(FRONTEND_DIST_DIR):
        return

    assets_dir = os.path.join(FRONTEND_DIST_DIR, "assets")
    if os.path.exists(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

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

        index_path = os.path.join(FRONTEND_DIST_DIR, "index.html")
        if os.path.isfile(index_path):
            return FileResponse(
                index_path,
                headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
            )

        raise HTTPException(status_code=404, detail="Not Found")
