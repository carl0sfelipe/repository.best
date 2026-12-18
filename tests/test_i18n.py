"""The site in two languages: the catalog, the formats and the choice of the reader."""

import ast
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from rb import i18n, numbers
from rb.api import create_app
from rb.governance import CHECK_NAMES, COMMUNITY_FILES
from rb.maturity import COMPARE_ROWS
from rb.model_widget import INTENT_LABELS

ROOT = Path(__file__).resolve().parents[1]
PLACEHOLDER = re.compile(r"\{(\w+)")


@pytest.fixture(autouse=True)
def portuguese_after():
    yield
    i18n.set_language("pt")
    i18n.set_language_urls(None)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("RB_MATURITY_DB", str(tmp_path / "maturity.sqlite3"))
    return TestClient(create_app())


def _phrases_of_the_code() -> set[str]:
    """Every phrase written inside a t() or tp() call."""
    found = set()
    for path in (ROOT / "src" / "rb").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("t", "tp"):
                found |= {
                    arg.value
                    for arg in node.args
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str)
                }
    return found


def test_every_phrase_of_the_code_has_its_english():
    assert sorted(_phrases_of_the_code() - i18n.EN.keys()) == []


def test_every_label_kept_as_data_has_its_english():
    labels = {*CHECK_NAMES.values(), *INTENT_LABELS.values(), *i18n.CATEGORY_LABELS.values()}
    labels |= {label for _, label in COMMUNITY_FILES} | {row[1] for row in COMPARE_ROWS}
    widget = json.loads((ROOT / "data" / "model-widget.json").read_text(encoding="utf-8"))
    for entry in widget["repos"].values():
        labels |= {entry["title"], entry["reason"]}
    assert sorted(labels - i18n.EN.keys()) == []


def test_a_translation_keeps_the_placeholders():
    for portuguese, english in i18n.EN.items():
        assert set(PLACEHOLDER.findall(portuguese)) == set(PLACEHOLDER.findall(english)), portuguese


def test_a_missing_phrase_stays_in_portuguese_and_is_remembered():
    i18n.set_language("en")
    i18n.reset_fallbacks()
    assert i18n.t("frase que ninguém traduziu") == "frase que ninguém traduziu"
    assert i18n.fallbacks() == ["frase que ninguém traduziu"]


def test_the_numbers_follow_the_language():
    instant = "2026-11-17T21:33:06Z"
    assert (numbers.number(66200), numbers.decimal(14771.3)) == ("66.200", "14.771,3")
    assert (numbers.date(instant), numbers.month("2026-10")) == ("17/11/2026", "10/2026")
    i18n.set_language("en")
    assert (numbers.number(66200), numbers.decimal(14771.3)) == ("66,200", "14,771.3")
    assert (numbers.date(instant), numbers.month("2026-10")) == ("Nov 17, 2026", "Oct 2026")
    assert numbers.date_time(instant) == "Nov 17, 2026 21:33"


@pytest.mark.parametrize(
    ("query", "cookie", "header", "expected"),
    [
        ("", None, None, "pt-BR"),
        ("", None, "en-US,en;q=0.9", "en"),
        ("", None, "pt-BR,en;q=0.9", "pt-BR"),
        ("", "pt", "en-US", "pt-BR"),
        ("?lang=en", "pt", "pt-BR", "en"),
        ("?lang=xx", None, None, "pt-BR"),
    ],
)
def test_the_query_wins_then_the_cookie_then_the_browser(client, query, cookie, header, expected):
    headers = {"accept-language": header} if header else {}
    if cookie:
        headers["cookie"] = f"rb_lang={cookie}"
    page = client.get("/" + query, headers=headers)
    assert f'<html lang="{expected}">' in page.text


def test_only_a_choice_is_kept_in_the_cookie(client):
    assert "set-cookie" not in client.get("/", headers={"accept-language": "en"}).headers
    assert "rb_lang=en" in client.get("/?lang=en").headers["set-cookie"]


def test_the_switch_keeps_the_page_and_escapes_the_query(client):
    page = client.get("/compare", params={"a": '"><script>x', "lang": "en"}).text
    assert "/compare?a=%22%3E%3Cscript%3Ex&amp;lang=pt" in page
    assert "<script>x" not in page


def test_the_maturity_panel_is_in_the_language_of_the_reader(client):
    """The panel builds its sentences before the page is rendered."""
    from rb.maturity import Maturity, MaturityStore

    store = MaturityStore()
    store.save(
        Maturity(
            full_name="grafana/grafana",
            collected_at="2026-12-18T10:00:00Z",
            stars=78007,
            created_at="2013-12-11T00:00:00Z",
            pushed_at="2026-12-18T09:00:00Z",
            commits_total=70000,
            commits_weeks=tuple(range(1, 53)),
            releases_12m=106,
        )
    )
    store.close()
    english = client.get("/repos/grafana/grafana?lang=en").text
    assert "Commits in the last 4 full weeks" in english
    assert "78,007" in english
    assert "últimas" not in english
    portuguese = client.get("/repos/grafana/grafana?lang=pt").text
    assert "Commits nas últimas 4 semanas completas" in portuguese


def test_the_social_preview_follows_the_language(client):
    assert "/og.png?lang=en" in client.get("/?lang=en").text
    english = client.get("/og.png?lang=en")
    assert english.content.startswith(b"\x89PNG")
    assert english.content != client.get("/og.png").content
