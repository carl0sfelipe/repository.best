"""The queue of suggestions: who can send, who decides, and what it can cost."""

import importlib.util
import json
from pathlib import Path

import httpx
import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from rb import suggestions as queue, triage  # noqa: E402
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
        with pytest.raises(triage.Unavailable):
            triage.check(bad)


def test_the_tokens_of_the_day_have_a_limit():
    store = get_suggestions()
    ask = lambda prompt: (json.dumps(ADVICE), 5_000)  # noqa: E731
    run = lambda ask=ask: triage.triage(store, FACTS, "readme", ["team-chat"], ["Slack"], ask, limit=30_000)  # noqa: E731
    assert [bool(run()) for _ in range(4)] == [True, True, True, False]
    assert store.spent() == (15_000, 3)


def test_a_call_without_a_bill_counts_as_the_most_it_can_cost():
    store = get_suggestions()
    triage.triage(store, FACTS, "", [], [], lambda prompt: (json.dumps(ADVICE), None), limit=50_000)

    def broken(prompt):
        raise triage.Unavailable("down")

    with pytest.raises(triage.Unavailable):
        triage.triage(store, FACTS, "", [], [], broken, limit=50_000)
    assert store.spent()[0] == 2 * triage.CALL_TOKENS


def test_the_events_of_opencode():
    lines = "\n".join(json.dumps(one) for one in (
        {"type": "text", "part": {"text": "{}"}},
        {"type": "step_finish", "part": {"tokens": {"input": 200, "output": 10, "reasoning": 90, "cache": {"read": 7, "write": 0}}}}))
    assert triage.read_events(lines + "\nnoise") == ("{}", 307)
    with pytest.raises(triage.Unavailable):
        triage.read_events('{"type": "tool_use", "part": {}}')


def test_the_model_has_no_tool_and_no_other_secret(monkeypatch, tmp_path):
    monkeypatch.setattr(triage, "HOME", tmp_path)
    monkeypatch.setenv("GITHUB_TOKEN", "secret")
    seen = {}

    def run(command, **options):
        seen.update(options)
        raise OSError

    monkeypatch.setattr(triage.subprocess, "run", run)
    with pytest.raises(triage.Unavailable):
        triage.ask_opencode("x")
    assert "secret" not in str(seen["env"])
    config = json.loads((tmp_path / "work" / "opencode.json").read_text())
    assert config["permission"] == {"*": "deny"} and config["agent"]["triage"]["permission"]["*"] == "deny"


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

    monkeypatch.setattr(triage, "ask_opencode", lambda prompt: (json.dumps(ADVICE), 100))
    monkeypatch.setattr(triage.triage, "__defaults__", (triage.ask_opencode, 1_000_000))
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
    assert triage.recorded_tokens(output, path) is None
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE session_message (session_id TEXT, type TEXT, data TEXT)")
    bill = json.dumps({"tokens": {"input": 1738, "output": 101, "reasoning": 473, "cache": {"read": 0, "write": 0}}})
    db.executemany("INSERT INTO session_message VALUES (?, ?, ?)", [("s1", "user", "{}"), ("s1", "assistant", bill), ("s2", "assistant", bill)])
    db.commit()
    assert triage.recorded_tokens(output, path) == 2312
    db.execute("INSERT INTO session_message VALUES ('s1', 'assistant', '{}')")
    db.commit()
    assert triage.recorded_tokens(output, path) is None, "an unknown bill is not a zero"
