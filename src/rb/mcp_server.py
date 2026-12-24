"""The MCP server that exposes the catalog search to coding agents.

This module also owns the shared runtime of the service (the catalog, the
measured thresholds and the answer wall), because the list of files this
task may create is closed: the HTTP API in `rb.api` reuses the accessors
defined here instead of loading the same files twice.
"""

import json
import os
from pathlib import Path
from typing import Any

from anyio import to_thread
from mcp.server.mcpserver import MCPServer

from .assist import Assistant, clean_turns, from_environment, resolve
from .catalog import Catalog
from .i18n import category_label
from .suggestions import AGENT, DB_PATH_ENV as SUGGESTIONS_DB, DEFAULT_DB as DEFAULT_SUGGESTIONS, Suggestions, TooMany, parse_links
from .verdict import SearchResult
from .wall import AnswerWall, default_db_path

# Location of the catalog written by bin/fetch-seed-metadata.py.
CATALOG_PATH = Path("data/seed/repos.json")

# Location of the measured thresholds.
CALIBRATION_PATH = Path("data/eval/calibration.json")

# Repository root, used to resolve the data files regardless of the current
# working directory.
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def _resolve(path: Path) -> Path:
    """Resolve a data path against the repository root when it is relative."""
    if path.is_absolute():
        return path
    return REPOSITORY_ROOT / path


_seed: Catalog | None = None
_catalog: Catalog | None = None
_live = ""
_suggestions: Suggestions | None = None
_thresholds: tuple[float, float] | None = None
_assistant: Assistant | None = None
_wall: AnswerWall | None = None


def load_catalog() -> Catalog:
    """The repository catalog: the file, read once, and the suggestions the
    owner approved, which join it while the service runs."""
    global _seed, _catalog, _live
    if _seed is None:
        _seed = Catalog.load(_resolve(CATALOG_PATH))
    live = get_suggestions().version()
    if _catalog is None or live != _live:
        known = {str(repo["full_name"]).lower() for repo in _seed.repos}
        more = [row for row in get_suggestions().live_rows() if str(row["full_name"]).lower() not in known]
        _catalog, _live = Catalog(repos=(*_seed.repos, *more), fetched_at=_seed.fetched_at) if more else _seed, live
        if _assistant is not None:
            _assistant.learn(_catalog)
    return _catalog


def get_suggestions() -> Suggestions:
    """The queue of suggested repositories. Another path, another queue."""
    global _suggestions
    path = Path(os.environ.get(SUGGESTIONS_DB) or DEFAULT_SUGGESTIONS)
    if _suggestions is None or _suggestions.path != path:
        _suggestions = Suggestions(path)
    return _suggestions


def load_thresholds() -> tuple[float, float]:
    """The measured thresholds, read once per process.

    The values come from the calibration file; they are never written by
    hand.
    """
    global _thresholds
    if _thresholds is None:
        raw = json.loads(_resolve(CALIBRATION_PATH).read_text(encoding="utf-8"))
        _thresholds = (float(raw["match_threshold"]), float(raw["fusion_threshold"]))
    return _thresholds


def get_wall() -> AnswerWall:
    """The answer wall, opened once per process."""
    global _wall
    if _wall is None:
        _wall = AnswerWall(default_db_path())
    return _wall


def close_wall(wall: AnswerWall | None = None) -> None:
    """Close the answer wall, if one was opened.

    When a wall is given, only that wall is closed, and only if it is still
    the current one: an application that is shutting down must not close the
    wall of another application running in the same process.
    """
    global _wall
    if wall is not None and _wall is not wall:
        return
    if _wall is not None:
        _wall.close()
        _wall = None


def get_assistant() -> Assistant | None:
    """The assistant, or None when it has no key."""
    return _assistant


def reset_assistant() -> Assistant | None:
    """The assistant of a new application, with the settings of now."""
    global _assistant
    if _assistant is not None:
        _assistant.close()
    _assistant = from_environment(load_catalog())
    return _assistant


def reset_wall() -> AnswerWall:
    """Close any open wall and open a fresh one at the current location.

    A new application starts with an empty wall of its own, at the location
    the environment points to.
    """
    close_wall()
    return get_wall()


