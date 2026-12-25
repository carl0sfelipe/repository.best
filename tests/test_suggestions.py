"""The queue of suggestions: who can send, who decides, and what it can cost."""

import importlib.util
import json
from pathlib import Path

import httpx
import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from rb import models, suggestions as queue, triage  # noqa: E402
from rb.api import create_app  # noqa: E402
from rb.mcp_server import get_suggestions, load_catalog  # noqa: E402
from rb.suggest_pages import COOKIE, ticket, valid  # noqa: E402

KEY = "a-long-key-that-only-tests-use"
FACTS = {
    "full_name": "acme/chat", "stars": 1200, "forks": 10, "open_issues": 3, "license_spdx": "MIT",
    "pushed_at": "2026-12-20T00:00:00Z", "created_at": "2020-01-01T00:00:00Z", "description": "Team <b>chat</b>",
    "html_url": "https://github.com/acme/chat", "archived": False, "topics": ["chat"], "default_branch": "main",
}
ADVICE = {"what": "Conversa <script>alert(1)</script>", "replaces": "Slack", "category": "team-chat", "verdict": "add",
          "why": "Serve.", "warnings": ["Pouca gente"]}


@pytest.fixture()
def site(monkeypatch, tmp_path):
    (tmp_path / "key").write_text(KEY)
    monkeypatch.setenv("RB_ADMIN_KEY_FILE", str(tmp_path / "key"))
    monkeypatch.setenv("RB_WALL_DB_PATH", str(tmp_path / "wall.sqlite3"))
    return TestClient(create_app(), base_url="https://repository.best")


@pytest.fixture()
def owner(site):
    assert site.post("/review/login", data={"key": KEY}).status_code == 200
    return site


def ready(repo="acme/chat"):
    store = get_suggestions()
    store.add([repo], "someone")
    store.move(repo, queue.NEW, queue.SORTED, facts=FACTS | {"full_name": repo}, advice=ADVICE, category="team-chat", replaces="Slack")
    return store


@pytest.mark.parametrize(("text", "names"), [
    ("https://github.com/zulip/zulip", ["zulip/zulip"]),
    ("github.com/a/b.git, http://www.github.com/a/B/tree/main?x=1#y", ["a/b"]),
    ("a/b\nc/d", ["a/b", "c/d"]),
    ("https://gitlab.com/a/b https://github.com/a javascript:alert(1) src/rb/x.py", []),
])
def test_links(text, names):
    found, wrong = queue.parse_links(text)
    assert found == names
    assert bool(wrong) == (not names)


def test_a_suggestion_needs_no_account_and_is_kept_once(site):
    page = site.post("/suggest", data={"links": "https://github.com/acme/chat\nzulip/zulip\nnope"}).text
    assert "acme/chat" in page and "/repos/zulip/zulip" in page and "nope" in page
    site.post("/suggest", data={"links": "ACME/chat"})
    rows = get_suggestions().listed(queue.NEW)
    assert [(row["repo"], row["times"]) for row in rows] == [("acme/chat", 2)]


def test_a_visitor_has_a_limit_and_no_address_is_kept(site):
    links = lambda start: "\n".join(f"acme/p{n}" for n in range(start, start + 15))  # noqa: E731
    one = {"cf-connecting-ip": "203.0.113.9"}
    assert [site.post("/suggest", data={"links": links(n)}, headers=one).status_code for n in (0, 15, 30)] == [200, 200, 429]
    assert site.post("/suggest", data={"links": links(30)}, headers={"cf-connecting-ip": "203.0.113.10"}).status_code == 200
    store = get_suggestions()
    assert not any("203.0.113" in str(tuple(row)) for row in store._db.execute("SELECT * FROM sent"))


def test_another_site_cannot_send_the_forms(owner):
    ready()
    headers = {"sec-fetch-site": "cross-site"}
    assert owner.post("/suggest", data={"links": "a/b"}, headers=headers).status_code == 403
    assert owner.post("/review", data={"repo": "acme/chat", "action": "refuse"}, headers=headers).status_code == 403
    assert get_suggestions().get("acme/chat")["status"] == queue.SORTED


def test_only_the_owner_decides(site):
    ready()
    assert "acme/chat" not in site.get("/review").text
    site.post("/review", data={"repo": "acme/chat", "action": "approve", "replaces": "Slack", "category": "team-chat"})
    assert get_suggestions().get("acme/chat")["status"] == queue.SORTED
    assert site.post("/review/login", data={"key": "wrong"}).status_code == 403
    assert "acme/chat" not in site.get("/review").text


