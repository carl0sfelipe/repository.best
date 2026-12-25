"""The queue of suggested repositories.

Anybody pastes a link. A model sorts it, the owner decides, and only then the
numbers are collected and the project joins the catalog:

    new -> sorted -> approved -> live
       \\-> closed (GitHub says no)   \\-> refused (the owner says no)

The queue is a SQLite file, shared by the site, which writes suggestions and
decisions, and by the worker, `bin/suggestion-worker.py`, which does the rest.
"""

import hashlib
import json
import os
import re
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .wall import distinctive, is_public

DB_PATH_ENV = "RB_SUGGESTIONS_DB_PATH"
DEFAULT_DB = Path(__file__).resolve().parents[2] / "data" / "suggestions.sqlite3"

NEW, SORTED, APPROVED, LIVE, REFUSED, CLOSED = "new", "sorted", "approved", "live", "refused", "closed"

# Who sent a suggestion: a person, an agent, or our search for a request that
# the catalog could not answer.
HUMAN, AGENT, MACHINE = "human_suggest", "agent_suggest", "gap_worker"

# What one visitor, and everybody together, may send in a day.
MAX_LINKS = 20
PER_VISITOR = 30
PER_DAY = 300
# Requests without an answer that are looked for on GitHub in one day.
GAPS_PER_DAY = 20
# The worker stops trying after this many failures in a row for one project.
MAX_TRIES = 3

_NAME_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9._-]{1,100}")
_LINK_RE = re.compile(r"^(?:https?://)?(?:www\.)?github\.com/", re.I)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS suggestion (
    repo TEXT PRIMARY KEY COLLATE NOCASE, status TEXT NOT NULL, created TEXT NOT NULL, updated TEXT NOT NULL,
    times INTEGER NOT NULL DEFAULT 1, tries INTEGER NOT NULL DEFAULT 0, reason TEXT NOT NULL DEFAULT '',
    facts TEXT NOT NULL DEFAULT '{}', advice TEXT NOT NULL DEFAULT '{}',
    category TEXT NOT NULL DEFAULT '', replaces TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS sent (day TEXT NOT NULL, who TEXT NOT NULL, links INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, who));
