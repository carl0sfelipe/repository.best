"""Tests of the contribution tool and of the fusions page."""

import importlib.util
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
HOW = "Service A calls the HTTP API of service B and stores the answer in its own database."


@pytest.fixture
def contrib(tmp_path, monkeypatch):
    """The tool, working on an empty set of proposals and the real seed list."""
    spec = importlib.util.spec_from_file_location("contrib", ROOT / "bin" / "contrib.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module, "REPOS", tmp_path / "repos")
    monkeypatch.setattr(module, "FUSIONS", tmp_path / "fusions")
    monkeypatch.setattr(module, "BUILDS", tmp_path / "builds")
    monkeypatch.setattr(module, "PREFUSIONS", tmp_path / "prefusions")
    return module


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("RB_WALL_DB_PATH", str(tmp_path / "wall.sqlite3"))
    monkeypatch.setenv("RB_MATURITY_DB", str(tmp_path / "maturity.sqlite3"))
    from rb.api import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


def test_the_proposals_of_the_repository_are_valid():
    spec = importlib.util.spec_from_file_location("contrib_real", ROOT / "bin" / "contrib.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.validate()[0] == []


def test_a_repository_and_a_fusion_with_it(contrib):
    assert contrib.main(["add-repo", "acme/notes", "--category", "docs", "--replaces", "Notion"]) == 0
    assert contrib.main(["add-fusion", "--intent", "notes that trigger automations",
                         "--repos", "acme/notes", "n8n-io/n8n", "--how", HOW]) == 0
    assert (contrib.REPOS / "acme__notes.json").is_file()


@pytest.mark.parametrize("repo", ["n8n-io/n8n", "N8N-IO/N8N", "../etc/passwd", "acme", "a/b c"])
def test_known_and_malformed_repositories_are_refused(contrib, repo):
    assert contrib.main(["add-repo", repo, "--category", "docs", "--replaces", "Notion"]) == 1


def test_a_fusion_needs_known_repositories_and_proof(contrib):
    base = ["add-fusion", "--intent", "some useful intent", "--how", HOW, "--repos", "n8n-io/n8n"]
    assert contrib.main(base + ["grafana/grafana", "--status", "working"]) == 1
    assert contrib.main(base + ["n8n-io/n8n"]) == 1
    assert contrib.main(base + ["grafana/grafana", "--proof", "javascript:alert(1)"]) == 1
    assert contrib.main(base + ["nobody/unknown"]) == 1


def test_an_issue_form_becomes_a_file(contrib):
    contrib.from_issue("### Repository\r\n\r\nhttps://github.com/acme/notes\r\n\r\n### Category\n\ndocs\n\n### Replaces\n\nNotion\n")
    assert json.loads((contrib.REPOS / "acme__notes.json").read_text())["repo"] == "acme/notes"
    contrib.from_issue(f"### Intent\n\ncharts from my automations\n\n### First repository\n\nn8n-io/n8n\n\n"
                       f"### Second repository\n\ngrafana/grafana\n\n### How they connect\n\n{HOW}\n\n### Proof\n\n_No response_\n")
    assert json.loads((contrib.FUSIONS / "charts-from-my-automations.json").read_text())["status"] == "idea"
    with pytest.raises(contrib.Problem):
        contrib.from_issue("free text; $(touch pwned)")


def test_a_build_is_announced_with_the_form(contrib):
    contrib.from_issue("### What it does\n\nturn recordings into tasks\n\n### Your repository\n\nhttps://github.com/acme/tasks\n")
    assert json.loads((contrib.BUILDS / "acme__tasks.json").read_text())["intent"] == "turn recordings into tasks"
    assert contrib.main(["add-build", "acme/other", "--intent", "short"]) == 1


def test_the_fusions_are_served_by_the_api_and_the_site(client):
    fusions = client.get("/api/fusions").json()
    assert fusions and all(len(fusion["repos"]) == 2 for fusion in fusions)
    page = client.get("/fusions")
    assert page.status_code == 200 and fusions[0]["intent_pt"] in page.text


def test_the_text_of_a_contributor_is_escaped():
    from rb.fusions import render_fusions

    page = render_fusions([{"intent": "<img src=x>", "repos": ["a/b", "c/d"], "how": "<b>x</b>",
                            "status": "working", "proof": "javascript:alert(1)"}])
    assert "<img src=x>" not in page and "<b>x</b>" not in page and "javascript:alert" not in page


def test_github_is_asked_only_about_what_it_did_not_confirm_yet(contrib, tmp_path, monkeypatch):
    rows = [
        {"full_name": "One/Alive", "archived": False, "license_spdx": "MIT"},
        {"full_name": "two/archived", "archived": True, "license_spdx": "MIT"},
        {"full_name": "three/no-licence", "archived": False, "license_spdx": None},
    ]
    monkeypatch.setattr(contrib, "SEED", tmp_path / "repos.tsv")
    (tmp_path / "repos.json").write_text(json.dumps({"repos": rows}), encoding="utf-8")
    assert contrib.read_from_github() == {"one/alive"}