def test_the_review_page_is_off_without_a_key(site, monkeypatch):
    monkeypatch.delenv("RB_ADMIN_KEY_FILE")
    assert site.get("/review").status_code == 404
    assert site.post("/review/login", data={"key": ""}).status_code == 404
    assert not valid("", ticket("", 9999999999))


def test_the_cookie_is_signed_and_ends():
    assert valid(KEY, ticket(KEY, 9999999999))
    assert not valid(KEY, ticket(KEY, 1000))
    assert not valid(KEY, "9999999999.forged") and not valid(KEY, "") and not valid(KEY, "é.x")


def test_guessing_the_key_is_stopped(site):
    codes = [site.post("/review/login", data={"key": f"guess {n}"}).status_code for n in range(22)]
    assert codes[0] == 403 and codes[-1] == 429
    assert site.post("/review/login", data={"key": KEY}).status_code == 429


def test_from_the_desk_to_the_catalog_and_back(owner):
    store = ready()
    page = owner.get("/review")
    assert "&lt;script&gt;" in page.text and "<script>alert(1)" not in page.text
    assert page.headers["cache-control"] == "no-store"
    before = len(load_catalog().repos)
    form = {"repo": "acme/chat", "replaces": "Slack", "category": "team-chat", "action": "approve"}
    assert "missing" in owner.post("/review", data=form | {"category": "Bad One"}, headers={"accept-language": "en"}).text
    owner.post("/review", data=form)
    assert store.get("acme/chat")["status"] == queue.APPROVED and len(load_catalog().repos) == before
    store.move("acme/chat", queue.APPROVED, queue.LIVE)
    assert len(load_catalog().repos) == before + 1 == owner.get("/api/health").json()["repos"]
    assert owner.get("/repos/acme/chat").status_code == 200
    assert "acme/chat" in owner.get("/alternatives/slack").text and "acme/chat" in owner.get("/sitemap.xml").text
    owner.post("/review", data={"repo": "acme/chat", "action": "remove"})
    assert len(load_catalog().repos) == before


# The model.

def test_what_the_model_says_is_checked():
    text = "Sure!\n" + json.dumps(ADVICE | {"category": "../etc", "why": "x" * 900, "warnings": "no", "extra": 1})
    advice = triage.check(text)
    assert advice["category"] == "" and advice["verdict"] == "doubt"
    assert len(advice["why"]) == 300 and advice["warnings"] == [] and "extra" not in advice
    for bad in ("", "no json", '{"verdict": "approve it"}', "[1]"):
        with pytest.raises(triage.BadAnswer):
            triage.check(bad)


@pytest.fixture()
def keys(monkeypatch):
    """Both providers have a key, and neither is resting."""
    monkeypatch.setattr(models, "_resting", {})
    for name in ("zai", "deepseek"):
        models.vault.save(name, f"{name}-" + "k" * 24)


USAGE = {"prompt_cache_hit_tokens": 0, "prompt_cache_miss_tokens": 1_000_000, "completion_tokens": 0}


def fake(monkeypatch, zai=("{}", 5_000), deepseek=("{}", USAGE)):
    calls = []

    def one(name, answer):
        def ask(system, prompt, seconds):
            calls.append(name)
            if isinstance(answer, Exception):
                raise answer
            return answer
        return ask

    monkeypatch.setattr(models, "ask_opencode", one("zai", zai))
    monkeypatch.setattr(models, "ask_deepseek", one("deepseek", deepseek))
    return calls


def test_the_reserve_answers_when_the_tokens_of_the_day_are_over(monkeypatch, keys):
    store, calls = get_suggestions(), fake(monkeypatch)
    used = [models.ask(store, "s", "p", tokens=30_000).provider for _ in range(4)]
    assert used == ["zai", "zai", "zai", "deepseek"] == calls
    assert store.spent() == (15_000, 3) and store.spent_usd()[1] == 1 and store.spent_usd()[0] >= 0.15


def test_a_provider_that_fails_rests_until_a_new_key(monkeypatch, keys):
    store, calls = get_suggestions(), fake(monkeypatch, zai=models.Unavailable("no balance"))
    assert models.ask(store, "s", "p").provider == "deepseek" and models.ask(store, "s", "p").provider == "deepseek"
    assert calls == ["zai", "deepseek", "deepseek"], "the second question does not wait for the same error"
    assert store.spent()[0] == models.CALL_TOKENS, "a failed call keeps its reservation"
    models.vault.save("zai", "another-key-" + "x" * 20)
    models.ask(store, "s", "p")
    assert calls[3:] == ["zai", "deepseek"]


