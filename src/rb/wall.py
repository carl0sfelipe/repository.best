"""The wall of searches the catalog did not cover.

The wall is a small SQLite database. Every search the engine could not
answer is recorded here, so that the demand for a missing repository is
visible instead of being lost.

Two queries are the same demand when their distinctive tokens overlap
enough. The distinctive tokens are the tokens of the query minus the intent
boilerplate ("open source alternative to ..."), which carries no signal
about what is actually being asked for. The boilerplate list is the one the
search engine already uses, `rb.search.STOPWORDS`, so the wall and the
engine agree on what a filler word is.

Two demands are considered the same when either the Jaccard index of their
distinctive token sets reaches `SIMILARITY_THRESHOLD`, or one set contains
the other and the smaller one has at least two tokens. The Jaccard index is
the size of the intersection divided by the size of the union; the
containment rule catches a demand named briefly ("datadog logs") against
the same demand named in full ("alternative to datadog for logs").
"""

import hashlib
import os
import re
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from .search import STOPWORDS, fold

# Two recorded queries are the same demand when their distinctive tokens
# overlap at least this much. The measure is the Jaccard index of the two
# token sets, and a query whose smaller token set has at least two tokens
# also counts as the same demand when one set contains the other.
SIMILARITY_THRESHOLD = 0.55

# The smallest set that can stand for a demand on its own in the
# containment rule. A single token is too broad to identify a demand.
MIN_CONTAINED_TOKENS = 2

# Tokens are the lowercase alphanumeric runs of a query, of at least two
# characters. Single characters carry no signal.
_TOKEN_RE = re.compile(r"[a-z0-9]+")
MIN_TOKEN_LENGTH = 2

# Environment variable that overrides the location of the database file.
DB_PATH_ENV = "RB_WALL_DB_PATH"

# Name of the database file created inside data/ by default.
DB_FILENAME = "answer-wall.sqlite3"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS unanswered (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    query TEXT NOT NULL,
    occurrences INTEGER NOT NULL DEFAULT 1,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL)
"""


# Who voted is a short piece of a hash: enough to know the same person again
# on the same request, and too short to find the address it came from.
_VOTES = """
CREATE TABLE IF NOT EXISTS vote (
    demand INTEGER NOT NULL,
    voter TEXT NOT NULL,
    at TEXT NOT NULL,
    PRIMARY KEY (demand, voter))
