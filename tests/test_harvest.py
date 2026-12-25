"""The harvest trusts GitHub for facts, and the model for nothing it can check."""

import importlib.util
from pathlib import Path

import pytest

from rb import assist
from rb.catalog import Catalog
from rb.i18n import CATEGORY_LABELS

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("harvest", ROOT / "bin" / "harvest.py")
harvest = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(harvest)

GOOD = {"verdict": "add", "reason": "ok", "replaces": "Notion", "category": "docs", "fit": 9, "quality": 8,
        "pt": "Escreve notas.", "en": "Writes notes.", "asks_pt": ["app de notas"], "asks_en": ["notes app"]}


def _facts(**changes):
    return {"full_name": "acme/widget-x", "stars": 5000, "closed": False, "pushed_at": "2999-01-01T00:00:00Z", "license": "MIT"} | changes


def test_every_category_has_a_name_for_the_reader():
    assert set(harvest.CATEGORIES) <= set(CATEGORY_LABELS)


@pytest.mark.parametrize("changes", [
    {"stars": 999}, {"closed": True}, {"pushed_at": "2020-01-01T00:00:00Z"}, {"license": "NOASSERTION"},
    {"license": "BUSL-1.1"}, {"license": ""}, {"full_name": "acme/awesome-things"}, {"full_name": "Grafana/Grafana"}, {"gone": True}])
def test_what_github_says_can_stop_a_project(changes):
    assert harvest.sift([_facts(**changes)]) == []


def test_a_good_project_goes_on_once():
    assert len(harvest.sift([_facts(), _facts()])) == 1


@pytest.mark.parametrize("changes", [
    {"replaces": ""}, {"category": "nonsense"}, {"en": "See https://x.example"}, {"pt": "<b>oi</b>"}])
def test_an_answer_with_a_bad_field_is_a_refusal(changes):
    assert harvest.checked(GOOD | changes)["verdict"] == "refuse"
    assert harvest.checked(GOOD)["verdict"] == "add"


def test_the_choice_drops_the_weak_and_caps_a_product(tmp_path, monkeypatch):
    monkeypatch.setattr(harvest, "PER_PRODUCT", 2)
    judged, audited = harvest.Lines(tmp_path / "judged.jsonl", "repo"), harvest.Lines(tmp_path / "audited.jsonl", "repo")
    kinds, panel = harvest.Lines(tmp_path / "products.jsonl", "product"), harvest.Lines(tmp_path / "panel.jsonl", "repo")
    kinds.add({"product": "Zzz Product", "kind": "commercial", "name": "Zzz Product"})
    kinds.add({"product": "Libre Thing", "kind": "open", "name": "Libre Thing"})
    for name, score in (("a/one", 95), ("a/two", 80), ("a/three", 70), ("a/weak", 99), ("a/poor", 40), ("zzz-product/app", 99), ("a/open", 99)):
        panel.add({"repo": name, "score": score})
    for name, fit in (("a/one", 9), ("a/two", 8), ("a/three", 7), ("a/weak", 3), ("a/poor", 9), ("zzz-product/app", 9), ("a/open", 9)):
        judged.add({"repo": name, "stars": 2000, **harvest.checked(GOOD | {"fit": fit})})
        audited.add({"repo": name, "ok": True, "replaces": "Libre Thing" if name == "a/open" else "Zzz Product", "category": "docs"})
    assert [row["repo"] for row in harvest.chosen(tmp_path, 10)] == ["a/one", "a/two"]


def test_the_model_reads_the_projects_near_the_request(monkeypatch):
    monkeypatch.setattr(assist, "SHORTLIST", 3)
    repos = [{"full_name": f"acme/thing{n}", "stars": 9000 + n, "description": "a thing"} for n in range(30)]
    repos.append({"full_name": "acme/lens", "stars": 5, "description": "a gallery", "asks": ["organizar minhas fotos"]})
    shelf = assist.Shelf(Catalog(tuple(repos), ""))
    assert "acme/lens" in {repo["full_name"] for repo in shelf.pick("quero guardar fotos")}
    assert "acme/thing0" in {repo["full_name"] for repo in shelf.pick("quero guardar fotos", ["acme/thing0"])}
    assert len(shelf.pick("nada")) == 3
