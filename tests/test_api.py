"""Tests for the HTTP API."""

from pathlib import Path

from fastapi.testclient import TestClient

from rb.api import create_app


def _client(tmp_path: Path, monkeypatch) -> TestClient:
    """A client over an app whose wall lives in a temporary database."""
    monkeypatch.setenv("RB_WALL_DB_PATH", str(tmp_path / "wall.sqlite3"))
    return TestClient(create_app())


def test_health_answers_with_the_catalog_state(tmp_path: Path, monkeypatch) -> None:
    with _client(tmp_path, monkeypatch) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["repos"] >= 40
    assert body["fetched_at"]


def test_search_answers_with_a_valid_verdict(tmp_path: Path, monkeypatch) -> None:
    with _client(tmp_path, monkeypatch) as client:
        response = client.get(
            "/api/search", params={"q": "alternative to datadog for logs"}
        )
    assert response.status_code == 200
    body = response.json()
    assert body["verdict"] in ("MATCH", "FUSION", "GAP")
    assert body["query"] == "alternative to datadog for logs"
    assert isinstance(body["candidates"], list)


def test_search_of_an_uncovered_intent_lands_on_the_wall(
    tmp_path: Path, monkeypatch
) -> None:
    with _client(tmp_path, monkeypatch) as client:
        response = client.get(
            "/api/search",
            params={"q": "quantum teleportation scheduler for penguins"},
        )
        wall = client.get("/api/unanswered")
    assert response.status_code == 200
    body = response.json()
    if body["verdict"] == "GAP":
        assert body["recorded"]["occurrences"] == 1
        assert any(
            entry["query"] == body["query"] for entry in wall.json()
        )
    else:
        assert "recorded" not in body


def test_unanswered_answers_with_a_list(tmp_path: Path, monkeypatch) -> None:
    with _client(tmp_path, monkeypatch) as client:
        response = client.get("/api/unanswered")
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_repository_detail_answers_with_the_catalog_entry(
    tmp_path: Path, monkeypatch
) -> None:
    with _client(tmp_path, monkeypatch) as client:
        response = client.get("/api/repos/coollabsio/coolify")
    assert response.status_code == 200
    assert response.json()["full_name"] == "coollabsio/coolify"


def test_unknown_repository_is_a_404(tmp_path: Path, monkeypatch) -> None:
    with _client(tmp_path, monkeypatch) as client:
        response = client.get("/api/repos/nao/existe")
    assert response.status_code == 404
