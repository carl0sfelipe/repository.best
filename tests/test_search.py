"""Tests for the catalog loader and the lexical search engine."""

from datetime import datetime
import json
from pathlib import Path

import pytest

from rb.catalog import Catalog
from rb.search import search_intents, tokenize
from rb.verdict import Candidate

REPO_ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = REPO_ROOT / "data" / "seed" / "repos.json"
LABELED_PATH = REPO_ROOT / "data" / "eval" / "labeled-queries.json"
CALIBRATION_PATH = REPO_ROOT / "data" / "eval" / "calibration.json"


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    return Catalog.load(CATALOG_PATH)


@pytest.fixture(scope="module")
def thresholds() -> tuple[float, float]:
    payload = json.loads(CALIBRATION_PATH.read_text(encoding="utf-8"))
    return payload["match_threshold"], payload["fusion_threshold"]


def test_catalog_loads_the_real_seed(catalog: Catalog) -> None:
    assert len(catalog.repos) >= 94
    assert datetime.fromisoformat(catalog.fetched_at).tzinfo is not None


def test_catalog_keeps_every_repo_field(catalog: Catalog) -> None:
    for repo in catalog.repos:
        assert repo["full_name"] and "/" in repo["full_name"]
        assert isinstance(repo["stars"], int)
        assert repo["pushed_at"]
        assert "archived" in repo


def test_tokenize_drops_stopwords_and_single_character_tokens() -> None:
    tokens = tokenize("An open source alternative to the a b c self hosted app")
    assert "open" not in tokens
    assert "source" not in tokens
    assert "alternative" not in tokens
    assert "self" not in tokens
    assert "hosted" not in tokens
    assert "the" not in tokens
    assert "a" not in tokens
    assert "b" not in tokens
    assert "c" not in tokens
    assert "app" not in tokens


def test_tokenize_lowercases_and_keeps_alphanumerics() -> None:
    assert tokenize("Docker Logs") == ["docker", "logs"]
    assert tokenize("web3 tooling") == ["web3", "tooling"]


def test_search_scores_the_catalog(catalog: Catalog, thresholds: tuple[float, float]) -> None:
    match_threshold, fusion_threshold = thresholds
    result = search_intents(catalog, "alternative to datadog for logs", match_threshold, fusion_threshold)

    assert result.query == "alternative to datadog for logs"
    assert result.verdict in ("MATCH", "FUSION", "GAP")
    assert result.candidates
    assert len(result.candidates) <= 10
    # The candidates are sorted by score, best first.
    scores = [c.score for c in result.candidates]
    assert scores == sorted(scores, reverse=True)
    # Every candidate is a real repository of the catalog.
    known = {repo["full_name"] for repo in catalog.repos}
    assert {c.full_name for c in result.candidates} <= known


def test_search_finds_the_expected_repository(catalog: Catalog, thresholds: tuple[float, float]) -> None:
    match_threshold, fusion_threshold = thresholds
    result = search_intents(catalog, "heroku alternative to deploy docker apps", match_threshold, fusion_threshold)

    assert result.verdict == "MATCH"
    assert result.primary is not None
    assert result.primary.full_name == "coollabsio/coolify"
    assert result.fusion is None


def test_search_reports_matched_terms(catalog: Catalog, thresholds: tuple[float, float]) -> None:
    match_threshold, fusion_threshold = thresholds
    result = search_intents(catalog, "loom alternative for screen recording", match_threshold, fusion_threshold)

    assert result.verdict == "MATCH"
    assert result.primary is not None
    assert "loom" in result.primary.matched_terms


def test_search_returns_gap_for_an_uncovered_intent(catalog: Catalog, thresholds: tuple[float, float]) -> None:
    match_threshold, fusion_threshold = thresholds
    result = search_intents(catalog, "open source payroll software with country tax rules", match_threshold, fusion_threshold)

    assert result.verdict == "GAP"
    assert result.primary is None
    assert result.fusion is None


def test_search_limit_caps_the_candidate_list(catalog: Catalog, thresholds: tuple[float, float]) -> None:
    match_threshold, fusion_threshold = thresholds
    result = search_intents(catalog, "alternative to datadog for logs", match_threshold, fusion_threshold, limit=3)

    assert len(result.candidates) == 3
    # Every candidate matched something: a repository that matched nothing
    # is not a candidate.
    assert all(c.score > 0 for c in result.candidates)


def test_search_returns_no_candidate_when_nothing_matches(catalog: Catalog, thresholds: tuple[float, float]) -> None:
    """A search that matches nothing has no ranked candidate.

    The GAP is honest: the catalog does not cover the question, and the
    list says so by being empty instead of listing repositories with score
    0.000.
    """
    match_threshold, fusion_threshold = thresholds
    result = search_intents(catalog, "zzz xylophone wyvern 99", match_threshold, fusion_threshold)

    assert result.verdict == "GAP"
    assert result.candidates == ()
    assert result.primary is None
    assert result.fusion is None


def test_candidate_carries_the_catalog_metadata(catalog: Catalog, thresholds: tuple[float, float]) -> None:
    match_threshold, fusion_threshold = thresholds
    result = search_intents(catalog, "newsletter mailing list self hosted", match_threshold, fusion_threshold)

    assert result.verdict == "MATCH"
    primary = result.primary
    assert isinstance(primary, Candidate)
    assert primary.category == "mailing"
    assert primary.saas_replaced == "Mailchimp"
    assert primary.stars > 0
    assert primary.license_spdx
    assert primary.pushed_at
    assert isinstance(primary.topics, tuple)


