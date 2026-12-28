"""What an agent gets: the tools over the real protocol, and the same numbers
on every page."""

import json
import re

import pytest
from fastapi.testclient import TestClient

from rb import maturity, mcp_server

HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
ONE, TWO, THREE = "toeverything/AFFiNE", "AppFlowy-IO/AppFlowy", "outline/outline"


def _record(name, stars, **more):
    return maturity.Maturity(**{
        "full_name": name, "collected_at": "2099-01-05T00:00:00Z", "stars": stars, "forks": 1, "watchers": 1, "open_issues": 1,
        "created_at": "2024-01-01T00:00:00Z", "pushed_at": "2099-01-04T00:00:00Z", "commits_total": 900,
        "commits_weeks": (1, 1, 1, 1, 5, 5, 5, 5, 99), "prs_open": 10, "prs_closed": 100,
        "merged_months": (("2099-01", 3, 1.0), ("2098-12", 20, 8.0), ("2098-11", 20, 6.0)),
        "contributors_total": 30, "top_contributor": "ana", "top_contributor_share": 0.25, "releases_total": 5,
        "releases_12m": 4, "last_release_at": "2099-01-01T00:00:00Z"} | more)


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.setenv("RB_WALL_DB_PATH", str(tmp_path / "wall.sqlite3"))
    monkeypatch.setenv("RB_MATURITY_DB", str(tmp_path / "maturity.sqlite3"))
    monkeypatch.delenv("RB_PUBLIC_URL", raising=False)
    store = maturity.MaturityStore(tmp_path / "maturity.sqlite3")
    store.save(_record(ONE, 1_234_567))
    store.save(_record(TWO, 7_654_321, top_contributor_share=0.5, prs_open=1))
    store.save(_record(THREE, 222_333))
    store.save_star_weeks(ONE, [(f"2098-{month:02}-01", 10 * month) for month in range(1, 11)])
    store.close()
    monkeypatch.setattr(mcp_server, "_stars_next", 0.0)
    from rb.api import create_app

    with TestClient(create_app()) as client:
        yield client
    # The catalog is shared by the process: the next test reads its own stars.
    monkeypatch.setenv("RB_MATURITY_DB", str(tmp_path / "none.sqlite3"))
    mcp_server.load_catalog()


def call(client, method, **params):
    start = client.post("/mcp", headers=HEADERS, json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}})
    reply = client.post("/mcp", headers=HEADERS | {"mcp-session-id": start.headers["mcp-session-id"]},
                        json={"jsonrpc": "2.0", "id": 2, "method": method, "params": params})
    line = next(line for line in reply.text.splitlines() if line.startswith("data:"))
    return json.loads(line[5:])["result"]


def tool(client, name, **arguments):
    result = call(client, "tools/call", name=name, arguments=arguments)
    assert result["isError"] is False, result
    return json.loads(result["content"][0]["text"])


def test_every_tool_says_what_it_does_and_what_it_takes(site):
    tools = {one["name"]: one for one in call(site, "tools/list")["tools"]}
    assert set(tools) == {"discover_for_project", "search_repositories", "get_repository_health", "compare_repositories", "list_fusions",
                          "list_pre_fusions", "list_unanswered", "suggest_repository"}
    assert set(tools["search_repositories"]["inputSchema"]["properties"]) == {"query", "limit"}
    assert tools["search_repositories"]["inputSchema"]["required"] == ["query"]
    assert tools["compare_repositories"]["inputSchema"]["properties"]["repos"]["type"] == "array"
    assert "required" not in tools["list_fusions"]["inputSchema"]
    assert all(len(one["description"]) > 60 for one in tools.values())


def test_a_search_brings_the_health_in_few_words(site):
    found = tool(site, "search_repositories", query="alternative to notion", limit=2)
    assert found["verdict"] == "MATCH" and len(found["candidates"]) <= 2
    assert {"repo", "url", "stars", "license", "status"} <= set(found["primary"])
    assert found["primary"]["repo"] not in [one["repo"] for one in found["candidates"]]
    assert len(json.dumps(found)) < 6000
    assert tool(site, "search_repositories", query="zzz xylophone wyvern 99")["verdict"] == "GAP"
    assert len(tool(site, "search_repositories", query="alternative to notion", limit=-5)["candidates"]) <= 1


