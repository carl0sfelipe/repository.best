"""The requests without an answer, and what the QA of 2026-12-22 found."""

import json
import re

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from rb import suggestions as queue  # noqa: E402
from rb.api import create_app  # noqa: E402
from rb.mcp_server import get_suggestions, search  # noqa: E402

JOURNEY = {
    "pt": "fazer vídeo de short para publicar em todas as redes sociais para vender e-book",
    "en": "create short video and publish to all social media to sell ebook",
}


@pytest.fixture()
def site(monkeypatch, tmp_path):
    monkeypatch.setenv("RB_WALL_DB_PATH", str(tmp_path / "wall.sqlite3"))
    return TestClient(create_app())


def test_a_player_comes_before_a_vocal_remover():
    for query in ("ouvir música", "quero ouvir minhas músicas", "listen to music"):
        assert search(query)["primary"]["full_name"] == "navidrome/navidrome", query


@pytest.mark.parametrize("language", ["pt", "en"])
def test_a_journey_is_a_fusion_that_says_what_is_missing(site, language):
    found = search(JOURNEY[language])
    assert found["verdict"] == "FUSION"
    assert [one["full_name"] for one in found["fusion"]] == ["harry0703/MoneyPrinterTurbo", "gitroomhq/postiz-app"]
    assert [part["need"] for part in found["parts"] if part["missing"]] == ["sell a digital product"]
    page = site.get("/search", params={"q": JOURNEY[language], "lang": language}).text
    assert {"pt": "Ainda falta um projeto verificado para: vender um produto digital",
            "en": "still missing for: sell a digital product"}[language] in page


def test_one_job_for_each_request_and_the_wall_keeps_it(site):
    for query in ("afinar violão pelo celular", "Afinar violão pelo celular!", "pelo celular afinar violão"):
        assert site.get("/search", params={"q": query}).status_code == 200
    jobs = get_suggestions().gaps()
    assert [(job["wanted"], job["times"]) for job in jobs] == [("afinar violão pelo celular", 3)]
    assert "afinar violão pelo celular" in site.get("/unanswered", params={"lang": "pt"}).text
    site.get("/search", params={"q": "me liga 31999998888 agora"})
    assert len(get_suggestions().gaps()) == 1, "a phone number is not a request for software"


def test_the_searches_of_a_day_have_a_limit(monkeypatch):
    monkeypatch.setattr(queue, "GAPS_PER_DAY", 1)
    store = get_suggestions()
    store.miss("afinar violão pelo celular")
    store.miss("traduzir libras em texto")
    store.looked(store.next_gap()["slug"], 2)
    assert store.next_gap() is None


def test_the_feed_says_its_encoding(site):
    site.get("/search", params={"q": "anúncios holográficos"})
    feed = site.get("/unanswered.xml")
    assert "charset=utf-8" in feed.headers["content-type"] and "anúncios holográficos" in feed.content.decode("utf-8")


def test_one_project_alone_is_not_compared(site):
    page = site.get("/alternatives/grammarly").text
    assert "languagetool-org/languagetool" in page and 'type="checkbox" data-compare' not in page and "<button type=\"button\" class=\"btn btn--ghost\" data-compare-go" not in page


def test_a_card_has_one_state(site):
    page = site.get("/search", params={"q": "audio to midi", "lang": "pt"}).text
    for card in re.findall(r'<div class="cand">.*?</div></div></div>', page, re.S):
        assert card.count("badge--state") <= 1
    assert "spotify/basic-pitch" in page


def test_the_offers_only_show_when_they_are_set(site, monkeypatch):
    page = "/search?q=afinar+viol%C3%A3o+pelo+celular&lang=en"
    assert 'href="https://llms.surf" rel="noopener" target="_blank">Ask' in site.get(page).text
    assert "affiliate" not in site.get("/repos/navidrome/navidrome?lang=en").text
    monkeypatch.setenv("RB_CONTACT_URL", "https://example.com/talk")
    monkeypatch.setenv("RB_DEPLOY_HETZNER_URL", "https://example.com/server")
    assert 'href="https://example.com/talk"' in site.get(page).text
    assert "Railway" not in site.get("/repos/navidrome/navidrome?lang=en").text
    assert 'rel="sponsored noopener"' in site.get("/repos/navidrome/navidrome?lang=en").text
    monkeypatch.setenv("RB_CONTACT_URL", "javascript:alert(1)")
    assert "javascript:alert" not in site.get(page).text and "Ask for a private" not in site.get(page).text


def test_the_notes_only_name_projects_of_the_catalog():
    from rb.mcp_server import REPOSITORY_ROOT  # noqa: F401 - the same root as the site
    seed = {repo["full_name"] for repo in json.loads((REPOSITORY_ROOT / "data/seed/repos.json").read_text())["repos"]}
    notes = json.loads((REPOSITORY_ROOT / "data/seed/notes.json").read_text())
    assert set(notes) <= seed and all(set(note) <= {"license_spdx", "summary_pt", "summary_en", "asks", "takes", "gives", "joins", "job"} for note in notes.values())


def test_a_known_need_is_one_job_in_the_two_languages(site):
    for query in JOURNEY.values():
        site.get("/search", params={"q": query})
    assert [(job["words"], job["times"]) for job in get_suggestions().gaps()] == [("sell digital products", 2)]
