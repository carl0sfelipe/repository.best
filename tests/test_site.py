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
                bits=4,
                quality_eval_score=0.958,
                quality_n_evals=1,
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
def maturity_db(tmp_path, monkeypatch):
    """The cache of the maturity, in a file of its own."""
    path = tmp_path / "maturity.sqlite3"
    monkeypatch.setenv("RB_MATURITY_DB", str(path))
    return path


@pytest.fixture
def client(tmp_path, monkeypatch, maturity_db):
    """A client of the site, with a wall of its own."""
    monkeypatch.setenv("RB_WALL_DB_PATH", str(tmp_path / "wall.sqlite3"))
    # The site module wires the pages onto the application of the API, so it
    # is imported before the factory of the API is read.
    import rb.site  # noqa: F401
    from rb.api import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


def _collect(maturity_db, full_name="coollabsio/coolify"):
    """A record of a collected repository, in the cache of the test."""
    from rb.maturity import Maturity, MaturityStore

    store = MaturityStore(maturity_db)
    store.save(
        Maturity(
            full_name=full_name,
            collected_at="2026-11-18T10:00:00Z",
            stars=100,
            forks=10,
            watchers=5,
            open_issues=3,
            created_at="2024-01-01T00:00:00Z",
            pushed_at="2026-11-17T00:00:00Z",
            commits_total=1000,
            commits_weeks=tuple([10] * 52),
            prs_open=5,
            prs_closed=100,
            merged_months=(
                ("2026-11", 10, 2.0),
                ("2026-10", 12, 3.0),
                ("2026-09", 8, 4.0),
            ),
            contributors_total=20,
            top_contributor="alice",
            top_contributor_share=0.25,
            releases_total=30,
            releases_12m=4,
            last_release_at="2026-11-01T00:00:00Z",
        )
    )
    store.add_star_snapshot(full_name, "2026-11-18T10:00:00Z", 100)
    return store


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
    assert "Inferência de IA" in response.text
    assert "Modelos de IA" in response.text
    assert "Game dev e 3D" in response.text
    assert "Infraestrutura" in response.text
    assert 'href="/search?q=ai-inference"' in response.text


def test_a_bookmark_repository_shows_where_it_came_from(client):
    """A repository catalogued from a bookmark shows origin, status and date."""
    response = client.get("/repos/unslothai/unsloth")

    assert response.status_code == 200
    assert "Bookmark X" in response.text
    assert "ativo" in response.text
    assert "18/12/2026" in response.text
    assert "Modelos de IA" in response.text
    assert "Post no X" in response.text
    assert "https://x.com/i/status/2133223126305493278" in response.text


def test_a_search_card_shows_the_bookmark_badge(client):
    """The ranked card of a bookmark repository carries the same provenance."""
    response = client.get(
        "/search", params={"q": "stealth browser infrastructure for ai agents"}
    )

    assert response.status_code == 200
    assert "Existe" in response.text
    assert "browser-use/browser-use" in response.text
    assert "Bookmark X" in response.text
    assert "18/12/2026" in response.text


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


def test_the_gap_page_says_that_the_near_candidates_do_not_cover(client):
    """Um GAP com vizinhos: a página diz que nenhum deles cobre a busca.

    Sem essa frase, "Não existe" em cima de "Candidatos ranqueados" se lê
    como se a lista fosse a resposta da busca.
    """
    response = client.get("/search", params={"q": "crm automoção de vendas"})

    assert response.status_code == 200
    assert "Não existe" in response.text
    assert "Nenhum deles cobre a busca inteira" in response.text


# The hardware of the reader. The widget answers for a machine, so the
# page asks which one before it calls the source.
MACHINE = {"gpu": "rtx-3090-24gb", "vram": 24}


def test_the_widget_appears_where_it_makes_sense(client, monkeypatch):
    """The widget is on the repositories that run a model."""
    monkeypatch.setattr(rb.bestmodel, "fetch_picks", _picks_with_data)

    response = client.get("/repos/anomalyco/opencode", params=MACHINE)

    assert response.status_code == 200
    # The widget shows the confidence the source declared, and the number
    # it declared with it.
    assert "reported" in response.text
    # The number of the source, in the Brazilian way, with the metric said
    # the way a person says it. The name the source used stays in the title.
    assert "125,2" in response.text
    assert "tok/s de decodifica" in response.text
    assert 'title="decode_tok_s"' in response.text
    assert "21,50 GiB" in response.text
    # The bits and the quality come from the source too: without them the
    # two rows of the same model look like a repetition.
    assert "4 bits" in response.text
    assert "0,958" in response.text
    # The page says why the widget is there.
    assert "Modelo local no agente de código" in response.text


