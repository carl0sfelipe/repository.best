"""Who uses the site, counted by the site itself.

No third party, no cookie and no address kept. A person is a hash of the
address and the browser with a salt that is thrown away at the end of the day:
it joins the steps of one visit, and nobody can go back from it to a person,
or follow the person to the next day.

The counter is off until `RB_VISITS_DB_PATH` says where to write, so a copy of
this project counts nobody by accident. Not counted: robots, browsers that ask
not to be tracked, and the owner.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence
from urllib.parse import urlsplit

DB_PATH_ENV = "RB_VISITS_DB_PATH"

# What a page can say. Anything else is refused.
NAMES = ("view", "leave", "github", "copy", "error")
# An agent that called the API or the MCP server. The server writes it.
AGENT = "agent"
AGENT_PATHS = ("/mcp", "/api/search", "/api/discover", "/install.md", "/llms.txt")
# The desk of the owner is not a visit, not even before the key.
OWNER_PATHS = ("/stats", "/review")
ANSWERS = ("match", "fusion", "gap")

MAX_BODY = 2048
# The events kept from one person in one hour, and from everybody in one day.
PER_PERSON_HOUR = 300
PER_DAY = 100_000
KEEP_DAYS = 180
# Two steps this far apart are two visits.
PAUSE_SECONDS = 30 * 60
# A page left open is not a page being read.
MAX_READ_SECONDS = 15 * 60
NOW_SECONDS = 5 * 60

# The day of the owner: Brasília.
ZONE = timezone(timedelta(hours=-3))

_ROBOT = re.compile(
    r"bot\b|bot/|crawl|spider|slurp|preview|headless|lighthouse|facebookexternalhit|embedly|monitor|"
    r"curl|wget|python-|httpx|go-http|okhttp|axios|scrapy|phantom|playwright", re.I)
_SOURCE = re.compile(r"[^a-z0-9._-]+")
_KNOWN_SOURCES = {
    "t.co": "x", "x.com": "x", "twitter.com": "x", "com.twitter.android": "x",
    "l.instagram.com": "instagram", "instagram.com": "instagram", "lm.facebook.com": "facebook",
    "l.facebook.com": "facebook", "m.facebook.com": "facebook", "facebook.com": "facebook",
    "web.whatsapp.com": "whatsapp", "wa.me": "whatsapp", "lnkd.in": "linkedin", "linkedin.com": "linkedin",
    "com.linkedin.android": "linkedin", "github.com": "github", "news.ycombinator.com": "hacker news",
    "youtube.com": "youtube", "chatgpt.com": "chatgpt", "claude.ai": "claude", "perplexity.ai": "perplexity",
    "gemini.google.com": "gemini", "old.reddit.com": "reddit", "reddit.com": "reddit",
    "duckduckgo.com": "duckduckgo", "bing.com": "bing",
}


def enabled() -> bool:
    return bool(os.environ.get(DB_PATH_ENV))


def source_of(tag: str, referrer: str, own: str) -> str:
    """Where the person came from: the tag of the link, or the site before this one."""
    tag = _SOURCE.sub("-", tag.strip().lower()).strip("-")[:40]
    if tag:
        return tag
    host = (urlsplit(referrer).hostname or "").lower().removeprefix("www.")
    if not host or host == own.lower().partition(":")[0].removeprefix("www."):
        return ""
    if re.fullmatch(r"google\.[a-z.]{2,6}", host) or host == "com.google.android.googlequicksearchbox":
        return "google"
    return _KNOWN_SOURCES.get(host, host[:60])


def device_of(agent: str) -> str:
    if re.search(r"ipad|tablet", agent, re.I):
        return "tablet"
    return "mobile" if re.search(r"mobi|iphone|android", agent, re.I) else "desktop"


def unwanted(headers: Mapping[str, str]) -> bool:
    """A robot, or a person who asked not to be counted."""
    agent = headers.get("user-agent", "")
    return not agent or bool(_ROBOT.search(agent)) or headers.get("sec-gpc") == "1" or headers.get("dnt") == "1"


def _text(value: Any, size: int) -> str:
    return " ".join(value.split())[:size] if isinstance(value, str) else ""


# What a page says about itself. Nothing is kept in the browser. The time is
# the time the page was in front of the person, sent each time it leaves.
SCRIPT = """
(function () {
  if (navigator.globalPrivacyControl || navigator.doNotTrack === '1' || !navigator.sendBeacon) { return; }
  var ask = new URLSearchParams(location.search);
  var detail = location.pathname === '/search' ? (ask.get('q') || '')
    : location.pathname === '/compare' ? ['a', 'b', 'c', 'd', 'e'].map(function (key) { return ask.get(key); }).filter(Boolean).join(' + ') : '';
  function say(name, more) {
    var verdict = document.querySelector('[data-answer]');
    var body = {name: name, path: location.pathname, detail: detail, answer: verdict ? verdict.getAttribute('data-answer') : ''};
    for (var key in more) { body[key] = more[key]; }
    navigator.sendBeacon('/api/step', new Blob([JSON.stringify(body)], {type: 'application/json'}));
  }
  say('view', {referrer: document.referrer.slice(0, 400), tag: ask.get('utm_source') || ask.get('via') || ''});
  var since = document.visibilityState === 'visible' ? Date.now() : 0;
  function left() {
    if (since) { say('leave', {seconds: Math.round((Date.now() - since) / 1000)}); since = 0; }
  }
  document.addEventListener('visibilitychange', function () {
    if (document.visibilityState === 'visible') { since = Date.now(); } else { left(); }
  });
  // Going to another page does not always hide this one first.
  window.addEventListener('pagehide', left);
  window.addEventListener('pageshow', function (event) { if (event.persisted) { since = Date.now(); } });
  document.addEventListener('click', function (event) {
    var link = event.target.closest('a[href^="https://github.com/"]');
    var copy = event.target.closest('[data-copy]');
    if (link) { say('github', {detail: link.pathname.split('/').slice(1, 3).join('/')}); }
    if (copy) { say('copy', {detail: (copy.textContent || '').trim().slice(0, 60)}); }
  }, true);
  var wrong = 0;
  window.addEventListener('error', function (event) {
    if (event.message && wrong++ < 3) { say('error', {detail: event.message.slice(0, 120) + ' :' + (event.lineno || 0)}); }
  });
})();
"""


class Visits:
    """The events, in one SQLite file."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(self.path), check_same_thread=False, timeout=10.0)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS event (
                id INTEGER PRIMARY KEY, at INTEGER NOT NULL, person TEXT NOT NULL, name TEXT NOT NULL,
                path TEXT NOT NULL, detail TEXT NOT NULL, answer TEXT NOT NULL, source TEXT NOT NULL,
                country TEXT NOT NULL, device TEXT NOT NULL, seconds INTEGER NOT NULL);
            CREATE INDEX IF NOT EXISTS event_at ON event (at);
            CREATE INDEX IF NOT EXISTS event_person ON event (person, at);
            CREATE TABLE IF NOT EXISTS salt (day TEXT PRIMARY KEY, value BLOB NOT NULL);
        """)
        self._db.commit()

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def _person(self, now: float, address: str, agent: str) -> str:
        """The hash of today. The salt of yesterday is gone, and so is the way back."""
        day = datetime.fromtimestamp(now, ZONE).date().isoformat()
        row = self._db.execute("SELECT value FROM salt WHERE day = ?", (day,)).fetchone()
        if row is None:
            self._db.execute("DELETE FROM salt")
            self._db.execute("DELETE FROM event WHERE at < ?", (int(now) - KEEP_DAYS * 86400,))
            self._db.execute("INSERT INTO salt VALUES (?, ?)", (day, secrets.token_bytes(32)))
            row = self._db.execute("SELECT value FROM salt WHERE day = ?", (day,)).fetchone()
        return hmac.new(row["value"], f"{address}\n{agent}".encode(), hashlib.sha256).hexdigest()[:16]

    def add(self, said: Mapping[str, Any], *, address: str, agent: str, country: str = "", own: str = "",
            now: float | None = None) -> bool:
        """Keep one event. False when it is not one, or when there are too many."""
        now = time.time() if now is None else now
        name = said.get("name")
        path = _text(said.get("path"), 200)
        if (name not in NAMES and name != AGENT) or not path.startswith("/") or path.startswith(OWNER_PATHS):
            return False
        seconds = said.get("seconds")
        seconds = min(max(int(seconds), 0), MAX_READ_SECONDS) if isinstance(seconds, (int, float)) and seconds == seconds and abs(seconds) < 1e9 else 0
        answer = said.get("answer")
        source = source_of(_text(said.get("tag"), 60), _text(said.get("referrer"), 500), own)
        with self._lock:
            person = self._person(now, address, agent)
            if (self._db.execute("SELECT count(*) FROM event WHERE person = ? AND at > ?", (person, int(now) - 3600)).fetchone()[0] >= PER_PERSON_HOUR
                    or self._db.execute("SELECT count(*) FROM event WHERE at > ?", (int(now) - 86400,)).fetchone()[0] >= PER_DAY):
                self._db.commit()
                return False
            self._db.execute(
                "INSERT INTO event (at, person, name, path, detail, answer, source, country, device, seconds) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (int(now), person, name, path, _text(said.get("detail"), 140), answer if answer in ANSWERS else "",
                 source, country[:2].upper() if country.isalpha() else "", device_of(agent), seconds))
            self._db.commit()
        return True

    def between(self, start: int, end: int) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute("SELECT * FROM event WHERE at >= ? AND at < ? ORDER BY at, id", (start, end)).fetchall()


# --- the reading -------------------------------------------------------------


def project_of(path: str) -> str:
    """The project of a page `/repos/owner/name`, or nothing."""
    parts = path.split("/")
    return "/".join(parts[2:4]) if len(parts) >= 4 and parts[1] == "repos" else ""


def _visits(rows: Iterable[Mapping[str, Any]]) -> list[list[Mapping[str, Any]]]:
    """The steps of each person, cut where the person went away."""
    people: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        people[row["person"]].append(row)
    visits = []
    for steps in people.values():
        visit = [steps[0]]
        for step in steps[1:]:
            if step["at"] - visit[-1]["at"] > PAUSE_SECONDS:
                visits.append(visit)
                visit = []
            visit.append(step)
        visits.append(visit)
    return visits


def _reached(visit: Sequence[Mapping[str, Any]]) -> bool:
    """The person left with something: a project on GitHub, or a plan."""
    return any(step["name"] in ("github", "copy") for step in visit)


def _looked(visit: Sequence[Mapping[str, Any]]) -> bool:
    """The person asked something, or opened a project."""
    return any(step["name"] == "view" and (step["path"] == "/search" and step["detail"] or project_of(step["path"]) or step["path"] == "/compare" and step["detail"])
               for step in visit)


def _sums(rows: Sequence[Mapping[str, Any]]) -> dict[str, float]:
    human = [row for row in rows if row["name"] != AGENT]
    visits = _visits(human)
    read = sum(row["seconds"] for row in human)
    return {
        "people": len({row["person"] for row in human}),
        "visits": len(visits),
        "pages": sum(row["name"] == "view" for row in human),
        "searches": sum(row["name"] == "view" and row["path"] == "/search" and bool(row["detail"]) for row in human),
        "reached": sum(map(_reached, visits)),
        "seconds": round(read / len(visits)) if visits else 0,
    }


def _searches(visits: Sequence[Sequence[Mapping[str, Any]]]) -> list[dict[str, Any]]:
    """What people asked, the answer they got, and whether it was of use."""
    asked: dict[str, dict[str, Any]] = {}
    for visit in visits:
        seen: set[str] = set()
        for at, step in enumerate(visit):
            if step["name"] not in ("view", "leave") or step["path"] != "/search" or not step["detail"]:
                continue
            key = step["detail"].lower()
            one = asked.setdefault(key, {"query": step["detail"], "people": 0, "used": 0, "answer": "", "last": 0})
            # The page of an answer can change it after it opened; the last word is what the person read.
            one["answer"], one["last"] = step["answer"] or one["answer"], max(one["last"], step["at"])
            if key in seen or step["name"] == "leave":
                continue
            seen.add(key)
            one["people"] += 1
            # Of use: before the next search, the person opened something.
            for later in visit[at + 1:]:
                if later["name"] == "view" and later["path"] == "/search" and later["detail"].lower() != key:
                    break
                if later["name"] in ("github", "copy") or later["name"] == "view" and (
                        project_of(later["path"]) or later["path"] == "/compare"):
                    one["used"] += 1
                    break
    return sorted((one for one in asked.values() if one["people"]), key=lambda one: (-one["people"], -one["last"]))


def report(store: Visits, days: int, now: float | None = None) -> dict[str, Any]:
    """Everything the panel shows, about the last `days` days, today included."""
    now = time.time() if now is None else now
    today = datetime.fromtimestamp(now, ZONE).replace(hour=0, minute=0, second=0, microsecond=0)
    start = int((today - timedelta(days=days - 1)).timestamp())
    end = int(now) + 1
    rows = store.between(start, end)
    human = [row for row in rows if row["name"] != AGENT]
    visits = _visits(human)

    # The same stretch of time, just before: today until now, against yesterday until this hour.
    before = store.between(start - days * 86400, end - days * 86400)

    step = 3600 if days == 1 else 86400
    slots = 24 if days == 1 else days
    line = [{"label": f"{n:02d}h" if days == 1 else (today - timedelta(days=days - 1 - n)).strftime("%d/%m"), "people": set()}
            for n in range(slots)]
    for row in human:
        line[min((row["at"] - start) // step, slots - 1)]["people"].add(row["person"])

    sources: dict[str, dict[str, int]] = defaultdict(lambda: {"visits": 0, "looked": 0, "reached": 0})
    for visit in visits:
        one = sources[next((row["source"] for row in visit if row["source"]), "")]
        one["visits"] += 1
        one["looked"] += _looked(visit) or _reached(visit)
        one["reached"] += _reached(visit)

    opened: Counter[str] = Counter(project_of(row["path"]) for row in human if row["name"] == "view" and project_of(row["path"]))
    out: Counter[str] = Counter(row["detail"] for row in human if row["name"] == "github")
    people = {row["person"]: row for row in human}
    calls = [row for row in rows if row["name"] == AGENT]
    searches = _searches(visits)
    return {
        "days": days,
        "now": len({row["person"] for row in human if row["at"] > now - NOW_SECONDS}),
        "sums": _sums(rows),
        "before": _sums(before) if before else None,
        "line": [{"label": slot["label"], "people": len(slot["people"])} for slot in line],
        "funnel": [len(visits), sum(_looked(visit) or _reached(visit) for visit in visits), sum(map(_reached, visits))],
        "sources": sorted(({"name": name, **one} for name, one in sources.items()), key=lambda one: -one["visits"])[:15],
        "missing": [one for one in searches if one["answer"] == "gap"][:15],
        "ignored": [one for one in searches if one["answer"] in ("match", "fusion") and not one["used"]][:15],
        "searches": searches[:20],
        "projects": [{"name": name, "opened": opened[name], "out": out[name]} for name, _ in (opened + out).most_common(15)],
        "compared": Counter(row["detail"] for row in human if row["name"] == "view" and row["path"] == "/compare" and row["detail"]).most_common(10),
        "copied": Counter(row["detail"] for row in human if row["name"] == "copy").most_common(8),
        "pages": Counter(row["path"] for row in human if row["name"] == "view" and not project_of(row["path"])).most_common(12),
        "countries": Counter(row["country"] or "?" for row in people.values()).most_common(8),
        "devices": Counter(row["device"] for row in people.values()).most_common(),
        "errors": Counter(row["detail"] for row in human if row["name"] == "error").most_common(8),
        "agents": {"calls": len(calls), "who": len({row["person"] for row in calls}), "paths": Counter(row["path"] for row in calls).most_common()},
        "last": [dict(row) for row in reversed(human[-400:]) if row["name"] != "leave"][:25],
    }


class CountAgents:
    """Counts the calls of agents to the API and to the MCP server.

    A plain ASGI layer: it never touches the answer, so the streams of the MCP
    server pass as they are.
    """

    def __init__(self, app: Any, store: Visits) -> None:
        self.app, self.store = app, store

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] == "http" and scope["path"] in AGENT_PATHS:
            from starlette.concurrency import run_in_threadpool

            headers = {key.decode("latin-1"): value.decode("latin-1") for key, value in scope["headers"]}
            # A page of a browser says where it calls from. An agent does not.
            if "sec-fetch-site" not in headers:
                client = scope.get("client") or ("",)
                try:
                    await run_in_threadpool(
                        self.store.add, {"name": AGENT, "path": scope["path"]},
                        address=headers.get("cf-connecting-ip") or client[0], agent=headers.get("user-agent", "?"),
                        country=headers.get("cf-ipcountry", ""))
                except sqlite3.Error:
                    pass  # A counter never stops an answer.
        await self.app(scope, receive, send)


def parse(body: bytes) -> Mapping[str, Any]:
    """The event a page sent, or an empty one."""
    try:
        said = json.loads(body)
    except (ValueError, UnicodeDecodeError, RecursionError):
        return {}
    return said if isinstance(said, dict) else {}
