"""The counter of visits: what it keeps, what it refuses and what it tells."""

import json
import time

import pytest
from fastapi.testclient import TestClient

from rb import visits

PHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X) Mobile/15E148 Safari/604.1"
KEY = "a-key-for-the-tests-only"


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.setenv("RB_WALL_DB_PATH", str(tmp_path / "wall.sqlite3"))
    monkeypatch.setenv("RB_MATURITY_DB", str(tmp_path / "maturity.sqlite3"))
    monkeypatch.setenv("RB_VISITS_DB_PATH", str(tmp_path / "visits.sqlite3"))
    (tmp_path / "key").write_text(KEY)
    monkeypatch.setenv("RB_STATS_KEY_FILE", str(tmp_path / "key"))
    from rb.api import create_app

    with TestClient(create_app(), headers={"user-agent": PHONE}) as client:
        yield client


def rows(client):
    return client.app.state.visits.between(0, int(time.time()) + 10)


def say(client, headers=None, **event):
    return client.post("/api/step", content=json.dumps({"name": "view", "path": "/", **event}), headers=headers or {})


def test_the_counter_is_off_until_it_is_asked_for(tmp_path, monkeypatch):
    monkeypatch.delenv("RB_VISITS_DB_PATH", raising=False)
    monkeypatch.setenv("RB_WALL_DB_PATH", str(tmp_path / "wall.sqlite3"))
    from rb.api import create_app

    with TestClient(create_app()) as client:
        assert "/api/step" not in client.get("/").text
        assert client.post("/api/step", json={}).status_code in (404, 405)
        assert client.get("/stats").status_code == 404


def test_a_step_is_kept_without_the_address(site):
    assert "/api/step" in site.get("/").text
    say(site, {"cf-connecting-ip": "203.0.113.9", "cf-ipcountry": "BR"}, path="/search", detail="clone my voice", answer="match",
        referrer="https://t.co/abc")
    [row] = rows(site)
    assert (row["path"], row["detail"], row["answer"], row["source"], row["country"], row["device"]) == (
        "/search", "clone my voice", "match", "x", "BR", "mobile")
    assert "203.0.113.9" not in str(dict(row))
    assert b"203.0.113.9" not in b"".join(one.read_bytes() for one in site.app.state.visits.path.parent.glob("visits*"))


@pytest.mark.parametrize("headers", [
    {"user-agent": "Mozilla/5.0 (compatible; Googlebot/2.1)"}, {"user-agent": "curl/8"}, {"user-agent": ""},
    {"sec-gpc": "1"}, {"dnt": "1"}])
def test_robots_and_who_asks_not_to_be_counted_are_left_out(site, headers):
    assert say(site, headers).status_code == 204
    assert rows(site) == []


def test_what_is_not_an_event_is_refused(site):
    assert say(site, {"sec-fetch-site": "cross-site"}).status_code == 403
    assert site.post("/api/step", content=b"x" * 5000).status_code == 413
    for body in (b"", b"[]", b"{", b'{"name": "agent", "path": "/mcp"}', b'{"name": "view", "path": "evil"}', b'{"name": ["view"], "path": "/"}',
                 b'{"name": "view", "path": "/stats"}'):
        assert site.post("/api/step", content=body).status_code == 204
    say(site, name="leave", seconds=1e300)
    say(site, name="leave", seconds=10**7, answer=["match"], detail={"a": 1})
    assert [row["seconds"] for row in rows(site)] == [0, visits.MAX_READ_SECONDS]


def test_the_owner_sees_the_page_and_is_not_counted(site):
    assert KEY not in site.get("/stats").text
    assert site.post("/stats/login", data={"key": "wrong"}).status_code == 403
    say(site, path="/search", detail="<script>alert(1)</script>", answer="gap")
    page = site.post("/stats/login", data={"key": KEY})
    assert page.url.path == "/stats" and page.headers["cache-control"] == "no-store"
    assert "&lt;script&gt;alert(1)" in page.text and "<script>alert(1)" not in page.text
    say(site)
    assert len(rows(site)) == 1