CREATE TABLE IF NOT EXISTS tokens (day TEXT PRIMARY KEY, used INTEGER NOT NULL DEFAULT 0,
    calls INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS dollars (day TEXT PRIMARY KEY, used REAL NOT NULL DEFAULT 0,
    calls INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS gap (slug TEXT PRIMARY KEY, wanted TEXT NOT NULL, words TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL, created TEXT NOT NULL, updated TEXT NOT NULL, times INTEGER NOT NULL DEFAULT 1,
    tries INTEGER NOT NULL DEFAULT 0, found INTEGER NOT NULL DEFAULT 0, reason TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS setting (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


class TooMany(Exception):
    """The visitor, or everybody together, reached the limit of the day."""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def today() -> str:
    return now()[:10]


def parse_links(text: str) -> tuple[list[str], list[str]]:
    """The repositories named in a text, and the pieces that are not one."""
    found: dict[str, str] = {}
    wrong: list[str] = []
    for piece in re.split(r"[\s,;]+", str(text)[:8000]):
        if not piece:
            continue
        path = re.split(r"[?#]", _LINK_RE.sub("", piece))[0].strip("/")
        name = "/".join(path.split("/")[:2]).removesuffix(".git")
        # Without the address of GitHub, only a bare owner/name is a repository.
        if _NAME_RE.fullmatch(name) and (_LINK_RE.match(piece) or path == name):
            found.setdefault(name.lower(), name)
        else:
            wrong.append(piece[:80])
    return list(found.values()), wrong


class Suggestions:
    """The queue. Every method is one short transaction."""

    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path or os.environ.get(DB_PATH_ENV) or DEFAULT_DB)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(self.path, timeout=15, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.executescript(_SCHEMA)
        # Who sent it, and the request it answers when a machine found it.
        have = {row["name"] for row in self._db.execute("PRAGMA table_info(suggestion)")}
        for column, start in (("origin", HUMAN), ("wanted", "")):
            if column not in have:
                try:
                    self._db.execute(f"ALTER TABLE suggestion ADD COLUMN {column} TEXT NOT NULL DEFAULT '{start}'")
                except sqlite3.OperationalError:  # the other process added it first
                    pass

    def close(self) -> None:
        self._db.close()

    @contextmanager
    def _write(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield self._db
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
            self._db.execute("COMMIT")

    def _all(self, sql: str, *values: Any) -> list[dict[str, Any]]:
        with self._lock:
            rows = [dict(row) for row in self._db.execute(sql, values)]
        for row in rows:
            for key in ("facts", "advice"):
                if key in row:
                    row[key] = json.loads(row[key])
        return rows

    def _salt(self, db: sqlite3.Connection) -> str:
        db.execute("INSERT OR IGNORE INTO setting VALUES ('salt', ?)", (secrets.token_hex(16),))
        return str(db.execute("SELECT value FROM setting WHERE key = 'salt'").fetchone()[0])

    def add(self, repos: list[str], visitor: str, trusted: bool = False, origin: str = HUMAN, wanted: str = "") -> int:
        """Queue repositories. Returns how many were not in the queue yet.

        The address of the visitor is not kept: only a salted hash of it, for
        the limit of the day.
        """
        day, added = today(), 0
        with self._write() as db:
            who = hashlib.sha256(f"{self._salt(db)}{day}{visitor}".encode()).hexdigest()[:24]
            if not trusted:
                mine = db.execute("SELECT links FROM sent WHERE day = ? AND who = ?", (day, who)).fetchone()
                everybody = db.execute("SELECT COALESCE(SUM(links), 0) FROM sent WHERE day = ?", (day,)).fetchone()[0]
                if (mine[0] if mine else 0) + len(repos) > PER_VISITOR or everybody + len(repos) > PER_DAY:
                    raise TooMany
                db.execute("DELETE FROM sent WHERE day < ?", (day,))
                db.execute("INSERT INTO sent VALUES (?, ?, ?) ON CONFLICT (day, who) DO UPDATE SET links = links + excluded.links",
                           (day, who, len(repos)))
            for repo in repos:
                if db.execute("UPDATE suggestion SET times = times + 1 WHERE repo = ?", (repo,)).rowcount:
                    continue
                db.execute("INSERT INTO suggestion (repo, status, created, updated, origin, wanted) VALUES (?, ?, ?, ?, ?, ?)",
                           (repo, NEW, now(), now(), origin, wanted))
                added += 1
        return added

    def get(self, repo: str) -> dict[str, Any] | None:
        rows = self._all("SELECT * FROM suggestion WHERE repo = ?", repo)
        return rows[0] if rows else None

    def listed(self, status: str, limit: int = 100, newest: bool = False) -> list[dict[str, Any]]:
        order = "updated DESC" if newest else "created, rowid"
        return self._all(f"SELECT * FROM suggestion WHERE status = ? ORDER BY {order} LIMIT ?", status, limit)

    def waiting(self, status: str) -> list[dict[str, Any]]:
        """What the worker can still try, the least tried first."""
        return self._all("SELECT * FROM suggestion WHERE status = ? AND tries < ? ORDER BY tries, created, rowid",
                         status, MAX_TRIES)

    def counts(self) -> dict[str, int]:
        return {row["status"]: row["n"] for row in self._all("SELECT status, COUNT(*) n FROM suggestion GROUP BY status")}

    def move(self, repo: str, before: str, after: str, **fields: Any) -> bool:
        """Change the state of a suggestion, only if it still is in `before`."""
        values = {"tries": 0, "reason": "", **fields}
        for key in ("facts", "advice"):
            if key in values:
                values[key] = json.dumps(values[key], ensure_ascii=False)
        names = ", ".join(f"{key} = ?" for key in values)
        with self._write() as db:
            return bool(db.execute(
                f"UPDATE suggestion SET status = ?, updated = ?, {names} WHERE repo = ? AND status = ?",
                (after, now(), *values.values(), repo, before)).rowcount)

    def failed(self, repo: str, reason: str) -> None:
        """Note a failure; the worker tries again later."""
        with self._write() as db:
            db.execute("UPDATE suggestion SET tries = tries + 1, reason = ?, updated = ? WHERE repo = ?",
                       (reason[:300], now(), repo))

    def retry(self, repo: str) -> None:
        with self._write() as db:
            db.execute("UPDATE suggestion SET tries = 0, reason = '' WHERE repo = ? AND status IN (?, ?)",
                       (repo, NEW, APPROVED))

    def refresh(self, repo: str, facts: dict[str, Any]) -> None:
        """New numbers from GitHub for a project that is already live."""
        with self._write() as db:
            db.execute("UPDATE suggestion SET facts = ?, updated = ? WHERE repo = ? AND status = ?",
                       (json.dumps(facts, ensure_ascii=False), now(), repo, LIVE))

    def live_rows(self) -> list[dict[str, Any]]:
        """The approved projects, in the shape of the catalog."""
        return [row["facts"] | {"category": row["category"], "saas_replaced": row["replaces"]}
                | {key: row["advice"][name] for key, name in (("summary_pt", "what"), ("summary_en", "what_en")) if row["advice"].get(name)}
                for row in self._all("SELECT * FROM suggestion WHERE status = ? ORDER BY created, rowid", LIVE)]

    def version(self) -> str:
        """Changes when the live projects change."""
        row = self._all("SELECT COUNT(*) n, COALESCE(MAX(updated), '') u FROM suggestion WHERE status = ?", LIVE)[0]
        return f'{row["n"]}/{row["u"]}'

    # The tokens of the day. A call is paid for before it is made, with the
    # most it can cost, and corrected after: a crash never spends for free.

    def reserve(self, tokens: int, limit: int) -> str | None:
        """Hold tokens back for one call. The day they belong to, or None when
        the limit of the day does not have them."""
        day = today()
        with self._write() as db:
            db.execute("INSERT OR IGNORE INTO tokens (day) VALUES (?)", (day,))
            done = db.execute("UPDATE tokens SET used = used + ?, calls = calls + 1 WHERE day = ? AND used + ? <= ?",
                              (tokens, day, tokens, limit)).rowcount
        return day if done else None

    def settle(self, day: str, reserved: int, used: int) -> None:
        with self._write() as db:
            db.execute("UPDATE tokens SET used = MAX(0, used + ?) WHERE day = ?", (used - reserved, day))

    def spent(self) -> tuple[int, int]:
        """The tokens and the calls of today."""
        rows = self._all("SELECT used, calls FROM tokens WHERE day = ?", today())
        return (rows[0]["used"], rows[0]["calls"]) if rows else (0, 0)



    # DeepSeek is paid in dollars: the same rule, with another coin.

    def reserve_usd(self, usd: float, limit: float) -> str | None:
        day = today()
        with self._write() as db:
            db.execute("INSERT OR IGNORE INTO dollars (day) VALUES (?)", (day,))
            done = db.execute("UPDATE dollars SET used = used + ?, calls = calls + 1 WHERE day = ? AND used + ? <= ?",
                              (usd, day, usd, limit)).rowcount
        return day if done else None

    def settle_usd(self, day: str, reserved: float, used: float) -> None:
        with self._write() as db:
            db.execute("UPDATE dollars SET used = MAX(0, used + ?) WHERE day = ?", (used - reserved, day))

    def spent_usd(self) -> tuple[float, int]:
        rows = self._all("SELECT used, calls FROM dollars WHERE day = ?", today())
        return (rows[0]["used"], rows[0]["calls"]) if rows else (0.0, 0)

    # The requests the catalog could not answer, one job for each.

    def miss(self, wanted: str, words: str = "") -> bool:
        """Ask the worker to look for a request. The same words in another
        order are the same job, and so is a need we know, in any language.
        True when the job is new."""
        slug = "-".join(sorted(distinctive(words or wanted)))[:200]
        if not slug or not is_public(wanted):
            return False
        with self._write() as db:
            if db.execute("UPDATE gap SET times = times + 1 WHERE slug = ?", (slug,)).rowcount:
                return False
            db.execute("INSERT INTO gap (slug, wanted, words, status, created, updated) VALUES (?, ?, ?, ?, ?, ?)",
                       (slug, wanted, words, NEW, now(), now()))
        return True

    def next_gap(self) -> dict[str, Any] | None:
        """The most wanted request that nobody looked for, within the limit of the day."""
        done = self._all("SELECT COUNT(*) n FROM gap WHERE status <> ? AND updated >= ?", NEW, today())[0]["n"]
        if done >= GAPS_PER_DAY:
            return None
        rows = self._all("SELECT * FROM gap WHERE status = ? AND tries < ? ORDER BY tries, times DESC, created LIMIT 1", NEW, MAX_TRIES)
        return rows[0] if rows else None

    def looked(self, slug: str, found: int = 0, reason: str = "", again: bool = False) -> None:
        """Close one job, or note a failure when it should be tried again."""
        with self._write() as db:
            db.execute("UPDATE gap SET status = ?, found = ?, reason = ?, updated = ?, tries = tries + ? WHERE slug = ?",
                       (NEW if again else CLOSED, found, reason[:300], now(), int(again), slug))

    def gaps(self, limit: int = 20) -> list[dict[str, Any]]:
        return self._all("SELECT * FROM gap ORDER BY status = ? DESC, updated DESC LIMIT ?", NEW, limit)