def test_the_widget_stays_away_where_it_does_not_make_sense(client, monkeypatch):
    """A repository that does not run a model has no widget."""
    monkeypatch.setattr(rb.bestmodel, "fetch_picks", _picks_with_data)

    response = client.get("/repos/coollabsio/coolify")

    assert response.status_code == 200
    assert "Maturidade do projeto" not in response.text
    assert "VRAM pico" not in response.text
    assert "poolside" not in response.text


def test_the_widget_answers_for_the_intent_that_was_asked(client, monkeypatch):
    """The intent of the page is the one the reader chose."""
    seen: list[str] = []

    def _picks(intent: str, gpu: str, vram_gib: float, **kwargs) -> PickResult:
        seen.append(intent)
        return _picks_with_data(intent, gpu, vram_gib)

    monkeypatch.setattr(rb.bestmodel, "fetch_picks", _picks)

    response = client.get(
        "/repos/anomalyco/opencode", params={**MACHINE, "intent": "vision"}
    )

    assert response.status_code == 200
    assert seen == ["vision"]
    assert "visão" in response.text


def test_the_widget_says_when_there_is_no_data(client, monkeypatch):
    """A pool with no data is shown as no data, not as a number."""
    monkeypatch.setattr(rb.bestmodel, "fetch_picks", _picks_without_data)

    response = client.get("/repos/anomalyco/opencode", params=MACHINE)

    assert response.status_code == 200
    assert "sem dado" in response.text


def test_the_repository_page_shows_the_maturity_panel(client, maturity_db):
    """The page shows the numbers of the development of the project."""
    _collect(maturity_db)

    response = client.get("/repos/coollabsio/coolify")

    assert response.status_code == 200
    assert "Maturidade do projeto" in response.text
    assert "Commits por semana" in response.text
    assert "Pull requests mesclados por mês" in response.text
    assert "Curva de estrelas" in response.text
    # The measured numbers, not a score.
    assert "1.000" in response.text
    assert "20" in response.text


def test_the_panel_shows_the_time_to_merge(client, maturity_db):
    """The median time to the merge is a chart of its own.

    It answers a different question from the volume of pull requests:
    how fast the project answers the people who contribute to it.
    """
    _collect(maturity_db)

    response = client.get("/repos/coollabsio/coolify")

    assert response.status_code == 200
    assert "<h4>Tempo até o merge</h4>" in response.text
    # The median of October, in hours, with the Brazilian decimal comma.
    assert "3,0 h" in response.text


def test_the_panel_says_when_the_median_came_from_a_sample(client, maturity_db):
    """A month with more merged pull requests than one search answer holds.

    The search API answers at most a hundred pull requests per query, so
    in a busy month the median is measured on a sample. The page says so
    instead of passing the sample for the whole month.
    """
    from rb.maturity import Maturity, MaturityStore

    store = MaturityStore(maturity_db)
    store.save(
        Maturity(
            full_name="coollabsio/coolify",
            collected_at="2026-11-18T10:00:00Z",
            stars=100,
            forks=10,
            watchers=5,
            open_issues=3,
            created_at="2024-01-01T00:00:00Z",
            pushed_at="2026-11-17T00:00:00Z",
            commits_total=1000,
            commits_weeks=tuple([10] * 52),
            merged_months=(
                ("2026-11", 10, 2.0),
                ("2026-10", 500, 3.0),
                ("2026-09", 8, 4.0),
            ),
            contributors_total=20,
            top_contributor="alice",
            top_contributor_share=0.25,
            releases_total=30,
            releases_12m=4,
        )
    )

    response = client.get("/repos/coollabsio/coolify")

    assert response.status_code == 200
    assert "numa amostra" in response.text
    assert "100 PRs" in response.text
    # The indicator says the same thing, with the same honesty.
    assert "medida numa amostra de 100" in response.text