def test_an_agent_is_counted_apart(site):
    site.get("/api/search", params={"q": "notion"})
    site.get("/api/search", params={"q": "notion"}, headers={"sec-fetch-site": "same-origin"})
    assert [(row["name"], row["path"]) for row in rows(site)] == [("agent", "/api/search")]
    assert visits.report(site.app.state.visits, 1)["sums"]["people"] == 0


def test_a_person_cannot_fill_the_disk(site, monkeypatch):
    monkeypatch.setattr(visits, "PER_PERSON_HOUR", 3)
    for _ in range(5):
        say(site)
    assert len(rows(site)) == 3


# Noon in Brasília.
NOON = 1798124400


def test_the_report_tells_the_story_of_the_visits(tmp_path):
    store = visits.Visits(tmp_path / "v.sqlite3")

    def step(who, minute, name="view", path="/", **more):
        store.add({"name": name, "path": path, **more}, address=who, agent=PHONE, country="BR", own="repository.best", now=NOON + minute * 60)

    # One came from the group, searched, opened a project and went to GitHub.
    step("a", 0, tag="Grupo IA")
    step("a", 1, path="/search", detail="Clone my voice", answer="match")
    step("a", 2, path="/repos/one/voice", referrer="https://repository.best/search")
    step("a", 3, name="github", path="/repos/one/voice", detail="one/voice")
    step("a", 3, name="leave", path="/repos/one/voice", seconds=60)
    # One got an answer and opened nothing. One asked for what we do not have.
    step("b", 0, path="/search", detail="edit photos", answer="gap")
    step("b", 1, name="leave", path="/search", detail="edit photos", answer="match", seconds=5)
    step("c", 0, path="/search", detail="world cup stickers", answer="gap")
    # One came back an hour later: two visits of one person.
    step("d", 0)
    step("d", 60)
    seen = visits.report(store, 1, now=NOON + 61 * 60)

    assert seen["sums"] | {"seconds": 0} == {"people": 4, "visits": 5, "pages": 7, "searches": 3, "reached": 1, "seconds": 0}
    assert seen["funnel"] == [5, 3, 1] and seen["now"] == 1 and seen["before"] is None
    assert seen["sources"][0]["visits"] == 4
    assert {"name": "grupo-ia", "visits": 1, "looked": 1, "reached": 1} in seen["sources"]
    assert [one["query"] for one in seen["missing"]] == ["world cup stickers"]
    # The answer changed after the page opened: the last one is what was read.
    assert [one["query"] for one in seen["ignored"]] == ["edit photos"]
    assert seen["projects"] == [{"name": "one/voice", "opened": 1, "out": 1}]
    assert sum(slot["people"] for slot in seen["line"]) == 5 and len(seen["line"]) == 24


def test_yesterday_is_compared_until_this_hour_and_the_salt_is_thrown_away(tmp_path):
    store = visits.Visits(tmp_path / "v.sqlite3")
    for day, hour in ((0, 0), (0, 5), (1, 0)):
        store.add({"name": "view", "path": "/"}, address="a", agent=PHONE, now=NOON + day * 86400 + hour * 3600)
    seen = visits.report(store, 1, now=NOON + 86400 + 3600)
    assert seen["before"]["pages"] == 1 and seen["sums"]["pages"] == 1
    assert len({row["person"] for row in store.between(0, NOON * 2)}) == 2
    assert store._db.execute("SELECT count(*) FROM salt").fetchone()[0] == 1


@pytest.mark.parametrize("tag, referrer, source", [
    ("", "", ""), ("", "https://repository.best/x", ""), ("", "https://www.google.com.br/", "google"),
    ("", "android-app://com.google.android.googlequicksearchbox/", "google"), ("", "https://l.instagram.com/?u=1", "instagram"),
    ("Grupo dos AI <b>", "https://t.co/x", "grupo-dos-ai-b"), ("", "https://blog.example.org/a", "blog.example.org")])
def test_where_a_person_came_from(tag, referrer, source):
    assert visits.source_of(tag, referrer, "repository.best") == source
