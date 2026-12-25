"""What is shared, asked for and voted: the pictures of the links, the offers,
the wall, the recipes, and the two niches of multiplayer and video by code."""

import io
import json
import re

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from rb import maturity, mcp_server, numbers
from rb.templates import plain_text

ONE, TWO, THREE = "toeverything/AFFiNE", "AppFlowy-IO/AppFlowy", "outline/outline"


def _record(name, share=0.25):
    return maturity.Maturity(
        full_name=name, collected_at="2026-12-20T00:00:00Z", stars=1, created_at="2024-01-01T00:00:00Z",
        pushed_at="2026-12-19T00:00:00Z", commits_total=900, commits_weeks=(5,) * 52, prs_open=1, prs_closed=100,
        merged_months=(("2026-12", 3, 1.0), ("2026-11", 20, 8.0), ("2026-10", 20, 6.0)), contributors_total=30,
        top_contributor="ana", top_contributor_share=share, releases_total=5, releases_12m=4, last_release_at="2026-12-01T00:00:00Z")


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.setenv("RB_WALL_DB_PATH", str(tmp_path / "wall.sqlite3"))
    monkeypatch.setenv("RB_MATURITY_DB", str(tmp_path / "maturity.sqlite3"))
    monkeypatch.delenv("RB_PUBLIC_URL", raising=False)
    store = maturity.MaturityStore(tmp_path / "maturity.sqlite3")
    for name in (ONE, TWO, THREE):
        store.save(_record(name))
    store.close()
    from rb.api import create_app

    with TestClient(create_app()) as client:
        yield client


def _meta(page):
    return dict(re.findall(r'<meta (?:property|name)="((?:og|twitter):[a-z]+)" content="([^"]*)"', page))


@pytest.mark.parametrize("path", [
    "/compare", f"/compare?a={ONE}&b={TWO}", f"/compare?a={ONE}&b={TWO}&c={THREE}", f"/compare?a={ONE}&b=n8n-io/n8n", f"/repos/{ONE}"])
@pytest.mark.parametrize("language", ["pt", "en"])
def test_a_shared_link_has_its_whole_card(site, path, language):
    meta = _meta(site.get(f"{path}{'&' if '?' in path else '?'}lang={language}").text)
    assert {"og:title", "og:description", "og:url", "og:type", "og:image", "twitter:card", "twitter:image"} <= set(meta)
    assert meta["twitter:card"] == "summary_large_image" and all(meta.values())
    image = site.get(meta["og:image"].replace("&amp;", "&"))
    assert image.status_code == 200 and image.headers["content-type"] == "image/png"
    assert image.content.startswith(b"\x89PNG") and len(image.content) < 300_000


def test_the_picture_is_of_the_projects_of_the_link(site):
    pages = [f"/og/repo/{ONE}.png", f"/og/repo/{TWO}.png", f"/og/compare.png?a={ONE}&b={TWO}", f"/og/compare.png?a={TWO}&b={ONE}",
             f"/og/compare.png?a={ONE}&b={TWO}&c={THREE}", f"/og/repo/{ONE}.png?lang=en", f"/og/repo/{ONE}.png?lang=pt"]
    pictures = [site.get(page) for page in pages]
    assert all(Image.open(io.BytesIO(one.content)).size == (1200, 630) for one in pictures)
    assert len({one.content for one in pictures}) >= 6
    assert "max-age" in pictures[0].headers["cache-control"]


@pytest.mark.parametrize("path", ["/og/repo/no/thing.png", "/og/compare.png", f"/og/compare.png?a={ONE}", f"/og/compare.png?a={ONE}&b={ONE}"])
def test_there_is_no_picture_of_what_is_not_there(site, path):
    assert site.get(path).status_code == 404


def test_the_same_need_is_counted_once_for_each_address(site):
    entry = mcp_server.get_wall().record("world cup sticker trading app")
    mcp_server.get_wall().record("pokemon card grading by photo")
    mcp_server.get_wall().record("pokemon card grading by photo")
    page = site.get("/unanswered?lang=en").text
    assert "I need this too" in page and "private implementation" in page and page.index("pokemon") < page.index("sticker")

    def vote(address, accept="application/json", **headers):
        return site.post(f"/unanswered/{entry.id}/upvote", headers={"accept": accept, "cf-connecting-ip": address} | headers, follow_redirects=False)

    assert [vote(ip).json()["votes"] for ip in ("1.1.1.1", "1.1.1.1", "2.2.2.2")] == [1, 1, 2]
    plain = vote("3.3.3.3", "text/html")
    assert plain.status_code == 303 and plain.headers["location"] == "/unanswered"
    page = site.get("/unanswered?lang=en").text
    assert "+3" in page and page.index("sticker") < page.index("pokemon")
    # The searches and the votes are two numbers, and the address is not kept.
    row = next(one for one in site.get("/api/unanswered").json() if one["id"] == entry.id)
    assert (row["occurrences"], row["votes"]) == (1, 3)
    assert b"1.1.1.1" not in mcp_server.get_wall().path.read_bytes()
    assert vote("4.4.4.4", **{"sec-fetch-site": "cross-site"}).status_code == 403