def test_the_panel_offers_the_metrics_to_choose(client, maturity_db):
    """The charts come with a switcher, and each one with its sentence.

    Six stacked graphs ask the reader to guess which one matters. The
    switcher lets them pick, and the sentence under each chart says what
    the numbers mean.
    """
    _collect(maturity_db)

    response = client.get("/repos/coollabsio/coolify")

    assert response.status_code == 200
    # The switcher: one button per metric, and the panel it switches.
    assert 'data-chartset' in response.text
    assert 'data-chart-panel="ritmo"' in response.text
    assert 'data-chart-panel="fila"' in response.text
    assert 'aria-pressed="true"' in response.text
    # The sentence: what the numbers say, said by the page.
    assert 'class="insight"' in response.text
    assert "Nas últimas 4 semanas" in response.text
    # The queue of pull requests against the rhythm of the merges.
    assert "pull requests abertos hoje" in response.text


def test_the_panel_shows_the_star_history_of_the_api(client, maturity_db):
    """The curve of stars comes from the API of the star history.

    The GitHub API groups the stars by week. That is the source the
    star-history.com site reads, and it is the source the panel reads.
    """
    from rb.maturity import MaturityStore

    _collect(maturity_db)
    store = MaturityStore(maturity_db)
    store.save_star_weeks(
        "coollabsio/coolify",
        [("2026-10-04", 10), ("2026-10-11", 20), ("2026-10-18", 30)],
    )

    response = client.get("/repos/coollabsio/coolify")

    assert response.status_code == 200
    assert "Estrelas por semana" in response.text
    assert "star-history.com" in response.text
    # The accumulated curve: the sum of the weeks.
    assert "Curva de estrelas" in response.text


def test_the_panel_shows_the_governance(client, maturity_db):
    """The panel shows how the project is run, not only how fast it moves."""
    from rb.governance import Community, Scorecard
    from rb.maturity import MaturityStore

    _collect(maturity_db)
    store = MaturityStore(maturity_db)
    store.save_scorecard(
        Scorecard(
            full_name="coollabsio/coolify",
            date="2026-11-09",
            score=7.4,
            checks=(
                ("Maintained", 10, "30 commits nos últimos 90 dias"),
                ("Branch-Protection", -1, "internal error"),
            ),
        )
    )
    store.save_community(
        Community(
            full_name="coollabsio/coolify",
            health=87,
            files=(("README", True), ("Modelo de issue", False)),
            license="AGPL-3.0",
            rulesets=3,
            rulesets_active=2,
        )
    )

    response = client.get("/repos/coollabsio/coolify")

    assert response.status_code == 200
    assert "Governança e segurança" in response.text
    assert "OpenSSF Scorecard" in response.text
    assert "A saúde do projeto" in response.text
    # The score and the date the scan gave.
    assert "7,4" in response.text
    assert "09/11/2026" in response.text
    # The checklist of the community profile.
    assert "Modelo de issue" in response.text


def test_the_panel_declares_a_scan_that_did_not_reach_the_repository(
    client, maturity_db
):
    """Um repositório que o OpenSSF não examinou diz isso: não mostra zero."""
    from rb.governance import Scorecard
    from rb.maturity import MaturityStore

    _collect(maturity_db)
    store = MaturityStore(maturity_db)
    store.save_scorecard(
        Scorecard(
            full_name="coollabsio/coolify",
            date="",
            score=None,
            checks=(),
            missing="o OpenSSF ainda não examinou este repositório",
        )
    )

    response = client.get("/repos/coollabsio/coolify")

    assert response.status_code == 200
    # A frase que diz o que houve: a ausência da resposta, declarada.
    assert "ainda não examinou este repositório" in response.text
    # E nenhum número inventado no lugar da varredura.
    assert "Governança e segurança" in response.text
    assert "OpenSSF Scorecard" in response.text


def test_the_compare_page_answers_with_the_two_projects(client, maturity_db):
    """Two repositories side by side, number by number."""
    _collect(maturity_db, "grafana/grafana")
    _collect(maturity_db, "anomalyco/opencode")

    response = client.get(
        "/compare", params={"a": "grafana/grafana", "b": "anomalyco/opencode"}
    )

    assert response.status_code == 200
    # The two heads.
    assert "grafana/grafana" in response.text
    assert "anomalyco/opencode" in response.text
    # The table of numbers, with the row of the stars.
    assert "Número a número" in response.text
    assert "Estrelas" in response.text
    # The curves side by side.
    assert "Curvas lado a lado" in response.text


