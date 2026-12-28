"""The launch: honest answers about products, lists, and a wall for everybody."""

import json
import re

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from rb import wall as wall_module  # noqa: E402
from rb.api import create_app  # noqa: E402
from rb.intent import answer  # noqa: E402
from rb.mcp_server import load_catalog, load_thresholds  # noqa: E402
from rb.search import product_named  # noqa: E402


@pytest.fixture()
def public(monkeypatch, tmp_path):
    monkeypatch.setenv("RB_DEFAULT_LANGUAGE", "en")
    monkeypatch.setenv("RB_WALL_DB_PATH", str(tmp_path / "wall.sqlite3"))
    return TestClient(create_app(), base_url="https://repository.best")


def ask(query):
    return answer(load_catalog(), query, *load_thresholds())


@pytest.mark.parametrize(
    ("query", "product"),
    [
        ("slack alternative", ("slack",)),
        ("open source alternative to Google Photos", ("google", "photos")),
        ("alternative to datadog for logs", ("datadog",)),
        ("alternativa ao Notion para documentação de time", ("notion",)),
        ("alternativa open source ao Fastlane", ("fastlane",)),
        ("transcribe audio", ()),
    ],
)
def test_the_product_of_a_request(query, product):
    assert product_named(query) == product


@pytest.mark.parametrize(
    ("query", "replaced"),
    [("slack alternative", "Slack"), ("intercom alternative", "Intercom"), ("chatgpt alternative", "ChatGPT")],
)
def test_a_project_that_only_mentions_the_product_is_not_the_answer(query, replaced):
    result = ask(query)
    assert result.verdict == "MATCH"
    assert result.primary.saas_replaced == replaced


def test_a_longer_product_name_is_not_the_shorter_one():
    assert ask("openai operator alternative").primary.saas_replaced == "OpenAI Operator"
    assert ask("datadog logs alternative").primary.saas_replaced == "Datadog"


@pytest.mark.parametrize("query", ["duolingo alternative", "alternative to uber", "alternativa ao Netflix"])
def test_a_product_nobody_replaces_is_a_gap(query):
    assert ask(query).verdict == "GAP"


def test_the_order_of_the_words_tells_two_needs_apart():
    assert ask("text to speech").primary.saas_replaced == "ElevenLabs" or ask("text to speech").parts
    assert "openai/whisper" not in [one.full_name for one in ask("text to speech").candidates]
    assert "openai/whisper" in [one.full_name for one in ask("speech to text").candidates]


def test_a_described_pair_wins_over_half_an_answer():
    result = ask("newsletter with analytics")
    assert result.verdict == "FUSION"
    assert {one.full_name for one in result.fusion} == {"knadh/listmonk", "plausible/analytics"}
    # One half of the pair alone is not a request for the pair.
    assert ask("privacy friendly analytics").verdict == "MATCH"


def test_the_lists_answer_and_link_to_each_other(public):
    page = public.get("/alternatives/notion").text
    assert "open source alternatives to Notion" in page and "/repos/outline/outline" in page
    assert '"@type": "ItemList"' in page
    assert "/repos/yt-dlp/yt-dlp" in public.get("/categories/video").text
    assert 'href="/alternatives/notion"' in public.get("/repos/outline/outline").text


def test_a_wrong_address_is_a_page_for_a_person_and_json_for_a_program(public):
    person = public.get("/nothing-here", headers={"accept": "text/html"})
    assert person.status_code == 404 and "Page not found" in person.text
    assert public.get("/categories/nope", headers={"accept": "text/html"}).status_code == 404
    assert public.get("/nothing-here").json() == {"detail": "Not Found"}


def test_the_wall_shows_only_what_can_be_shown_and_is_still_open(public, monkeypatch):
    monkeypatch.setattr(wall_module, "hidden", lambda: frozenset({"typed in a test"}))
    from rb.mcp_server import get_wall

    for query in ("translate old maps", "buy at https://spam.example", "mail me@example.org now", "apps",
                  "typed in a test", "notion alternative", "consertar relógios antigos"):
        get_wall().record(query)
    for path in ("/unanswered", "/unanswered.xml", "/embed/mural", "/"):
        text = public.get(path).text
        # The home links to the wall and does not repeat it.
        assert ("translate old maps" in text) == (path != "/"), path
        for hidden in ("spam.example", "me@example.org", "typed in a test"):
            assert hidden not in text, path
    wall = public.get("/unanswered").text
    assert ">notion alternative<" not in wall and ">apps<" not in wall
    assert wall.index("translate old maps") < wall.index("Requests in Portuguese") < wall.index("consertar rel")


def test_structured_data_cannot_close_its_script():
    from rb.templates import json_ld

    text = json_ld({"name": "</script><b>"})
    assert text.count("</script>") == 1
    assert json.loads(re.search(r">(.*)</script>", text)[1]) == {"name": "</script><b>"}
