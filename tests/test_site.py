"""Tests of the pages of the site."""

import pytest
from fastapi.testclient import TestClient

import rb.bestmodel
from rb.bestmodel import ModelPick, PickResult


def _picks_with_data(intent: str, gpu: str, vram_gib: float, **kwargs) -> PickResult:
    """The answer of a pool that has data for the machine."""
    return PickResult(
        intent=intent,
        gpu=gpu,
        vram_gib=vram_gib,
        snapshot_at="2026-09-18T17:08:19.808Z",
        picks=(
            ModelPick(
                model_id="poolside-laguna-xs-2-1-gguf",
                hf_repo="poolside/Laguna-XS-2.1-GGUF",
                runtime="llama.cpp",
                vram_peak_gib=21.5,
                perf_metric="decode_tok_s",
                perf_value=125.2,
                confidence="reported",
                n_runs=9,
                source="/m/poolside-laguna-xs-2-1-gguf?as=agent",
            ),
        ),
        confidence_floor=None,
    )


def _picks_without_data(intent: str, gpu: str, vram_gib: float, **kwargs) -> PickResult:
    """The answer of a pool that has no data for the machine."""
    return PickResult(
        intent=intent,
        gpu=gpu,
        vram_gib=vram_gib,
        snapshot_at=None,
        picks=(),
        confidence_floor="no data yet",
    )


@pytest.fixture
def client(tmp_path, monkeypatch):
    """A client of the site, with a wall of its own."""
    monkeypatch.setenv("RB_WALL_DB_PATH", str(tmp_path / "wall.sqlite3"))
    # The site module wires the pages onto the application of the API, so it
    # is imported before the factory of the API is read.
    import rb.site  # noqa: F401
    from rb.api import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


def test_the_home_page_answers(client):
    """The home page shows the directory and the search box."""
    response = client.get("/")

    assert response.status_code == 200
    assert "repository.best" in response.text
    assert '<form class="search" action="/search"' in response.text


def test_the_home_page_lists_the_categories(client):
    """The home page counts the repositories of every category."""
    response = client.get("/")

    assert response.status_code == 200
    assert "observability" in response.text


def test_a_search_without_a_query_is_a_bad_request(client):
    """A search without a question is refused."""
    response = client.get("/search")

    assert response.status_code == 400


def test_a_search_answers_with_the_ranked_candidates(client):
    """A search shows the verdict and the candidates the engine ranked."""
    from rb.mcp_server import search

    response = client.get("/search", params={"q": "alternative to datadog for logs"})

    assert response.status_code == 200
    assert "Existe" in response.text
    primary = search("alternative to datadog for logs")["primary"]
    assert primary["full_name"] in response.text


def test_a_search_escapes_the_query(client):
    """The query of the user never reaches the page as markup."""
    response = client.get("/search", params={"q": "<script>alert('x')</script>"})

    assert response.status_code == 200
    assert "<script>alert" not in response.text
    assert "&lt;script&gt;" in response.text


def test_the_repository_page_answers(client, monkeypatch):
    """The repository page shows the repository and the model widget."""
    monkeypatch.setattr(rb.bestmodel, "fetch_picks", _picks_with_data)

    response = client.get("/repos/coollabsio/coolify")

    assert response.status_code == 200
    assert "coolify" in response.text
    # The widget shows the confidence the source declared, and the number it
    # declared with it.
    assert "reported" in response.text
    assert "125.2 decode_tok_s" in response.text
    assert "21.5 GiB" in response.text


def test_the_repository_page_says_when_there_is_no_data(client, monkeypatch):
    """A pool with no data is shown as no data, not as a number."""
    monkeypatch.setattr(rb.bestmodel, "fetch_picks", _picks_without_data)

    response = client.get("/repos/coollabsio/coolify")

    assert response.status_code == 200
    assert "sem dado" in response.text


def test_an_unknown_repository_is_not_found(client):
    """A repository the catalog does not have is a 404."""
    response = client.get("/repos/nobody/nothing")

    assert response.status_code == 404


def test_the_wall_page_answers(client):
    """The public wall of uncovered searches answers."""
    response = client.get("/unanswered")

    assert response.status_code == 200
    assert "Mural de buscas sem resposta" in response.text


def test_the_agent_contract_answers(client):
    """The contract of the directory is served as plain text."""
    response = client.get("/llms.txt")

    assert response.status_code == 200
    assert "model-pick-v1" in response.text


def test_the_embed_page_shows_the_snippet(client):
    """The embed page explains how to put the wall on another site."""
    response = client.get("/embed")

    assert response.status_code == 200
    assert "/embed/mural" in response.text


def test_the_embed_widget_answers_with_the_wall(client):
    """The embeddable widget serves the wall as a standalone page."""
    client.get("/search", params={"q": "zzz quantum unicorn 42"})

    response = client.get("/embed/mural")

    assert response.status_code == 200
    assert "zzz quantum unicorn 42" in response.text


def test_the_rss_feed_carries_the_demands(client):
    """The RSS of the wall answers with the demands, as a feed."""
    client.get("/search", params={"q": "zzz quantum unicorn 42"})

    response = client.get("/unanswered.xml")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/rss+xml")
    assert "<rss" in response.text
    assert "<item>" in response.text


def test_the_social_card_is_a_png(client):
    """The social preview of the directory is a PNG image."""
    response = client.get("/og.png")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content.startswith(b"\x89PNG")
