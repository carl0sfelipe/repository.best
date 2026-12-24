"""The search answers what was asked, however it is said (see bin/mutate-intents.py)."""
import importlib.util
from pathlib import Path

import pytest

from rb.catalog import Catalog
from rb.search import search_intents

ROOT = Path(__file__).resolve().parent.parent


def repo(name, saas, asks, topics=(), **more):
    return {"full_name": name, "saas_replaced": saas, "category": "c", "topics": list(topics), "asks": list(asks), "stars": 10, "pushed_at": "2026-12-01T00:00:00Z", **more}


CATALOG = Catalog((
    repo("a/calendar", "Google Calendar", ["ad free calendar android"]),
    repo("b/music", "YouTube Music", ["ad free music player", "music for android"], ["android", "calendar-widget"], stars=9000),
    repo("c/monitor", "Datadog", ["monitor servers"], ["monitoring"]),
    repo("d/uptime", "Pingdom", ["monitor servers from outside"], ["monitoring"]),
    repo("e/notes", "Evernote", ["guardar notas", "store notes"]),
), "2026-12-24T00:00:00Z")


def first(query):
    return search_intents(CATALOG, query, 0.5, 0.5).candidates[0].full_name


def test_words_said_together_win_over_words_spread_and_over_stars():
    assert first("ad free calendar android") == "a/calendar"


@pytest.mark.parametrize("query", ["guardar notas", "salvar notas", "save notes", "como faço para guardar notas de graça?", "NOTAS GUARDAR"])
def test_the_same_request_in_other_words_has_the_same_answer(query):
    assert first(query) == "e/notes"


def test_one_typing_error_is_forgiven_and_a_short_word_is_left_alone():
    assert first("monitro servers") in {"c/monitor", "d/uptime"}
    assert not search_intents(CATALOG, "nots", 0.5, 0.5).candidates


def test_entropy_is_zero_when_steady_and_one_bit_between_two_kinds():
    spec = importlib.util.spec_from_file_location("mutate", ROOT / "bin" / "mutate-intents.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.entropy(["a"] * 4) == 0 and module.entropy(["a", "b"] * 2) == 1


@pytest.mark.parametrize("query", ["quero montar meu terminal", "build my own terminal", "montar meu próprio terminal"])
def test_a_thing_made_of_pieces_is_a_fusion_of_one_of_each(query):
    from rb.intent import answer
    from rb.mcp_server import load_catalog, load_thresholds

    result = answer(load_catalog(), query, *load_thresholds())
    assert result.verdict == "FUSION"
    assert {"ghostty-org/ghostty", "starship/starship", "junegunn/fzf"} <= {one.full_name for one in result.fusion}