def test_a_vote_needs_a_public_request(site):
    hidden = mcp_server.get_wall().record("write to ana@example.com")
    assert site.post(f"/unanswered/{hidden.id}/upvote").status_code == 404 and site.post("/unanswered/9999/upvote").status_code == 404


def test_the_offers_of_a_project(site, monkeypatch):
    page = site.get("/repos/n8n-io/n8n?lang=pt").text
    assert "Quer n8n rodando na sua empresa?" in page and "links de afiliado" not in page
    monkeypatch.setenv("RB_DEPLOY_HETZNER_URL", "https://example.com/h")
    monkeypatch.setenv("RB_DEPLOY_RAILWAY_URL", "javascript:alert(1)")
    page = site.get("/repos/n8n-io/n8n?lang=pt").text
    assert 'href="https://example.com/h" rel="sponsored noopener"' in page and "Railway" not in page
    # A library does not run on a server of its own.
    assert "links de afiliado" not in site.get("/repos/yjs/yjs?lang=pt").text


@pytest.mark.parametrize(("share", "said"), [
    (0.75, "depende muito de uma pessoa"), (0.749, "mantenedor principal forte"), (0.45, "mantenedor principal forte"),
    (0.402, "bem distribuída"), (0.05, "bem distribuída")])
def test_the_weight_of_one_person(site, tmp_path, share, said):
    store = maturity.MaturityStore(tmp_path / "maturity.sqlite3")
    store.save(_record(ONE, share))
    store.close()
    page = site.get(f"/repos/{ONE}?lang=pt").text
    told = [one for one in ("depende muito de uma pessoa", "mantenedor principal forte", "bem distribuída") if one in page]
    assert told == [said]
    site.get(f"/repos/{ONE}?lang=en")


def _first(query, how_many=3):
    found = mcp_server.search(query)
    return found["verdict"], [one["full_name"] for one in found["candidates"]][:how_many]


@pytest.mark.parametrize("query", ["remotion", "Remotion", "remotion-dev/remotion"])
def test_a_project_asked_for_by_its_name_comes_first(query):
    verdict, names = _first(query, 5)
    assert verdict == "MATCH" and names[0] == "remotion-dev/remotion" and "rustdesk/rustdesk" not in names


@pytest.mark.parametrize(("query", "name"), [("yjs", "yjs/yjs"), ("claude mem", "thedotmack/claude-mem"), ("manim", "ManimCommunity/manim")])
def test_a_library_asked_for_by_its_name_is_an_answer(query, name):
    verdict, names = _first(query)
    assert verdict == "MATCH" and names[0] == name


def test_a_common_word_is_not_the_name_of_a_library():
    from rb.intent import named_piece

    catalog = mcp_server.load_catalog()
    assert named_piece(catalog, "time") is None and named_piece(catalog, "image") is None


@pytest.mark.parametrize("query", ["realtime multiplayer", "real-time multiplayer", "multiplayer stack", "multiplayer game server", "servidor multiplayer"])
def test_multiplayer_has_an_answer(query):
    verdict, names = _first(query, 7)
    assert verdict == "MATCH" and names[0] == "colyseus/colyseus"
    assert {"heroiclabs/nakama", "clockworklabs/SpacetimeDB", "partykit/partykit", "rivet-dev/rivet", "MirrorNetworking/Mirror", "yjs/yjs"} <= set(names)


def test_collaboration_has_an_answer():
    assert _first("realtime collaboration", 1) == ("MATCH", ["yjs/yjs"])


@pytest.mark.parametrize(("query", "first"), [
    ("3d explainers", "doorlessai/explainer-video"), ("3d explainer video", "doorlessai/explainer-video"),
    ("video with claude", "heygen-com/hyperframes"), ("claude video", "heygen-com/hyperframes"),
    ("code video", "remotion-dev/remotion"), ("video as code", "remotion-dev/remotion"), ("vídeo com código", "remotion-dev/remotion")])
