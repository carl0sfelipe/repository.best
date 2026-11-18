"""Tests for the MCP server mounted on the HTTP application."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from rb.api import create_app

# The streamable HTTP transport answers with an event stream, and expects
# the client to accept both media types.
JSONRPC_HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
}

INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "test-client", "version": "1.0"},
    },
}


def _parse_stream(body: str) -> dict:
    """The JSON payload of a server sent event stream."""
    for line in body.splitlines():
        if line.startswith("data:"):
            return json.loads(line[len("data:"):].strip())
    raise AssertionError(f"no data line in the event stream: {body!r}")


def _client(tmp_path: Path, monkeypatch) -> TestClient:
    monkeypatch.setenv("RB_WALL_DB_PATH", str(tmp_path / "wall.sqlite3"))
    return TestClient(create_app())


def test_initialize_answers_with_a_session_id(tmp_path: Path, monkeypatch) -> None:
    with _client(tmp_path, monkeypatch) as client:
        response = client.post("/mcp", json=INITIALIZE, headers=JSONRPC_HEADERS)
    assert response.status_code == 200
    assert response.headers.get("mcp-session-id")


def test_tools_list_contains_the_search_tool(tmp_path: Path, monkeypatch) -> None:
    with _client(tmp_path, monkeypatch) as client:
        initialize = client.post("/mcp", json=INITIALIZE, headers=JSONRPC_HEADERS)
        session_id = initialize.headers["mcp-session-id"]
        headers = dict(JSONRPC_HEADERS)
        headers["mcp-session-id"] = session_id
        response = client.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            headers=headers,
        )
    assert response.status_code == 200
    payload = _parse_stream(response.text)
    names = [tool["name"] for tool in payload["result"]["tools"]]
    assert "search_repositories" in names
    assert "list_unanswered" in names


def test_search_tool_answers_with_the_verdict(tmp_path: Path, monkeypatch) -> None:
    with _client(tmp_path, monkeypatch) as client:
        initialize = client.post("/mcp", json=INITIALIZE, headers=JSONRPC_HEADERS)
        headers = dict(JSONRPC_HEADERS)
        headers["mcp-session-id"] = initialize.headers["mcp-session-id"]
        response = client.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "search_repositories",
                    "arguments": {"query": "alternative to datadog for logs"},
                },
            },
            headers=headers,
        )
    assert response.status_code == 200
    payload = _parse_stream(response.text)
    assert payload["result"]["isError"] is False
    content = payload["result"]["content"][0]["text"]
    result = json.loads(content)
    assert result["verdict"] in ("MATCH", "FUSION", "GAP")


def test_unanswered_tool_answers_with_the_wall(tmp_path: Path, monkeypatch) -> None:
    with _client(tmp_path, monkeypatch) as client:
        initialize = client.post("/mcp", json=INITIALIZE, headers=JSONRPC_HEADERS)
        headers = dict(JSONRPC_HEADERS)
        headers["mcp-session-id"] = initialize.headers["mcp-session-id"]
        response = client.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "list_unanswered",
                    "arguments": {"limit": 10},
                },
            },
            headers=headers,
        )
    assert response.status_code == 200
    payload = _parse_stream(response.text)
    content = payload["result"]["content"][0]["text"]
    result = json.loads(content)
    assert isinstance(result["queries"], list)
    assert result["count"] == len(result["queries"])
