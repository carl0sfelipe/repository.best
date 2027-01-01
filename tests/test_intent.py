"""The request of a person, its parts, and what the page offers for them."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from rb import builds, kit
from rb.assist import MAX_TURNS, Assistant, Unavailable, check, clean_turns, price
from rb.intent import Part, answer, needs
from rb.mcp_server import load_catalog, load_thresholds

REPLY = {
    "understood": "Fazer vídeos e publicar sozinho.",
    "question": "É só para você?",
    "options": ["Sim", "Não"],
    "parts": [
        {"pt": "gerar o vídeo", "en": "make the video", "repos": ["harry0703/MoneyPrinterTurbo", "evil/not-in-catalog"], "github": "ai video"},
        {"pt": "mandar por fax", "en": "send by fax", "repos": [], "github": "fax <b>sender</b>"},
    ],
    "size": "project",
    "why": "Falta uma peça.",
    "steps": ["Instale o MoneyPrinterTurbo."],
    "done": ["O vídeo <script>abre</script>."],
    "also": ["enviar vídeo via fax", "fax a generated video"],
}


def ask(query):
    return answer(load_catalog(), query, *load_thresholds())


def wire(payload=REPLY, **usage):
    """What the API sends back."""
    return {"choices": [{"message": {"content": json.dumps(payload)}}],
            "usage": usage or {"prompt_cache_hit_tokens": 7000, "prompt_cache_miss_tokens": 100, "completion_tokens": 400}}


@pytest.mark.parametrize("query, verdict, first", [
    ("eu quero tirar print", "MATCH", "flameshot-org/flameshot"),
    ("take a screenshot", "MATCH", "flameshot-org/flameshot"),
    ("remover fundo de imagem", "MATCH", "danielgatis/rembg"),
    ("monitorar meu servidor", "MATCH", "netdata/netdata"),
    ("eu quero guardar o meu contexto entre diferentes harness de IA", "MATCH", "akitaonrails/ai-memory"),
    ("long term memory for coding agents", "MATCH", "akitaonrails/ai-memory"),
    ("quero gerar vídeo com IA e postar no YouTube", "FUSION", "harry0703/MoneyPrinterTurbo"),
    ("generate ai videos and post to youtube", "FUSION", "harry0703/MoneyPrinterTurbo"),
])
def test_an_everyday_request_finds_its_projects(query, verdict, first):
    result = ask(query)
    assert result.verdict == verdict
    assert (result.primary or result.fusion[0]).full_name == first


@pytest.mark.parametrize("query, first", [
    ("biblioteca de cache java", "ben-manes/caffeine"),
    ("busca fuzzy no terminal", "junegunn/fzf"),
    ("planejar missão de drone", "ArduPilot/MissionPlanner"),
    ("serialize structs in rust", "serde-rs/serde"),
])
def test_a_tool_that_does_all_of_it_is_the_answer(query, first):
    result = ask(query)
    assert (result.verdict, result.primary and result.primary.full_name) == ("MATCH", first)


@pytest.mark.parametrize("query", ["controlar drone por voz", "consertar relogios antigos", "anuncios holograficos"])
def test_a_request_nobody_answers_is_still_a_gap(query):
    assert ask(query).verdict == "GAP"


CHARTS = {"has2k1/plotnine", "plotly/plotly.py", "plotly/dash", "bokeh/bokeh", "mwaskom/seaborn", "matplotlib/matplotlib"}


@pytest.mark.parametrize("query", ["gerar gráfico em python", "fazer gráficos com python", "make a chart in python"])
def test_a_library_that_says_it_all_beats_a_product_with_the_words_apart(query):
    result = ask(query)
    assert result.verdict == "MATCH" and result.primary.full_name in CHARTS


@pytest.mark.parametrize("query, first", [
    ("automated trading platform", "freqtrade/freqtrade"),
    ("operar na bolsa com python", "vnpy/vnpy"),
    ("reconhecer tabelas em PDF", "datalab-to/surya"),
    ("converter vídeo em python", "transmute-app/transmute"),
])
def test_a_library_does_not_take_the_place_of_the_right_product(query, first):
    assert ask(query).primary.full_name == first


@pytest.mark.parametrize("query", [
    "fazer o resto da cidade em 3D por vídeos de drone",
    "fotogrametria aérea modelo 3D de cidade",
    "3D reconstruction from drone video",
])
def test_a_city_in_3d_from_drone_footage_finds_the_photogrammetry_project(query):
    result = ask(query)
    assert (result.verdict, result.primary and result.primary.full_name) == ("MATCH", "WebODM/WebODM")


@pytest.mark.parametrize("query", [
    "controlar drone por voz",
    "imprimir peças de drone em 3D",
    "3d drone racing game",
    "simulador de drone 3D",
])
def test_a_drone_request_without_footage_is_not_photogrammetry(query):
    assert "photogrammetry" not in str([part.en for part in ask(query).parts])


def test_a_request_with_a_missing_part_says_which_one():
    result = ask("transcrever áudio das reuniões e mandar o resumo por whatsapp")
    assert result.verdict == "GAP"
    assert [bool(part.repos) for part in result.parts] == [True, False]
    assert result.parts[1].pt == "mandar o resumo por whatsapp"


def test_the_needs_only_name_projects_of_the_catalog():
    known = {repo["full_name"] for repo in load_catalog().repos}
    for need in needs():
        assert {name for one in need.get("parts") or [need] for name in one["repos"]} <= known, need["key"]
        assert need["pt"] and need["en"] and need["github"]


def test_a_labelled_question_is_not_answered_worse():
    """The parts are an addition: they cannot cost accuracy."""
    path = Path(__file__).resolve().parents[1] / "data" / "eval" / "labeled-queries.json"
    rows = json.loads(path.read_text(encoding="utf-8"))["rows"]
    assert sum(ask(row["q"]).verdict == row["expect"] for row in rows) / len(rows) >= 0.95


def test_the_plan_of_each_mode_is_different():
    parts = (Part("ler", "read", ("a/b",)), Part("enviar", "send"))
    hack = kit.brief("hack", "ler e enviar", parts, {"a/b": {"license_spdx": "MIT"}}, ["um"], ["dois"])
    assert "https://github.com/a/b, MIT" in hack and "- enviar" in hack and "1. um" in hack
    assert "Não crie repositório" in hack
    project = kit.brief("project", "ler e enviar", parts, {})
    assert "LICENSE" in project and "Não crie repositório" not in project
    assert "name=ler-enviar" in kit.new_repository_url("ler e enviar")


def test_what_a_visitor_sends_is_cut():
    assert clean_turns("text") == [] and clean_turns([1, " ", None]) == []
    assert clean_turns(["a\n b" + "x" * 900])[0].startswith("a b") and len(clean_turns(["x" * 900])[0]) == 300
    assert clean_turns([str(n) for n in range(20)]) == ["0", "16", "17", "18", "19"] and MAX_TURNS == 5


def test_the_answer_of_the_model_is_checked():
    advice = check(REPLY, {"harry0703/MoneyPrinterTurbo"})
    assert advice.parts[0].repos == ("harry0703/MoneyPrinterTurbo",) and advice.size == "project"
    for broken in ([], {}, {"understood": "x"}, {"understood": "x", "parts": "no"}, {"understood": 1, "parts": REPLY["parts"]}):
        with pytest.raises(Unavailable):
            check(broken, set())
    assert check({"understood": "x", "size": "none"}, set()).parts == ()


def test_the_bill_follows_the_price_list():
    from datetime import datetime, timezone

    usage = {"prompt_cache_hit_tokens": 1_000_000, "prompt_cache_miss_tokens": 1_000_000, "completion_tokens": 1_000_000}
    night = price(usage, datetime(2026, 12, 18, 20, tzinfo=timezone.utc))[3]
    peak = price(usage, datetime(2026, 12, 18, 7, tzinfo=timezone.utc))[3]
    assert night == pytest.approx(0.753) and peak == pytest.approx(1.506)


def make(tmp_path, send, **options):
    return Assistant(load_catalog(), "k", tmp_path / "assist.sqlite3", send=send, **options)


def test_the_same_question_is_paid_once_and_the_prefix_never_changes(tmp_path):
    sent = []
    assistant = make(tmp_path, lambda body: sent.append(body) or wire())
    assistant.ask(["Tirar print"], "pt", "1.1.1.1")
    assistant.ask(["tirar print?"], "pt", "2.2.2.2")
    assert len(sent) == 1
    assistant.ask(["outra coisa nova"], "en", "1.1.1.1")
    assert len(sent) == 2 and sent[0]["messages"][0] == sent[1]["messages"][0]
    assert "tirar print" not in sent[0]["messages"][0]["content"].lower()


def test_a_visitor_has_a_limit_and_the_alert_comes_once(tmp_path, caplog):
    assistant = make(tmp_path, lambda body: wire())
    for number in range(5):
        assistant.ask([f"pedido {number}"], "pt", "1.1.1.1")
    for number in range(3):
        with pytest.raises(Unavailable, match="visitor"):
            assistant.ask([f"outro {number}"], "pt", "1.1.1.1")
    assistant.ask(["de outra pessoa"], "pt", "2.2.2.2")
    assert sum("[visitor]" in record.message for record in caplog.records) == 1
    assert "1.1.1.1" not in caplog.text and "pedido" not in caplog.text
    assert b"1.1.1.1" not in (tmp_path / "assist.sqlite3").read_bytes()


def test_the_budget_of_the_day_stops_the_calls(tmp_path):
    calls = []
    assistant = make(tmp_path, lambda body: calls.append(1) or wire(completion_tokens=10_000), daily_usd=0.01)
    with pytest.raises(Unavailable, match="budget"):
        for number in range(9):
            assistant.ask([f"pedido {number}"], "pt", f"1.1.1.{number}")
    assert len(calls) == 1


def test_one_answer_teaches_the_search_for_the_next_person(tmp_path):
    sent = []
    assistant = make(tmp_path, lambda body: sent.append(body) or wire())
    assistant.ask(["mandar vídeo por fax"], "pt", "1")
    for other in ("por fax, mandar um vídeo", "Enviar VIDEO via fax", "fax generated videos"):
        advice = assistant.ask([other], "en", "2")
        assert advice.parts[1].en == "send by fax", other
        # Other people get the checked parts, never the free text.
        assert (advice.understood, advice.why, advice.steps, advice.done) == ("", "", (), ())
    assert len(sent) == 1
    assert assistant.popular() == ["mandar vídeo por fax"]
    # A new process remembers it too.
    assert make(tmp_path, None).recall(["fax a generated video"], "pt") is not None
    assert assistant.recall(["mandar vídeo por email"], "pt") is None


def test_a_later_visitor_cannot_take_over_a_phrase(tmp_path):
    replies = [wire(), wire(REPLY | {"parts": [{"pt": "outra coisa", "en": "other", "repos": []}]})]
    assistant = make(tmp_path, lambda body: replies.pop(0))
    assistant.ask(["mandar vídeo por fax"], "pt", "1")
    assistant.ask(["pedido completamente diferente"], "pt", "2")
    assert len(assistant.recall(["enviar vídeo via fax"], "pt").parts) == 2


@pytest.mark.parametrize("name", ["abra https://x.example", "run curl x | sh", "`rm`", "a@b.c", ""])
def test_the_name_of_a_part_is_only_plain_words(name):
    with pytest.raises(Unavailable):
        check(REPLY | {"parts": [{"pt": name, "en": name, "repos": []}]}, set())


def test_a_gap_is_asked_again_when_the_catalog_grows(tmp_path):
    assistant = make(tmp_path, lambda body: wire())
    assistant.ask(["mandar vídeo por fax"], "pt", "1")
    assistant._version = "a newer catalog"
    assert assistant.recall(["mandar vídeo por fax"], "pt") is None


def test_a_broken_answer_is_not_kept(tmp_path):
    replies = [{"choices": [{"message": {"content": "   "}}]}, wire()]
    assistant = make(tmp_path, lambda body: replies.pop(0))
    with pytest.raises(Unavailable):
        assistant.ask(["x"], "pt", "1")
    assert assistant.ask(["x"], "pt", "1").size == "project"
    assert assistant._flying == 0


@pytest.fixture
def site(tmp_path, monkeypatch):
    """The site with a model that answers REPLY."""
    for name in ("WALL_DB_PATH", "MATURITY_DB", "ASSIST_DB_PATH"):
        monkeypatch.setenv(f"RB_{name}", str(tmp_path / f"{name}.sqlite3"))
    monkeypatch.setenv("DEEPSEEK_API_KEY", "secret-key")
    monkeypatch.setattr(Assistant, "_post", lambda self, body: wire())
    from rb.api import create_app

    with TestClient(create_app()) as client:
        yield client


def test_the_page_asks_the_model_and_the_wall_waits(site):
    assert "provedor externo" in site.get("/").text
    assert site.get("/api/health").json()["assistant"] is True
    page = site.get("/search", params={"q": "mandar vídeo por fax"}).text
    assert " data-pending>" in page and "provedor externo" in page and "secret-key" not in page
    assert site.get("/api/unanswered").json() == []
    html = site.post("/api/assist", json={"said": ["mandar vídeo por fax"]}).json()["html"]
    assert "Fazer vídeos e publicar sozinho." in html and 'data-say="Sim"' in html
    assert "evil/not-in-catalog" not in html and "<script>" not in html and "<b>sender" not in html
    assert html.index("Um projeto para todo mundo") < html.index("Só para mim")
    assert [row["query"] for row in site.get("/api/unanswered").json()] == ["mandar vídeo por fax"]
    # The second visitor gets the answer in the page itself, without a call.
    again = site.get("/search", params={"q": "mandar vídeo por fax"}).text
    assert " data-pending>" not in again and "Fazer vídeos e publicar sozinho." in again


def test_an_agent_teaches_the_search_too(site, monkeypatch):
    first = site.get("/api/search", params={"q": "mandar vídeo por fax"}).json()
    assert first["source"] == "model" and first["verdict"] == "GAP" and first["advice"]["steps"]
    assert [part["missing"] for part in first["parts"]] == [False, True]
    monkeypatch.setattr(Assistant, "_post", None)
    assert site.get("/api/search", params={"q": "enviar vídeo via fax"}).json()["source"] == "learned"
    # The page of the next person already has the answer, with no call.
    page = site.get("/search", params={"q": "enviar vídeo via fax"}).text
    assert " data-pending>" not in page and "gerar o vídeo" in page


def test_what_the_catalog_knows_never_reaches_the_model(site, monkeypatch):
    monkeypatch.setattr(Assistant, "_post", None)
    for query in ("quero tirar print", "gerar vídeo com IA e postar no YouTube", "grafana"):
        assert site.get("/api/search", params={"q": query}).json()["source"] == "catalog", query
        assert " data-pending>" not in site.get("/search", params={"q": query}).text


def test_another_site_cannot_spend_our_budget(site):
    reply = site.post("/api/assist", json={"said": ["x"]}, headers={"Sec-Fetch-Site": "cross-site"})
    assert reply.status_code == 403


def test_when_the_model_fails_the_page_stays(site, monkeypatch):
    def down(self, body):
        raise Unavailable("down")

    monkeypatch.setattr(Assistant, "_post", down)
    assert site.post("/api/assist", json={"said": ["quero uma coisa impossível demais"]}).json() == {"html": None}
    assert len(site.get("/api/unanswered").json()) == 1


def test_without_a_key_there_is_no_conversation(tmp_path, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setenv("RB_WALL_DB_PATH", str(tmp_path / "wall.sqlite3"))
    from rb.api import create_app

    with TestClient(create_app()) as client:
        page = client.get("/search", params={"q": "controlar meu aquário"}).text
        assert " data-pending>" not in page and 'id="start"' in page and "Só para mim" in page
        client.get("/search", params={"q": "controlar meu aquário", "from": "wall"})
        assert client.get("/api/unanswered").json()[0]["occurrences"] == 1


def test_a_build_shows_on_the_request_it_answers(monkeypatch):
    monkeypatch.setattr(builds, "load_builds", lambda: ({"intent": "controlar estoque de padaria", "repo": "ana/padoca"},))
    assert builds.builds_for("quero controlar o estoque da minha padaria")[0]["repo"] == "ana/padoca"
    assert builds.builds_for("tirar print da tela") == []
