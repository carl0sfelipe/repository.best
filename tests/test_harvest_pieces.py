"""The harvest of pieces and of fusions: what the model says is checked."""

import importlib.util
import json
from pathlib import Path

import pytest

from rb.catalog import Catalog
from rb.intent import Part, answer, judge
from rb.search import search_intents

BIN = Path(__file__).resolve().parent.parent / "bin"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), BIN / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


pieces, fusions = _load("harvest-pieces"), _load("harvest-fusions")

GOOD = {"verdict": "add", "reason": "ok", "category": "speech-kit", "job": "Speech Recognition", "maturity": 9, "reach": 9,
        "pt": "Transforma fala em texto dentro do seu programa.", "en": "Turns speech into text inside your program.",
        "takes": ["audio file"], "gives": ["text"], "joins": ["python", "nonsense"], "asks_pt": ["transcrever fala"], "asks_en": ["transcribe speech"]}


def test_a_good_piece_is_kept_and_an_unknown_way_to_connect_is_dropped():
    advice = pieces.checked(GOOD)
    assert advice["verdict"] == "add" and advice["joins"] == ["python"] and advice["job"] == "speech recognition"


@pytest.mark.parametrize("change", [{"category": "nonsense"}, {"joins": []}, {"job": ""}, {"en": "See https://x.example"}, {"pt": "<b>oi</b>"}])
def test_a_piece_that_is_not_complete_is_refused(change):
    assert pieces.checked(GOOD | change)["verdict"] == "refuse"


def test_every_kind_has_a_name_on_the_site():
    from rb.i18n import CATEGORY_LABELS, EN
    assert set(pieces.KINDS) <= set(CATEGORY_LABELS)
    assert all(CATEGORY_LABELS[kind] in EN for kind in pieces.KINDS)


def test_every_way_to_connect_has_a_name_on_the_site():
    from rb.i18n import EN
    from rb.templates import JOIN_LABELS
    assert set(pieces.JOINS) == set(JOIN_LABELS) and set(JOIN_LABELS.values()) <= set(EN)


def test_evidence_must_be_in_the_page():
    page = "Install it.\nRun `whisper audio.mp3 --output_format srt` to write subtitles."
    assert fusions.quoted("whisper audio.mp3 --output_format srt", page)
    assert not fusions.quoted("whisper audio.mp3 --output_format vtt", page)
    assert not fusions.quoted("Run", page)


def _repo(name: str, saas: str, **more) -> dict:
    return {"full_name": name, "saas_replaced": saas, "category": "x", "stars": 5000, "pushed_at": "2026-12-01T00:00:00Z",
            "topics": [], "description": "", **more}


@pytest.fixture
def small() -> Catalog:
    return Catalog((
        _repo("a/notes", "Notion", description="write notes and wiki pages"),
        _repo("b/hear", "", description="speech recognition library", job="speech recognition"),
    ), "2026-12-20T00:00:00Z")


def test_a_piece_that_does_all_that_was_asked_is_the_answer(small):
    result = answer(small, "speech recognition", 0.54, 0.55)
    assert result.verdict == "MATCH" and result.primary.full_name == "b/hear"
    assert [one.full_name for one in result.candidates] == ["b/hear"] and result.pieces == ()


def test_a_piece_that_does_only_some_of_it_is_not_the_answer(small):
    result = answer(small, "speech recognition for underwater whales", 0.54, 0.55)
    assert result.verdict == "GAP" and result.primary is None


def test_a_part_done_by_a_piece_is_still_missing_a_product(small):
    base = search_intents(small.finished, "speech recognition", 0.54, 0.55)
    alone = judge(small, "q", (Part("fala", "speech", ("b/hear",)),), base, 10)
    assert alone.verdict == "GAP" and alone.parts[0].repos == ("b/hear",)
    both = judge(small, "q", (Part("fala", "speech", ("b/hear",)), Part("notas", "notes", ("a/notes",))), base, 10)
    assert both.verdict == "FUSION" and {one.full_name for one in both.fusion} == {"a/notes", "b/hear"}


def test_a_piece_has_a_kind_and_replaces_nothing():
    contrib = pieces.harvest.contrib
    assert contrib.check_repo({"repo": "b/hear", "category": "speech-kit", "kind": "piece"})
    for wrong in ({"kind": "thing"}, {"kind": "piece", "replaces": "Otter"}, {}):
        with pytest.raises(contrib.Problem):
            contrib.check_repo({"repo": "b/hear", "category": "speech-kit", **wrong})
