"""What a project needs to run: only what the author wrote, and where."""

import json
import re
from pathlib import Path

import pytest

from rb import hardware, model_widget
from rb.i18n import set_language

SEED = json.loads((Path(__file__).resolve().parents[1] / "data" / "seed" / "hardware.json").read_text(encoding="utf-8"))
SAID = [(name, key, needs[key]) for name, needs in SEED["repos"].items() for key in (*hardware.AMOUNTS, "gpu", "ai") if needs.get(key)]
URL = "https://github.com/o/r"


@pytest.fixture(autouse=True)
def portuguese():
    set_language("pt")
    yield
    set_language("pt")


def test_every_published_fact_has_its_sentence_and_its_page():
    assert len(SAID) > 500
    for name, key, one in SAID:
        assert one["quote"].strip() and one["url"].startswith("https://"), (name, key)
        if key in hardware.AMOUNTS:
            numbers = [float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", one["quote"])]
            assert any(abs(n * unit - one["gb"]) < max(.01, one["gb"] * .03) for n in numbers for unit in (1, 1024, 1000, 1 / 1024, 1 / 1000)), (name, key, one)


@pytest.mark.parametrize(("gb", "text"), [(4.0, "4 GB"), (1.5, "1,5 GB"), (0.5, "512 MB"), (0.098, "100 MB"), (0.244, "250 MB"), (2048.0, "2.048 GB")])
def test_sizes_read_as_a_person_writes_them(gb, text):
    assert hardware.size(gb) == text


def test_what_was_not_said_is_told_as_not_said():
    page = hardware.section("o/r", needs={"no_gpu_word": True})
    assert "o autor não informa" in page and "a documentação não pede" in page
    assert "GB" not in page and "tokens/s" not in page
    assert hardware.section("o/r", piece=True, needs={"no_gpu_word": True}) == ""
    assert hardware.section("nobody/read-this") == ""


def test_the_models_show_only_where_the_person_chooses_one():
    ai = {"need": "optional", "tasks": ["chat"], "quote": "Works with Ollama", "url": URL}
    chosen = hardware.section("o/r", needs={"ai": {**ai, "model": "choose"}})
    assert "Qual modelo de IA cabe" in chosen and "bestmodel.run/m/" in chosen and 'href="#modelo-local"' in chosen
    own = hardware.section("o/r", needs={"ai": {**ai, "model": "own"}})
    assert "Qual modelo de IA cabe" not in own and "bestmodel.run" in own


def test_a_sentence_of_the_author_cannot_become_markup():
    needs = {"ram_min": {"gb": 4, "quote": '**4 GB** <img src=x onerror=alert(1)> & "more"', "url": URL}}
    page = hardware.section("o/r", needs=needs)
    assert "<img" not in page and "mínimo 4 GB" in page


def test_a_project_that_accepts_a_model_gets_the_question_of_the_machine():
    chooses = [name for name, needs in SEED["repos"].items() if hardware.picks_model(needs)]
    assert len(chooses) > 50 and all(model_widget.entry_for(name) for name in chooses)
    assert model_widget.entry_for("nobody/read-this") is None


def test_facts_for_an_agent_keep_the_silence_as_null():
    silent = next(name for name, needs in SEED["repos"].items() if set(needs) <= {"no_gpu_word"})
    facts = hardware.facts(silent)
    assert facts["ram_min_gb"] is None and facts["local_ai"] is None and facts["sources"] == []
    assert hardware.facts("nobody/read-this") is None
