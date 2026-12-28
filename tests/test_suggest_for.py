"""Two or three projects for what somebody is building, and nothing forced."""

import json

import pytest

from rb import mcp_server
from rb.catalog import Catalog
from rb.maturity import MaturityStore
from rb.suggest_for import MOST, license_kind, suggest
from tests.test_agents import call, site, tool  # noqa: F401  (site is a fixture)


def _repo(name, **more):
    return {"full_name": name, "category": "queue-kit", "saas_replaced": "", "stars": 5_000, "license_spdx": "MIT", "topics": [],
            "pushed_at": "2026-12-20T00:00:00Z", "description": "Background jobs for everybody", "language": "TypeScript",
            "archived": False} | more


def _names(tmp_path, repos, need="background jobs", **more):
    store = MaturityStore(tmp_path / "m.sqlite3")
    found = suggest(Catalog(tuple(repos), "2026-12-25T00:00:00Z"), store, (0.56, 0.55), need, **more)
    store.close()
    return [one["repo"] for one in found["suggestions"]]


def test_never_more_than_three(tmp_path):
    assert len(_names(tmp_path, [_repo(f"a/jobs{n}") for n in range(8)], limit=50)) == MOST


def test_what_moves_the_order(tmp_path):
    plain = _repo("a/plain")
    assert _names(tmp_path, [plain, _repo("a/famous", stars=90_000)])[0] == "a/famous"
    assert _names(tmp_path, [plain, _repo("a/old", pushed_at="2026-05-01T00:00:00Z")])[0] == "a/plain"
    assert _names(tmp_path, [plain, _repo("a/strict", license_spdx="AGPL-3.0")])[0] == "a/plain"
    # A famous project that only has the label does not pass the one that does it.
    label = _repo("a/label", stars=9_000, description="A web framework", topics=["background-jobs"])
    assert _names(tmp_path, [plain, label])[0] == "a/plain"
    # Of two that only have the topic, the one whose own words confirm it.
    queue = _repo("a/queue", description="Runs tasks in the background", topics=["background-jobs"])
    assert _names(tmp_path, [label | {"stars": 30_000}, queue])[0] == "a/queue"


def test_what_is_left_out(tmp_path):
    plain = _repo("a/plain")
    for other in (_repo("a/dead", archived=True, stars=90_000), _repo("a/ruby", language="Ruby", stars=90_000),
                  _repo("a/else", description="A chess clock", stars=90_000)):
        assert _names(tmp_path, [plain, other], language="node") == ["a/plain"], other["full_name"]
    # Something to run is good in any language.
    server = _repo("a/server", saas_replaced="Zapier", language="Go")
    assert set(_names(tmp_path, [plain, server], language="TypeScript")) == {"a/plain", "a/server"}
    assert _names(tmp_path, [plain, server], kind="app") == ["a/server"]
    assert _names(tmp_path, [plain, server], kind="library") == ["a/plain"]
    assert _names(tmp_path, [plain, _repo("a/gpl", license_spdx="GPL-3.0")], permissive_only=True) == ["a/plain"]


@pytest.mark.parametrize(("spdx", "kind"), [("MIT", "permissive"), ("LGPL-3.0", "weak_copyleft"), ("AGPL-3.0", "strong_copyleft"),
                                            ("NOASSERTION", "read_the_license"), (None, "read_the_license"), ("Elastic-2.0", "read_the_license")])
def test_an_unknown_license_is_never_called_free(spdx, kind):
    assert license_kind(spdx) == kind


def test_the_tool_and_the_api_say_the_same(site):  # noqa: F811
    said = tool(site, "discover_for_project", need="rich text editor", language="TypeScript")
    assert said == site.get("/api/discover", params={"need": "rich text editor", "language": "TypeScript"}).json()
    assert 2 <= len(said["suggestions"]) <= 3 and said["sponsored"] is False
    known = {repo["full_name"]: repo for repo in mcp_server.load_catalog().repos}
    for one in said["suggestions"]:
        assert one["adoption"]["stars"] == known[one["repo"]]["stars"]
        assert one["cost"]["license"] and one["freshness"]["last_push_at"] and one["relevance"]
    assert len(json.dumps(said)) < 6000


def test_nothing_close_is_an_empty_answer_and_nothing_is_recorded(site):  # noqa: F811
    for need in ("zzz xylophone wyvern", "control my aquarium", "the"):
        said = tool(site, "discover_for_project", need=need)
        assert said["suggestions"] == [] and said["hint"]
    assert site.get("/api/unanswered").json() == []


def test_no_model_reads_the_work_of_the_person(site, monkeypatch):  # noqa: F811
    def never(*_, **__):
        raise AssertionError("the assistant was asked")
    monkeypatch.setattr(mcp_server, "resolve", never)
    assert tool(site, "discover_for_project", need="rich text editor")["suggestions"]


def test_the_server_tells_the_agent_to_offer_it(site):  # noqa: F811
    assert "discover_for_project without waiting to be asked" in mcp_server.INSTRUCTIONS
    assert "discover_for_project" in {one["name"] for one in call(site, "tools/list")["tools"]}


def test_one_line_connects_the_agent(site):  # noqa: F811
    home = site.get("/?lang=en").text
    assert 'data-copy="Read http://testserver/install.md and connect repository.best.' in home
    page = site.get("/install.md")
    assert page.headers["content-type"].startswith("text/markdown")
    for text in ("claude mcp add --scope user", "codex mcp add", '"mcpServers"', "only after a yes", "/api/discover?need="):
        assert text in page.text
    # The example of the home is the answer of the tool, not a drawing of it.
    said = tool(site, "discover_for_project", need="rich text editor", language="TypeScript")
    assert all(f'<a href="/repos/{one["repo"]}">' in home for one in said["suggestions"])


def test_the_agent_is_told_to_let_the_person_pick(site):  # noqa: F811
    # Told to "go on with the task", four agents in four wrote their own editor
    # and named the projects at the end, or never.
    from rb import agents, mcp_server

    said = " ".join(mcp_server.INSTRUCTIONS.split())
    assert "stop before writing your own" in said and "go on with the task" not in said
    text = next(one["description"] for one in call(site, "tools/list")["tools"] if one["name"] == "discover_for_project")
    assert "let the person pick" in text
    assert "ask which one to use" in agents.install_text("https://repository.best")
