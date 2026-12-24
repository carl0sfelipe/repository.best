"""What the public site needs: English first, and the files a crawler reads."""

import re

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from rb.api import create_app  # noqa: E402


@pytest.fixture()
def public(monkeypatch, tmp_path):
    monkeypatch.setenv("RB_DEFAULT_LANGUAGE", "en")
    monkeypatch.setenv("RB_WALL_DB_PATH", str(tmp_path / "wall.sqlite3"))
    return TestClient(create_app(), base_url="https://repository.best")


@pytest.mark.parametrize(
    ("header", "expected"),
    [(None, "en"), ("fr-FR", "en"), ("en-GB", "en"), ("pt-BR,en;q=0.9", "pt-BR"), ("pt", "pt-BR")],
)
def test_english_unless_the_browser_speaks_portuguese(public, header, expected):
    page = public.get("/", headers={"accept-language": header} if header else {})
    assert f'<html lang="{expected}">' in page.text


def test_a_wrong_setting_keeps_the_old_default(monkeypatch, public):
    monkeypatch.setenv("RB_DEFAULT_LANGUAGE", "xx")
    assert '<html lang="pt-BR">' in public.get("/").text


def test_robots_points_to_the_sitemap_and_hides_the_dev_copy(public):
    assert "Sitemap: https://repository.best/sitemap.xml" in public.get("/robots.txt").text
    dev = public.get("/robots.txt", headers={"host": "dev.repository.best"}).text
    assert "Disallow: /\n" in dev and "Sitemap" not in dev


def test_every_address_of_the_sitemap_answers(public):
    pages = re.findall(r"<loc>https://repository.best(.*?)</loc>", public.get("/sitemap.xml").text)
    assert len(pages) > 100
    for path in pages[:4] + pages[4::25]:
        assert public.get(path).status_code == 200, path


def test_each_page_has_one_canonical_address(public):
    def canonical(path):
        found = re.findall(r'<link rel="canonical" href="(.*?)">', public.get(path).text)
        assert len(found) == 1
        return found[0]

    assert canonical("/fusions") == "https://repository.best/fusions"
    assert canonical("/fusions?lang=en") == "https://repository.best/fusions"
    assert canonical("/fusions?lang=pt") == "https://repository.best/fusions?lang=pt"


def test_llms_txt_is_in_english(public):
    text = public.get("/llms.txt").text
    assert "A directory of open source projects to use and to join" in text and "Diretório" not in text
