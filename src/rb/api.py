"""The HTTP API of repository.best.

The API is the surface consumed by the site and by the wall of unanswered
searches. It serves the same engine that the calibration measured, and it
records every search the catalog could not answer in that wall.
"""

from contextlib import asynccontextmanager
import os
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from mcp.server.transport_security import TransportSecuritySettings

from .fusions import load_fusions
from .prefusions import load_prefusions
from .xray import names_like
from .mcp_server import (
    close_wall,
    create_mcp_server,
    discover,
    load_catalog,
    load_thresholds,
    note_gap,
    reset_assistant,
    reset_wall,
    search,
)
from .site import register_site, visitor_of

# Hosts the MCP transport accepts. "testserver" is the host the FastAPI
# TestClient sends; "localhost" and "127.0.0.1" serve a local run. The list
# is read from the MCP_ALLOWED_HOSTS environment variable when it is set.
MCP_ALLOWED_HOSTS = tuple(
    host.strip()
    for host in os.environ.get("MCP_ALLOWED_HOSTS", "").split(",")
    if host.strip()
) or ("testserver", "localhost", "127.0.0.1")

# Host the MCP transport is configured with. The package only turns the
# DNS-rebinding protection on by itself for "127.0.0.1", "localhost" and
# "::1", so the protection is passed explicitly below and this host is only
# the one the transport reports for itself.
MCP_HOST = "testserver"


def create_app() -> FastAPI:
    """Build the FastAPI application.

    The app exposes:
      GET /api/health
      GET /api/search?q=...
      GET /api/repos/{owner}/{name}
      GET /api/unanswered
      GET /api/fusions
      GET /api/pre-fusions

    It also mounts the MCP server at /mcp and the pages of the site.
    """
    catalog = load_catalog()
    # The thresholds are loaded here so that a missing or broken calibration
    # file fails the application at startup instead of at the first search.
    load_thresholds()
    wall = reset_wall()
    assistant = reset_assistant()
    mcp = create_mcp_server()
    mcp_app = mcp.streamable_http_app(
        host=MCP_HOST,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=[f"{host}:*" for host in MCP_ALLOWED_HOSTS]
            + list(MCP_ALLOWED_HOSTS),
            allowed_origins=[f"{scheme}://{host}{port}" for host in MCP_ALLOWED_HOSTS
                             for scheme in ("http", "https") for port in ("", ":*")],
        ),
    )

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
            "repos": len(load_catalog().repos),
            "fetched_at": catalog.fetched_at,
            # What the owner turned on, for the dashboard of the owner.
            "assistant": assistant is not None and assistant.ready(),
            "sponsor": sponsored,
        }

    @app.get("/api/search")
    def search_endpoint(request: Request, q: str = Query(..., min_length=1)) -> dict[str, Any]:
        """Search the catalog and report the three-mode verdict.

        A search the catalog could not answer is recorded in the wall of
        unanswered searches.
        """
        result = search(q, visitor=visitor_of(request))
        if result["verdict"] == "GAP" or any(part["missing"] for part in result["parts"]):
            entry = note_gap(q, result)
            result["recorded"] = {
                "id": entry.id,
                "query": entry.query,
                "occurrences": entry.occurrences,
                "votes": entry.votes,
            }
        return result

    @app.get("/api/discover")
    def discover_endpoint(
        need: str = Query(..., min_length=1, max_length=300), language: str = Query("", max_length=40),
        kind: Literal["any", "app", "library"] = "any", permissive_only: bool = False,
    ) -> dict[str, Any]:
        """Two or three projects for one need of a project, with the reasons.

        The same answer of the MCP tool discover_for_project. Nothing is
        recorded and no language model is called.
        """
        return discover(need, language, kind, permissive_only)

    @app.get("/api/repos")
    def repository_names(
        q: str = Query(..., min_length=1, max_length=140), limit: int = Query(10, ge=1, le=50),
    ) -> list[dict[str, Any]]:
        """The projects whose name has these letters, the most starred first."""
        return [{"full_name": repo["full_name"], "stars": repo["stars"], "license_spdx": repo.get("license_spdx")}
                for repo in names_like(load_catalog(), q, limit)]

    @app.get("/api/repos/{owner}/{name}")
    def repository_detail(owner: str, name: str) -> dict[str, Any]:
        """The detail of one repository of the catalog."""
        full_name = f"{owner}/{name}"
        for repo in load_catalog().repos:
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
                "votes": entry.votes,
                "first_seen": entry.first_seen,
                "last_seen": entry.last_seen,
            }
            for entry in wall.list_all(limit=limit)
        ]

    @app.get("/api/fusions")
    def fusions() -> list[dict[str, Any]]:
        """The fusions the community proposed, one pair of repositories each."""
        return load_fusions()

    @app.get("/api/pre-fusions")
    def pre_fusions() -> list[dict[str, Any]]:
        """The studies made before anybody writes code: use, extend, join or build."""
        return load_prefusions()

    sponsored = register_site(app)
    return app
