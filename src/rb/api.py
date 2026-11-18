"""The HTTP API of repository.best.

The API is the surface consumed by the site and by the wall of unanswered
searches. It serves the same engine that the calibration measured, and it
records every search the catalog could not answer in that wall.
"""

from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Query

from .mcp_server import (
    close_wall,
    create_mcp_server,
    load_catalog,
    load_thresholds,
    reset_wall,
    search,
)

# Host the MCP transport is configured with. The transport validates the
# Host header against it, and the default ("127.0.0.1") rejects the host
# the test client sends.
MCP_HOST = "testserver"


def create_app() -> FastAPI:
    """Build the FastAPI application.

    The app exposes:
      GET /api/health
      GET /api/search?q=...
      GET /api/repos/{owner}/{name}
      GET /api/unanswered

    It also mounts the MCP server at /mcp.
    """
    catalog = load_catalog()
    # The thresholds are loaded here so that a missing or broken calibration
    # file fails the application at startup instead of at the first search.
    load_thresholds()
    wall = reset_wall()
    mcp = create_mcp_server()
    mcp_app = mcp.streamable_http_app(host=MCP_HOST)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        """Run the MCP session manager for the lifetime of the app."""
        async with mcp.session_manager.run():
            yield
        close_wall(wall)

    app = FastAPI(title="repository.best", lifespan=lifespan)

    # The MCP app already serves the /mcp route, so its routes are attached
    # to this app as they are: mounting it under /mcp would make the path
    # /mcp/mcp.
    app.router.routes.extend(mcp_app.routes)

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        """The state of the service."""
        return {
            "status": "ok",
            "repos": len(catalog.repos),
            "fetched_at": catalog.fetched_at,
        }

    @app.get("/api/search")
    def search_endpoint(q: str = Query(..., min_length=1)) -> dict[str, Any]:
        """Search the catalog and report the three-mode verdict.

        A search the catalog could not answer is recorded in the wall of
        unanswered searches.
        """
        result = search(q)
        if result["verdict"] == "GAP":
            entry = wall.record(q)
            result["recorded"] = {
                "id": entry.id,
                "query": entry.query,
                "occurrences": entry.occurrences,
            }
        return result

    @app.get("/api/repos/{owner}/{name}")
    def repository_detail(owner: str, name: str) -> dict[str, Any]:
        """The detail of one repository of the catalog."""
        full_name = f"{owner}/{name}"
        for repo in catalog.repos:
            if str(repo.get("full_name") or "") == full_name:
                return repo
        raise HTTPException(status_code=404, detail=f"unknown repository: {full_name}")

    @app.get("/api/unanswered")
    def unanswered(limit: int = Query(50, ge=1, le=500)) -> list[dict[str, Any]]:
        """The wall of searches the catalog did not cover, most demanded
        first."""
        return [
            {
                "id": entry.id,
                "query": entry.query,
                "occurrences": entry.occurrences,
                "first_seen": entry.first_seen,
                "last_seen": entry.last_seen,
            }
            for entry in wall.list_all(limit=limit)
        ]

    return app