def test_the_dollars_of_the_day_have_a_limit_and_no_provider_is_said(monkeypatch, keys):
    store = get_suggestions()
    calls = fake(monkeypatch, zai=models.Unavailable("down"))
    assert models.ask(store, "s", "p", usd=0.1).provider == "deepseek"
    with pytest.raises(models.Unavailable, match="dollars"):
        models.ask(store, "s", "p", usd=0.1)
    assert calls.count("deepseek") == 1


def test_only_the_reserve_has_a_key(monkeypatch):
    monkeypatch.setattr(models, "_resting", {})
    calls = fake(monkeypatch)
    assert not models.ready()
    with pytest.raises(models.Unavailable, match="no key"):
        models.ask(get_suggestions(), "s", "p")
    models.vault.save("deepseek", "d" * 30)
    assert models.ready() and models.ask(get_suggestions(), "s", "p").provider == "deepseek" and calls == ["deepseek"]


def test_the_events_of_opencode():
    lines = "\n".join(json.dumps(event) for event in (
        {"type": "text", "part": {"text": "{}"}},
        {"type": "step_finish", "part": {"tokens": {"input": 200, "output": 10, "reasoning": 90, "cache": {"read": 7, "write": 0}}}}))
    assert models.read_events(lines + "\nnoise") == ("{}", 307)
    with pytest.raises(models.Unavailable):
        models.read_events('{"type": "tool_use", "part": {}}')


def test_the_model_has_no_tool_and_no_other_secret(monkeypatch, tmp_path):
    monkeypatch.setattr(models, "HOME", tmp_path)
    monkeypatch.setenv("GITHUB_TOKEN", "secret")
    seen = {}

    def run(command, **options):
        seen.update(options, command=command)
        raise OSError

    monkeypatch.setattr(models.subprocess, "run", run)
    with pytest.raises(models.Unavailable):
        models.ask_opencode("system", "x", 5)
    assert "secret" not in str(seen["env"])
    config = json.loads((seen["cwd"] / "opencode.json").read_text())
    assert config["permission"] == {"*": "deny"} and config["agent"]["reader"]["permission"]["*"] == "deny"


# The worker.