def test_search_is_deterministic(catalog: Catalog, thresholds: tuple[float, float]) -> None:
    match_threshold, fusion_threshold = thresholds
    first = search_intents(catalog, "web scraping api for llm training data", match_threshold, fusion_threshold)
    second = search_intents(catalog, "web scraping api for llm training data", match_threshold, fusion_threshold)

    assert first.verdict == second.verdict
    assert first.candidates == second.candidates


def test_labeled_queries_are_present() -> None:
    payload = json.loads(LABELED_PATH.read_text(encoding="utf-8"))
    assert len(payload["rows"]) == 106


BOOKMARKS = {
    "browser-use/browser-use",
    "unslothai/unsloth",
    "datalab-to/indra",
    "ahujasid/mcp-for-blender",
    "motion-canvas/motion-canvas",
    "remotion-dev/remotion",
    "jrouwe/JoltPhysics",
    "danielwh2/ply2d",
    "ngspades/atyha",
    "SifuInTheShell/Effigy",
    "yunfanye/openhouse-3d",
    "dickwu/apple-design-skill",
    "soaresfellipe/myagents",
    "cloudflare/security-audit-skill",
    "mohankumarpaluru/oracle-freetier-instance-creation",
    "Niko1221/Strata",
    "syv-ai/HyperQwen",
    "Zagitta/gpu-unlock",
    "cobanov/PS5LM",
    "Leonxlnx/cinetic",
    "algorithmicsuperintelligence/optillm",
    "51bodila/101-percent-of-astra-6.3",
    "apple-aiml-research/ml-flito",
    "Anjok07/ultimatevocalremovergui",
    "ACE-Music/ACE-Step",
    "nomadkaraoke/python-audio-separator",
    "sonic-pi-net/sonic-pi",
    "VCVRack/Rack",
    "surge-synthesizer/surge",
    "mtytel/vital",
    "LMMS/lmms",
    "hydrogen-music/hydrogen",
    "milkytracker/MilkyTracker",
    "mixxxdj/mixxx",
    "audacity/audacity",
    "Ardour/ardour",
    "katspaugh/wavesurfer.js",
    "spotify/basic-pitch",
    "spotify/pedalboard",
    "librosa/librosa",
    "MTG/essentia",
    "musescore/MuseScore",
    "juce-framework/JUCE",
}


def test_bookmark_imports_keep_github_metadata_and_provenance(catalog: Catalog) -> None:
    """The bookmark repositories carry real GitHub fields plus the
    cataloguing metadata, and the original fifty-one stay untouched."""
    by_name = {repo["full_name"]: repo for repo in catalog.repos}
    assert BOOKMARKS <= set(by_name)
    assert len(catalog.repos) == len(by_name)
    proposed = {json.loads(path.read_text(encoding="utf-8"))["repo"]
                for path in (REPO_ROOT / "data" / "contrib" / "repos").glob("*.json")}
    originals = [repo for repo in catalog.repos if repo["full_name"] not in BOOKMARKS | proposed]
    assert len(originals) == 51
    assert all("origem" not in repo for repo in originals)
    for name in BOOKMARKS:
        repo = by_name[name]
        assert repo["origem"] == "bookmark-x"
        assert repo["data_catalogacao"] == "2026-12-18"
        assert repo["status_ativo"] == ("inativo" if name == "mtytel/vital" else "ativo")
        assert repo["archived"] is False
        assert repo["descricao_curta"]
        assert str(repo["post_url"]).startswith("https://x.com/i/status/")
        assert repo["html_url"] == f"https://github.com/{repo['full_name']}"
        assert isinstance(repo["stars"], int) and repo["stars"] >= 0
        assert isinstance(repo["forks"], int)
        assert isinstance(repo["open_issues"], int)
        assert repo["pushed_at"] and repo["created_at"]
        assert isinstance(repo["topics"], list)
        assert repo["default_branch"]
        assert repo["category"] and repo["saas_replaced"]
        assert "description" in repo


def test_new_category_labels_follow_the_language() -> None:
    from rb.i18n import category_label, set_language

    set_language("pt")
    try:
        assert category_label("ai-inference") == "Inferência de IA"
        assert category_label("ai-models") == "Modelos de IA"
        assert category_label("gamedev-3d") == "Game dev e 3D"
        assert category_label("infra") == "Infraestrutura"
        assert category_label("audio-music") == "Áudio e produção musical"
        assert category_label("observability") == "Monitoramento"
        assert category_label("a-new-one") == "a-new-one"
        set_language("en")
        assert category_label("ai-inference") == "AI inference"
        assert category_label("infra") == "Infrastructure"
        assert category_label("audio-music") == "Audio and music production"
    finally:
        set_language("pt")


def test_a_bookmark_intent_matches_the_imported_repository(
    catalog: Catalog, thresholds: tuple[float, float]
) -> None:
    match_threshold, fusion_threshold = thresholds
    result = search_intents(
        catalog,
        "stealth browser infrastructure for ai agents",
        match_threshold,
        fusion_threshold,
    )

    assert result.verdict == "MATCH"
    assert result.primary is not None
    assert result.primary.full_name == "browser-use/browser-use"
    assert result.primary.origem == "bookmark-x"
    assert result.primary.status_ativo == "ativo"