def test_the_health_of_one_project(site):
    seen = tool(site, "get_repository_health", repo=ONE.lower())
    assert seen["repo"] == ONE and seen["url"] == f"https://repository.best/repos/{ONE}"
    # The week in progress is out: 99 commits and the last stars are not counted.
    assert (seen["commits_last_4_weeks"], seen["commits_previous_4_weeks"]) == (20, 4)
    assert (seen["stars_last_4_weeks"], seen["stars_previous_4_weeks"]) == (300, 140)
    assert seen["pr_backlog_days"] == 15.2 and seen["top_contributor_share_pct"] == 25 and seen["pr_merge_median_hours"] == 8
    assert seen["status"] == "active" and seen["category"] and seen["license"] and seen["measured_at"].startswith("2099")
    # Nobody read the weeks of stars of the other one: that is not a zero.
    assert tool(site, "get_repository_health", repo=TWO)["stars_last_4_weeks"] is None


def test_a_project_that_was_not_measured_says_so(site):
    seen = tool(site, "get_repository_health", repo="n8n-io/n8n")
    assert seen["status"] == "not_measured" and seen["measured_at"] is None and seen["stars"] > 0


def test_a_project_nobody_knows(site):
    seen = tool(site, "get_repository_health", repo="somebody/affine")
    assert seen["error"] == "not_in_catalog" and ONE in seen["similar"]
    assert tool(site, "compare_repositories", repos=[ONE, "no/thing"])["error"] == "not_in_catalog"
    assert tool(site, "get_repository_health", repo="")["error"] == "not_in_catalog"


@pytest.mark.parametrize("names", [(ONE, TWO), (ONE, TWO, THREE)])
def test_two_and_three_projects_side_by_side(site, names):
    seen = tool(site, "compare_repositories", repos=list(names))
    assert [one["repo"] for one in seen["repos"]] == list(names) and all("license" in one for one in seen["repos"])
    assert seen["leaders"]["stars"] == [TWO] and seen["leaders"]["pr_backlog_days"] == [TWO]
    assert TWO not in seen["leaders"]["top_contributor_share_pct"] and "contributors" not in seen["leaders"]
    page = site.get(seen["url"].removeprefix("https://repository.best"))
    assert page.status_code == 200 and all(name in page.text for name in names)


@pytest.mark.parametrize("names", [[], [ONE], [ONE, ONE.upper()], [ONE, TWO, THREE, "n8n-io/n8n"]])
def test_a_comparison_needs_two_or_three(site, names):
    assert tool(site, "compare_repositories", repos=names)["error"] == "wrong_count"


def test_the_fusions_and_the_ones_about_a_request(site):
    every = tool(site, "list_fusions")
    assert every["count"] == len(every["fusions"]) > 0 and {"intent", "repos", "how", "status"} <= set(every["fusions"][0])
    some = tool(site, "list_fusions", query="coding agents memory")
    assert "akitaonrails/ai-memory" in some["fusions"][0]["repos"]
    assert tool(site, "list_fusions", query="xylophone")["count"] == 0


def test_the_wall_hides_what_is_not_public_and_what_has_an_answer(site):
    for query in ("world cup sticker trading app", "write to ana@example.com", "alternative to notion"):
        mcp_server.get_wall().record(query)
    seen = tool(site, "list_unanswered", limit=10)
    assert [one["query"] for one in seen["queries"]] == ["world cup sticker trading app"]


def _stars(text):
    return {int(re.sub(r"\D", "", one)) for one in re.findall(r"([\d.]+) estrelas", text)}


def test_every_page_shows_the_same_stars(site):
    category = next(repo["category"] for repo in mcp_server.load_catalog().repos if repo["full_name"] == ONE)
    for path in (f"/repos/{ONE}", f"/compare?a={ONE}&b={TWO}", "/search?q=notion", "/alternatives/notion", f"/categories/{category}"):
        joiner = "&" if "?" in path else "?"
        assert "1.234.567" in site.get(f"{path}{joiner}lang=pt").text, path
    assert "1.234.567" in site.get(f"/compare?a={ONE}&b={TWO}&c={THREE}&lang=pt").text
    assert site.get(f"/api/repos/{ONE}").json()["stars"] == 1_234_567
    assert tool(site, "get_repository_health", repo=ONE)["stars"] == 1_234_567