def candidate_to_dict(candidate: Any) -> dict[str, Any]:
    """One candidate as a plain JSON-serializable dict.

    Provenance fields and the translated category label are included only
    when the repository has them, so a candidate from the original catalog
    keeps the same shape.
    """
    payload: dict[str, Any] = {
        "full_name": candidate.full_name,
        "category": candidate.category,
        "saas_replaced": candidate.saas_replaced,
        "stars": candidate.stars,
        "license_spdx": candidate.license_spdx,
        "pushed_at": candidate.pushed_at,
        "description": candidate.description,
        "topics": list(candidate.topics),
        "score": candidate.score,
        "matched_terms": list(candidate.matched_terms),
    }
    label = category_label(str(getattr(candidate, "category", "") or ""))
    if label and label != candidate.category:
        payload["category_label"] = label
    for key in ("origem", "data_catalogacao", "descricao_curta", "summary_pt", "post_url", "job"):
        value = getattr(candidate, key, "")
        if value:
            payload[key] = value
    return payload


def result_to_dict(result: SearchResult) -> dict[str, Any]:
    """A search result as a plain JSON-serializable dict."""
    return {
        "query": result.query,
        "verdict": result.verdict,
        "threshold_used": result.threshold_used,
        "primary": candidate_to_dict(result.primary) if result.primary else None,
        "fusion": (
            [candidate_to_dict(candidate) for candidate in result.fusion]
            if result.fusion
            else None
        ),
        "parts": [
            {"need": part.en, "need_pt": part.pt, "repos": list(part.repos), "missing": not part.repos,
             **({"search": part.github} if part.known and part.github else {})}
            for part in result.parts
        ],
        "candidates": [candidate_to_dict(candidate) for candidate in result.candidates],
        "pieces": [candidate_to_dict(candidate) for candidate in result.pieces],
    }


def note_gap(query: str, result: SearchResult | dict[str, Any]) -> Any:
    """Write a request without an answer on the wall, and ask the worker to
    look for the part that is missing. Returns the entry of the wall."""
    parts = result["parts"] if isinstance(result, dict) else result_to_dict(result)["parts"]
    missing = [part for part in parts if part["missing"]]
    # Words for GitHub only when they are ours: never what the visitor typed.
    words = next((part["search"] for part in missing if part.get("search")), "")
    get_suggestions().miss(query, words)
    return get_wall().record(query)


def search(query: str, limit: int = 10, visitor: str = "mcp") -> dict[str, Any]:
    """Run the search and return the three-mode verdict.

    This is the single entry point used by both the HTTP API and the MCP
    tools, so both surfaces answer identically, and an agent that asks for
    something new teaches the search just as a person does.
    """
    turns = clean_turns([query]) or [""]
    result, advice, source = resolve(
        _assistant, load_catalog(), turns, load_thresholds(), "en", limit, visitor)
    payload = result_to_dict(result) | {"source": source}
    if advice is not None:
        payload["advice"] = {
            "understood": advice.understood, "size": advice.size, "why": advice.why,
            "question": advice.question, "steps": list(advice.steps), "done": list(advice.done),
        }
    return payload


def create_mcp_server() -> MCPServer:
    """Build the MCP server exposing the catalog search to coding agents.

    Tools:
      search_repositories(query) -> the three-mode verdict and candidates.
      list_unanswered(limit)     -> the wall of uncovered searches.
      suggest_repository(repo)   -> queue a project for review.
    """
    server = MCPServer(name="repository.best")

    @server.tool()
    async def search_repositories(query: str) -> dict[str, Any]:
        """Search the repository catalog for what somebody wants to do.

        Returns the three-mode verdict (MATCH, FUSION or GAP), the primary
        or fused candidates, the ranked candidate list, and the parts of the
        request with the ones that are missing. "pieces" are libraries,
        models and engines to build it with, not finished products. "advice", when present, was
        written by a language model: check it before acting on it.
        """
        # The model can take seconds, and this server has one event loop.
        return await to_thread.run_sync(search, query)

    @server.tool()
    def list_unanswered(limit: int = 50) -> dict[str, Any]:
        """List the searches the catalog did not cover, most demanded first."""
        entries = get_wall().list_all(limit=limit)
        queries = [
            {
                "id": entry.id,
                "query": entry.query,
                "occurrences": entry.occurrences,
                "first_seen": entry.first_seen,
                "last_seen": entry.last_seen,
            }
            for entry in entries
        ]
        return {"queries": queries, "count": len(queries)}

    @server.tool()
    def suggest_repository(repository: str) -> dict[str, Any]:
        """Suggest one open source project of GitHub for the catalog, as
        "owner/name" or its address. A person reviews it before it appears."""
        repos, _ = parse_links(repository)
        if len(repos) != 1:
            return {"queued": False, "reason": "send one repository of GitHub, as owner/name"}
        try:
            added = get_suggestions().add(repos, "mcp", origin=AGENT)
        except TooMany:
            return {"queued": False, "reason": "the limit of suggestions of today was reached"}
        return {"queued": bool(added), "reason": "" if added else "it was suggested before"}

    return server