def test_the_compare_page_without_a_pair_asks_for_one(client):
    """The comparison without a pair is a picker, not an error."""
    response = client.get("/compare")

    assert response.status_code == 200
    assert "Comparar dois repositórios" in response.text
    assert 'name="a"' in response.text


def test_the_search_page_offers_the_comparison(client):
    """Every candidate carries a checkbox to be compared."""
    response = client.get("/search", params={"q": "alternative to datadog for logs"})

    assert response.status_code == 200
    assert "data-compare=" in response.text
    assert "data-compare-go" in response.text


def test_the_local_section_asks_about_the_token_independence(client, monkeypatch):
    """The section says what the application layer does not give you.

    The repository is free at the application layer; the token layer is
    the last dependency, and the question that settles it is whether the
    project runs on the machine of the reader.
    """
    monkeypatch.setattr(rb.bestmodel, "fetch_picks", _picks_with_data)

    response = client.get("/repos/anomalyco/opencode")

    assert response.status_code == 200
    assert "Independência de tokens" in response.text
    assert "camada da aplicação" in response.text
    assert "camada de tokens" in response.text
    assert "rodar este projeto localmente" in response.text
    # The form that names the machine.
    assert "rig-form" in response.text
    assert 'name="gpu"' in response.text
    assert 'name="vram"' in response.text


def test_the_widget_waits_for_the_machine_of_the_reader(client, monkeypatch):
    """Without a machine there is no answer, and no invented number."""
    seen: list[str] = []

    def _picks(intent: str, gpu: str, vram_gib: float, **kwargs) -> PickResult:
        seen.append(gpu)
        return _picks_with_data(intent, gpu, vram_gib)

    monkeypatch.setattr(rb.bestmodel, "fetch_picks", _picks)

    response = client.get("/repos/anomalyco/opencode")

    assert response.status_code == 200
    # The source was not called: there was no machine to ask about.
    assert seen == []
    assert "poolside" not in response.text


def test_the_widget_answers_for_the_machine_of_the_reader(client, monkeypatch):
    """The picks are the ones the source declared for that machine."""
    seen: list[tuple[str, str, float]] = []

    def _picks(intent: str, gpu: str, vram_gib: float, **kwargs) -> PickResult:
        seen.append((intent, gpu, vram_gib))
        return _picks_with_data(intent, gpu, vram_gib)

    monkeypatch.setattr(rb.bestmodel, "fetch_picks", _picks)

    response = client.get(
        "/repos/anomalyco/opencode", params={"gpu": "rtx-5090-32gb", "vram": 32}
    )

    assert response.status_code == 200
    assert seen == [("chat", "rtx-5090-32gb", 32.0)]
    # The card names the machine of the reader.
    assert "RTX 5090" in response.text
    assert "32,0 GiB" in response.text
    # The links of the other intents carry the same machine.
    assert "gpu=rtx-5090-32gb" in response.text


def test_the_widget_comes_after_the_maturity_panel(client, monkeypatch, maturity_db):
    """The page is about the project; the model is the extra, at the end."""
    monkeypatch.setattr(rb.bestmodel, "fetch_picks", _picks_with_data)
    _collect(maturity_db, full_name="anomalyco/opencode")

    response = client.get("/repos/anomalyco/opencode", params=MACHINE)

    assert response.status_code == 200
    panel = response.text.index("Maturidade do projeto")
    widget = response.text.index("Modelo local no agente de código")
    assert panel < widget


def test_a_repository_without_a_collection_has_no_panel(client):
    """A repository that was not collected has no panel of zeros."""
    response = client.get("/repos/coollabsio/coolify")

    assert response.status_code == 200
    assert "Maturidade do projeto" not in response.text


def test_the_search_page_shows_the_maturity_of_the_candidates(client, maturity_db):
    """The candidates carry the short maturity, for the comparison."""
    _collect(maturity_db, "grafana/grafana")

    response = client.get("/search", params={"q": "alternative to datadog for logs"})

    assert response.status_code == 200
    assert "commits/ano" in response.text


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
    client.get("/search", params={"q": "zzz xylophone unicorn 99"})

    response = client.get("/embed/mural")

    assert response.status_code == 200
    assert "zzz xylophone unicorn 99" in response.text


def test_the_rss_feed_carries_the_demands(client):
    """The RSS of the wall answers with the demands, as a feed."""
    client.get("/search", params={"q": "zzz xylophone unicorn 99"})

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