def test_the_newest_reading_of_the_stars_wins(site, tmp_path, monkeypatch):
    """An old collection of the charts does not undo a fresh catalog."""
    store = maturity.MaturityStore(tmp_path / "old.sqlite3")
    store.save(_record(ONE, 5, collected_at="2020-01-01T00:00:00Z"))
    store.close()
    monkeypatch.setenv("RB_MATURITY_DB", str(tmp_path / "old.sqlite3"))
    stars = site.get(f"/api/repos/{ONE}").json()["stars"]
    assert stars not in (5, 1_234_567)
    page = site.get(f"/repos/{ONE}?lang=pt").text
    assert f"{stars:,}".replace(",", ".") in page and not re.search(r">5 estrelas", page)


def test_the_comparison_has_the_license_and_a_field_to_search(site):
    for path in (f"/compare?a={ONE}&b={TWO}", f"/compare?a={ONE}&b={TWO}&c={THREE}"):
        page = site.get(path + "&lang=pt").text
        assert '<th scope="row">Licença</th>' in page and "AGPL-3.0" in page
        assert "<select" not in page and "data-names" in page and len(page) < 200_000
    found = site.get("/api/repos", params={"q": "affine"}).json()
    assert found[0]["full_name"] == ONE and len(found) <= 10
    # A name typed in another case, or without the owner, still opens.
    assert "Número a número" in site.get("/compare?a=toeverything/affine&b=appflowy&lang=pt").text
    lost = site.get("/compare", params={"a": "<b>x</b>/y", "b": ONE, "lang": "pt"}).text
    assert "O catálogo não tem" in lost and "<b>x</b>" not in lost and f'value="{ONE}"' in lost


def test_the_widget_opens_on_any_site(site):
    mcp_server.get_wall().record("world cup sticker trading app")
    reply = site.get("/embed/mural")
    assert reply.status_code == 200 and "world cup sticker trading app" in reply.text
    assert reply.headers["content-security-policy"] == "frame-ancestors *" and "x-frame-options" not in reply.headers
    for language in ("pt", "en"):
        page = site.get(f"/embed?lang={language}").text
        assert f'src="http://testserver/embed/mural?lang={language}"' in page
    assert site.get("/embed/mural?lang=pt").text.count('lang="pt-BR"') == 1


def test_the_documentation_has_only_the_api(site):
    paths = site.get("/openapi.json").json()["paths"]
    assert set(paths) == {"/api/health", "/api/search", "/api/discover", "/api/repos", "/api/repos/{owner}/{name}", "/api/unanswered", "/api/fusions", "/api/pre-fusions"}


@pytest.mark.parametrize("language", ["pt", "en"])
def test_the_home_and_the_page_of_agents_have_the_commands(site, language):
    for path in ("/", "/agents"):
        page = site.get(f"{path}?lang={language}").text
        for command in ("claude mcp add --scope user --transport http repository-best http://testserver/mcp",
                        "codex mcp add repository-best --url http://testserver/mcp", "mcpServers"):
            assert command in page
        assert page.count("data-copy=") >= 3 and 'href="/llms.txt"' in page and 'href="/docs"' in page and 'href="/agents"' in page


@pytest.mark.parametrize("language", ["pt", "en"])
def test_no_long_dash_in_our_own_words(site, language):
    for path in ("/", "/agents", "/install.md", "/embed", "/compare", "/unanswered", "/fusions", "/pre-fusions", "/pre-fusions/new", "/suggest", "/llms.txt"):
        assert "—" not in re.sub(r"<(script|style)>.*?</\1>", "", site.get(f"{path}?lang={language}").text, flags=re.S), path


def test_the_cards_of_the_home_say_whose_project_it_is(site):
    names = re.findall(r'<span class="names small muted">(.*?)</span></a>', site.get("/").text)
    assert names and all("/" in one for card in names for one in re.findall(r"<span>([^<]*)", card))


def test_what_a_project_takes_is_in_the_language_of_the_reader(site):
    assert "arquivos pdf" in site.get("/repos/Stirling-Tools/Stirling-PDF?lang=pt").text.lower()
    assert "pdf files" in site.get("/repos/Stirling-Tools/Stirling-PDF?lang=en").text.lower()


def test_llms_txt_tells_every_tool(site):
    for language in ("pt", "en"):
        text = site.get(f"/llms.txt?lang={language}").text
        assert all(name in text for name in ("get_repository_health", "compare_repositories", "list_fusions", "list_pre_fusions", "search_repositories", "list_unanswered", "discover_for_project"))