"""
VOTER_LENGTH = 5

_SELECT = (
    "SELECT id, query, occurrences, first_seen, last_seen, "
    "(SELECT COUNT(*) FROM vote WHERE demand = unanswered.id) AS votes FROM unanswered ")


@dataclass(frozen=True)
class UnansweredQuery:
    """One recorded search that the catalog did not cover."""
    id: int
    query: str
    occurrences: int
    first_seen: str
    last_seen: str
    votes: int = 0


def normalize(query: str) -> frozenset[str]:
    """The token set of `query`: lowercase alphanumeric runs of at least two
    characters, as a set."""
    return frozenset(
        token
        for token in _TOKEN_RE.findall(fold(str(query)))
        if len(token) >= MIN_TOKEN_LENGTH
    )


def distinctive(query: str) -> frozenset[str]:
    """The tokens of `query` that say what is being asked for.

    The intent boilerplate is dropped, because every demand in this
    directory starts with words like "open source alternative to" and those
    words alone would make two unrelated demands look like the same one.
    When a query is made only of boilerplate, its full token set is kept,
    so that it can still be compared with another such query.
    """
    tokens = normalize(query)
    signal = tokens - STOPWORDS
    return signal or tokens


def similarity(left: frozenset[str], right: frozenset[str]) -> float:
    """How much two token sets overlap: 1.0 for the same set, 0.0 for two
    sets that do not intersect.

    The measure is the Jaccard index, except that one set containing the
    other scores 1.0 when the contained set has at least
    MIN_CONTAINED_TOKENS tokens: a demand named briefly is the same demand
    named in full.
    """
    if not left and not right:
        return 1.0
    union = left | right
    if not union:
        return 1.0
    overlap = len(left & right)
    if (
        overlap
        and min(len(left), len(right)) >= MIN_CONTAINED_TOKENS
        and (left <= right or right <= left)
    ):
        return 1.0
    return overlap / len(union)


# The wall is on the home page, and anyone can write on it by searching. An
# address, a phone number or a page of text is not a request for software.
_NOT_PUBLIC_RE = re.compile(r"https?:|www\.|@|\b[\w-]+\.(?:com|net|org|io|ru|cn|xyz|top)\b|\d{6,}|[<>{}\[\]\\|]", re.I)
MAX_PUBLIC_LENGTH = 120

_PORTUGUESE = frozenset(
    "de da do das dos para com que uma um em ao aos por sem meu minha meus minhas gerador criar fazer "
    "alternativa alternativas anuncios vendas financas quero preciso mandar controlar".split()
)


# What the owner took off the page, one request on each line. The database
# keeps it: this file is a decision about the page, and it can be undone.
HIDDEN_PATH = Path(__file__).resolve().parents[2] / "data" / "wall-hidden.txt"


@lru_cache(maxsize=1)
def hidden() -> frozenset[str]:
    """The requests that are not shown."""
    if not HIDDEN_PATH.is_file():
        return frozenset()
    lines = HIDDEN_PATH.read_text(encoding="utf-8").splitlines()
    return frozenset(fold(line.strip()) for line in lines if line.strip() and not line.startswith("#"))


def is_public(query: str) -> bool:
    """True when a request can be shown to everybody. One word alone does not
    say what somebody needs."""
    text = str(query).strip()
    return (
        len(text) <= MAX_PUBLIC_LENGTH and len(text.split()) > 1
        and not _NOT_PUBLIC_RE.search(text) and fold(text) not in hidden()
    )


def language_of(query: str) -> str:
    """"pt" when the request looks Portuguese, "en" when it does not."""
    text = str(query)
    if any(ord(char) > 127 and char.isalpha() for char in text):
        return "pt"
    return "pt" if _PORTUGUESE & set(_TOKEN_RE.findall(fold(text))) else "en"


def same_demand(left: str, right: str) -> bool:
    """True when two queries ask for the same thing."""
    return similarity(distinctive(left), distinctive(right)) >= SIMILARITY_THRESHOLD


def default_db_path() -> Path:
    """Where the wall database lives.

    The `RB_WALL_DB_PATH` environment variable overrides the location, which
    is how the tests keep their database out of the repository. By default
    the file is created inside data/.
    """
    override = os.environ.get(DB_PATH_ENV)
    if override:
        return Path(override)
    repository_root = Path(__file__).resolve().parents[2]
    return repository_root / "data" / DB_FILENAME


class AnswerWall:
    """The public wall of searches the catalog did not cover.

    Deduplication is lexical: two queries are the same demand when their
    normalized token sets overlap at least as much as the threshold passed to
    record(). The threshold is a constant of this module, named and documented.
    """

    def __init__(self, path: Path) -> None:
        """Open (or create) the SQLite database at `path`."""
        self.path = Path(path)
        if self.path.parent and str(self.path.parent) not in ("", "."):
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._connection = sqlite3.connect(
            str(self.path), check_same_thread=False, timeout=10.0
        )
        self._connection.row_factory = sqlite3.Row
        with self._lock:
            self._connection.execute(_SCHEMA)
            self._connection.execute(_VOTES)
            self._connection.commit()

    def _connect(self) -> sqlite3.Connection:
        """The live database connection.

        A closed wall is reopened on demand, so that a tool that outlives
        the request that opened it still reads the wall.
        """
        if self._connection is None:
            self._connection = sqlite3.connect(
                str(self.path), check_same_thread=False, timeout=10.0
            )
            self._connection.row_factory = sqlite3.Row
        return self._connection

    def record(self, query: str) -> UnansweredQuery:
        """Record a gap, or bump the occurrence count of an equivalent one."""
        text = str(query).strip()
        tokens = distinctive(text)
        now = datetime.now(timezone.utc).isoformat()

        with self._lock:
            connection = self._connect()
            rows = connection.execute(
                "SELECT id, query, occurrences, first_seen, last_seen "
                "FROM unanswered ORDER BY id"
            ).fetchall()

            best_id: int | None = None
            best_score = 0.0
            for row in rows:
                score = similarity(tokens, distinctive(row["query"]))
                if score >= SIMILARITY_THRESHOLD and score > best_score:
                    best_id = int(row["id"])
                    best_score = score

            if best_id is not None:
                connection.execute(
                    "UPDATE unanswered SET occurrences = occurrences + 1, "
                    "last_seen = ? WHERE id = ?",
                    (now, best_id),
                )
                connection.commit()
                return self._get(best_id)

            cursor = connection.execute(
                "INSERT INTO unanswered (query, occurrences, first_seen, last_seen) "
                "VALUES (?, 1, ?, ?)",
                (text, now, now),
            )
            connection.commit()
            return self._get(int(cursor.lastrowid))

    def list_all(self, limit: int = 50) -> list[UnansweredQuery]:
        """The wall, most demanded first."""
        with self._lock:
            rows = self._connect().execute(
                _SELECT + "ORDER BY occurrences + votes DESC, last_seen DESC, id ASC LIMIT ?",
                (int(limit),),
            ).fetchall()
        return [
            UnansweredQuery(
                id=int(row["id"]),
                query=str(row["query"]),
                occurrences=int(row["occurrences"]),
                first_seen=str(row["first_seen"]),
                last_seen=str(row["last_seen"]),
                votes=int(row["votes"]),
            )
            for row in rows
        ]

    def get(self, demand: int) -> UnansweredQuery | None:
        """One request of the wall."""
        with self._lock:
            return self._get(demand)

    def upvote(self, demand: int, visitor: str) -> UnansweredQuery | None:
        """Count somebody who needs the same thing, once for each address."""
        voter = hashlib.sha256(f"{demand} {visitor}".encode()).hexdigest()[:VOTER_LENGTH]
        with self._lock:
            if self._get(demand) is None:
                return None
            connection = self._connect()
            connection.execute("INSERT OR IGNORE INTO vote (demand, voter, at) VALUES (?, ?, ?)",
                               (demand, voter, datetime.now(timezone.utc).date().isoformat()))
            connection.commit()
            return self._get(demand)

    def close(self) -> None:
        """Close the database."""
        with self._lock:
            if self._connection is not None:
                self._connection.close()
                self._connection = None

    def _get(self, row_id: int) -> UnansweredQuery | None:
        row = self._connect().execute(
            _SELECT + "WHERE id = ?",
            (row_id,),
        ).fetchone()
        if row is None:
            return None
        return UnansweredQuery(
            id=int(row["id"]),
            query=str(row["query"]),
            occurrences=int(row["occurrences"]),
            first_seen=str(row["first_seen"]),
            last_seen=str(row["last_seen"]),
            votes=int(row["votes"]),
        )