@pytest.fixture()
def worker(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("worker", Path(__file__).parents[1] / "bin" / "suggestion-worker.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    answers = {
        "acme/chat": FACTS | {"stargazers_count": 5, "forks_count": 1, "open_issues_count": 0, "license": {"spdx_id": "MIT"}},
        "acme/old": FACTS | {"full_name": "acme/old", "archived": True, "license": {"spdx_id": "MIT"}},
        "acme/closed": FACTS | {"full_name": "acme/closed", "license": None},
    }

    def reply(request):
        name = request.url.path.removeprefix("/repos/")
        if name.endswith("/readme"):
            return httpx.Response(200, text="hello")
        return httpx.Response(200, json=answers[name]) if name in answers else httpx.Response(404)

    monkeypatch.setattr(models, "_resting", {})
    models.vault.save("zai", "z" * 30)
    monkeypatch.setattr(models, "ask_opencode", lambda system, prompt, seconds: (json.dumps(ADVICE), 100))
    return module.Worker(get_suggestions(), tmp_path / "m.sqlite3", "t", httpx.Client(transport=httpx.MockTransport(reply)))


def test_the_worker_sorts_and_waits_for_the_owner(worker, monkeypatch):
    collected = []
    monkeypatch.setattr(worker, "collect", collected.append)
    worker.store.add(["acme/chat", "acme/old", "acme/closed", "acme/none"], "x")
    while worker.turn()[0]:
        pass
    assert worker.store.counts() == {queue.SORTED: 1, queue.CLOSED: 3} and not collected
    assert worker.store.spent() == (100, 1), "what GitHub refuses costs no token"
    worker.store.move("acme/chat", queue.SORTED, queue.APPROVED)
    worker.turn()
    assert collected == ["acme/chat"] and worker.store.get("acme/chat")["status"] == queue.LIVE
    assert worker.store.live_rows()[0]["saas_replaced"] == "Slack"


def test_a_failure_is_tried_again_and_then_waits(worker, monkeypatch):
    def broken(name):
        raise RuntimeError("no network")

    monkeypatch.setattr(worker, "collect", broken)
    ready()
    worker.store.move("acme/chat", queue.SORTED, queue.APPROVED)
    assert [worker.turn()[0] for _ in range(4)] == [True, True, True, False]
    assert "no network" in worker.store.get("acme/chat")["reason"]
    worker.store.retry("acme/chat")
    assert worker.turn()[0]


# The keys.

def test_a_key_goes_in_and_never_comes_out(owner, monkeypatch):
    from rb import vault

    fake(monkeypatch)  # the test of a new key calls nobody
    good = "github_pat_" + "A" * 60
    monkeypatch.setattr(vault, "github_answers", lambda key: key == good)
    send = lambda name, key: owner.post("/review/keys", data={"name": name, "key": key}, headers={"accept-language": "en"}).text  # noqa: E731
    assert "accepted" in send("github", f" {good}\n") and vault.read("github") == good
    assert vault.path_of("github").stat().st_mode & 0o777 == 0o600
    assert good not in owner.get("/review").text
    for bad in ("ghp_" + "A" * 36, "github_pat_" + "B" * 60, "", "x\ny"):
        assert "accepted the token" not in send("github", bad)
    assert vault.read("github") == good, "a bad key does not take the place of a good one"
    send("zai", "abc123.def456-ghi789XYZ")
    assert vault.read("zai") == "abc123.def456-ghi789XYZ"
    assert send("../x", "abc123.def456-ghi789XYZ") and len(list(vault.path_of("zai").parent.iterdir())) == 2


def test_a_stranger_cannot_set_a_key(site):
    from rb import vault

    site.post("/review/keys", data={"name": "zai", "key": "abc123.def456-ghi789XYZ"})
    assert not vault.since("zai")


def test_the_bill_comes_from_the_database_of_opencode(tmp_path):
    import sqlite3

    path, output = tmp_path / "o.db", '{"type": "text", "sessionID": "s1", "part": {"text": "{}"}}'
    assert models.recorded_tokens(output, path) is None
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE session_message (session_id TEXT, type TEXT, data TEXT)")
    bill = json.dumps({"tokens": {"input": 1738, "output": 101, "reasoning": 473, "cache": {"read": 0, "write": 0}}})
    db.executemany("INSERT INTO session_message VALUES (?, ?, ?)", [("s1", "user", "{}"), ("s1", "assistant", bill), ("s2", "assistant", bill)])
    db.commit()
    assert models.recorded_tokens(output, path) == 2312
    db.execute("INSERT INTO session_message VALUES ('s1', 'assistant', '{}')")
    db.commit()
    assert models.recorded_tokens(output, path) is None, "an unknown bill is not a zero"



def test_the_worker_looks_for_what_nobody_could_answer(worker, monkeypatch):
    asked = []

    def model(system, prompt, seconds):
        if system == triage.WORDS_RULES:
            return json.dumps({"software": True, "searches": ["team chat server", "x; rm -rf"]}), 50
        asked.append(prompt)
        return json.dumps(ADVICE | {"verdict": verdict}), 100

    monkeypatch.setattr(models, "ask_opencode", model)
    get = worker.http.get
    sent = []

    def http(url, **options):
        if url.endswith("/search/repositories"):
            sent.append(options["params"]["q"])
            return httpx.Response(200, request=httpx.Request("GET", url), json={"items": [
                {"full_name": "acme/chat", "license": {"spdx_id": "MIT"}}, {"full_name": "acme/nolicence", "license": None}]})
        return get(url, **options)

    monkeypatch.setattr(worker.http, "get", http)
    verdict = "add"
    worker.store.miss("conversar com o time do meu predio")
    worker.turn()
    worker.turn()
    row = worker.store.get("acme/chat")
    assert (row["status"], row["origin"], row["wanted"]) == (queue.SORTED, queue.MACHINE, "conversar com o time do meu predio")
    assert len(sent) == 1 and sent[0].startswith("team chat server archived:false") and "predio" not in sent[0]
    assert "WANTED: conversar com o time" in asked[0] and worker.store.get("acme/nolicence") is None
    assert worker.turn() == (False, True), "the same request is not looked for twice"


def test_without_a_model_the_queue_waits_and_loses_no_try(worker, monkeypatch):
    def down(system, prompt, seconds):
        raise models.Unavailable("no balance")

    monkeypatch.setattr(models, "ask_opencode", down)
    worker.store.add(["acme/chat"], "x")
    assert worker.turn() == (False, False)
    assert worker.store.get("acme/chat")["tries"] == 0 and not models.ready()


def test_a_key_is_tested_when_it_is_saved(owner, monkeypatch):
    fake(monkeypatch, zai=models.Unavailable("no balance"))
    send = lambda name: owner.post("/review/keys", data={"name": name, "key": "k" * 30}, headers={"accept-language": "en"}).text  # noqa: E731
    assert "no balance" in send("zai") and "answered the test" in send("deepseek")
    assert models.vault.read("zai") == "k" * 30, "the key stays: the credit can come later"