def test_video_by_code_has_an_answer(query, first):
    verdict, names = _first(query, 8)
    assert verdict == "MATCH" and names[0] == first
    assert {"doorlessai/explainer-video", "heygen-com/hyperframes", "remotion-dev/remotion", "ManimCommunity/manim", "Vincentwei1021/video-shotcraft"} <= set(names)


@pytest.mark.parametrize("query", ["editor de vídeo com código aberto", "open source code video editor", "download video with code"])
def test_other_requests_with_the_same_words_are_not_video_by_code(query):
    assert _first(query, 1)[1] != ["remotion-dev/remotion"]


def test_nobody_replaces_a_product_that_is_open(site):
    page = site.get("/search?q=ai+memory&lang=pt").text
    assert "supermemoryai/supermemory" in page and "alternativa à nuvem do Supermemory" in page and "substitui Supermemory" not in page


def test_every_card_says_the_language_of_the_project(site):
    page = site.get("/search?q=multiplayer+stack&lang=pt").text
    assert {"TypeScript", "Go", "Rust", "C#"} <= set(re.findall(r'badge--lang">([^<]+)<', page))
    assert mcp_server.health_of("yjs/yjs")["language"] == "JavaScript"
    assert '<th scope="row">Linguagem</th>' in site.get(f"/compare?a={ONE}&b={TWO}&lang=pt").text


def test_the_words_of_a_project_have_no_pictures():
    assert plain_text("🎥      Make videos :sparkles: with React — fast ⚔️ 👨‍👩‍👧") == "Make videos with React, fast"
    assert plain_text("Café ™ 10–20 C++ «ok» 日本語") == "Café ™ 10–20 C++ «ok» 日本語"


def test_the_comparison_is_in_the_language_of_the_reader(site, tmp_path):
    store = maturity.MaturityStore(tmp_path / "maturity.sqlite3")
    store.save(_record("remotion-dev/remotion"))
    store.close()
    page = site.get(f"/compare?a=remotion-dev/remotion&b={ONE}&lang=pt").text
    assert "Cria vídeos por código" in page and "🎥" not in page and "Make videos" not in page


def test_the_recent_projects_have_a_summary_in_the_two_languages():
    for repo in mcp_server.load_catalog().repos:
        assert repo.get("summary_pt") or repo.get("descricao_curta"), repo["full_name"]


def test_no_category_of_the_home_is_a_bare_slug(site):
    page = site.get("/?lang=pt").text
    assert "Saúde e exercícios" in page and "CAD e projeto 3D" in page
    for slug in ("devtools", "cad", "health"):
        assert f"<strong>{slug}" not in page
    assert site.get("/categories/devtools", follow_redirects=False).headers["location"] == "/categories/dev-tools"


def test_the_agents_page_proves_that_it_works(site):
    for path in ("/agents", "/"):
        assert "claude mcp add --scope user --transport http repository-best http://testserver/mcp" in site.get(path).text
    page = site.get("/agents?lang=en").text
    assert "claude mcp list" in page and "codex mcp list" in page
    sample = json.loads(re.search(r"What your agent gets.*?<code>(\{.*?\})</code>", page, re.S)[1].replace("&quot;", '"'))
    seen = mcp_server.health_of("remotion-dev/remotion")
    assert sample["repo"] == "remotion-dev/remotion" and all(seen[key] == value for key, value in sample.items())


def test_each_recipe_says_its_state_and_how_to_run_it(site):
    for language in ("pt", "en"):
        page = site.get(f"/fusions?lang={language}").text
        cards = page.count('class="recipe"')
        assert cards == len(site.get("/api/fusions").json()) >= 5 and page.count("llms.surf</a>") >= cards
    assert "Lightricks/LTX-2" in page and "colyseus/colyseus" in page


def test_a_recipe_with_a_template_is_told_apart():
    from rb.fusions import fusion_cards

    base = {"intent": "join two things", "repos": [ONE, TWO], "how": "one calls the other", "proof": "https://example.com/p"}
    ready = fusion_cards([base | {"status": "starter-kit", "kit": "https://example.com/kit"}])
    assert "starter kit" in ready and 'href="https://example.com/kit"' in ready and "badge--ok" in ready
    assert "validada" in fusion_cards([base | {"status": "working"}]) and "badge--ok" not in fusion_cards([base | {"status": "idea"}])


def test_a_missing_pace_is_not_a_zero(site):
    from rb import og

    assert og._row({"full_name": "a/b", "stars": 3}, "")[3] == numbers.missing()
