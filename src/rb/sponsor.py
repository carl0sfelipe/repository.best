"""The first version of a missing project, sponsored by llms.surf.

A person asks for something nobody has made. They sign in with GitHub, the
model writes a first version, and the repository is created in THEIR account:
they are its first maintainer. llms.surf pays for the tokens.

What keeps it safe:
  * nothing the model writes ever runs here. Files are checked as text, and
    shown escaped;
  * signing in asks GitHub for no permission. Creating the repository asks for
    one, uses it once, and gives it back; no GitHub token is stored;
  * only what the search says is missing can be built.

What feeds the library of llms.surf: each build leaves a trace (the request,
the plan, what the checker found, what the review changed, the tokens) without
the name of the person. `python -m rb.sponsor specs DIR` turns the good ones
into drafts of specs, for a person to review.

What keeps the cache: the stack of `data/factory` first, then the request, then
each step. The talk only grows, and what the model said goes back byte by byte.

What keeps it cheap: one first version per account every 30 days, accounts
at least 30 days old, few attempts a day, and a budget per day of its own.

Settings, from the environment: DEEPSEEK_API_KEY, RB_GITHUB_CLIENT_ID,
RB_GITHUB_CLIENT_SECRET, RB_PUBLIC_URL, RB_BUILD_DAILY_USD,
RB_SPONSOR_DB_PATH. Without the first three the offer is not shown.
"""

import ast
import base64
import hashlib
import io
import json
import logging
import os
import re
import secrets
import sqlite3
import threading
import time
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Sequence
from urllib.parse import urlencode

import httpx

from .assist import MODEL, URL, price

log = logging.getLogger("uvicorn.error")

GRANT_DAYS = 30
MIN_ACCOUNT_DAYS = 30
ATTEMPTS_PER_DAY = 3
MAX_PARALLEL = 2
DAILY_USD = 1.0
# The most one build can cost, held back while it runs.
BUILD_CEILING_USD = 0.08
MAX_OUTPUT_TOKENS = 16_000
TIMEOUT_SECONDS = 400.0
SESSION_DAYS = 30
STATE_SECONDS = 900
MAX_DETAILS = 600

MAX_FILES = 16
MAX_FILE_CHARS = 40_000
MAX_TOTAL_CHARS = 150_000

_PATH_RE = re.compile(r"(?:[A-Za-z0-9_][A-Za-z0-9._-]*/){0,4}[A-Za-z0-9_][A-Za-z0-9._-]*")
_DOTFILES = {".gitignore", ".env.example"}
_SECRET_RE = re.compile(r"\b(?:sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|AKIA[A-Z0-9]{16})\b|-----BEGIN [A-Z ]*PRIVATE KEY")

FACTORY = Path(__file__).resolve().parents[2] / "data" / "factory"


@lru_cache(maxsize=1)
def stack() -> str:
    """The part of the context that is the same for every build."""
    return "\n\n".join(path.read_text(encoding="utf-8").strip() for path in sorted(FACTORY.glob("[0-9]*.md")))


PLAN = 'Make the plan. Answer {"name": "short-repository-name", "domain": "technical area in one or two words, like api-orchestration", "summary": "one sentence", "files": [{"path": "...", "purpose": "..."}], "flow": ["what happens, step by step"], "left_out": ["..."]}'
WRITE = 'Write every file of the plan, complete. Answer {"files": [{"path": "...", "content": "..."}]}'
REVIEW = 'Review the files as a strict engineer who has to run them today: imports, names that do not exist, wrong arguments, tests that cannot pass, steps of the README that do not match the code, unsafe handling of input. Answer {"files": [{"path": "...", "content": "the complete corrected file"}]} with only the files that change, or {"files": []}.'

_SCHEMA = """
CREATE TABLE IF NOT EXISTS account (id INTEGER PRIMARY KEY, login TEXT NOT NULL, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS session (token TEXT PRIMARY KEY, account INTEGER NOT NULL, expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS pending (state TEXT PRIMARY KEY, created REAL NOT NULL, verifier TEXT NOT NULL,
    query TEXT NOT NULL, build TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS used (who TEXT NOT NULL, at REAL NOT NULL, build TEXT PRIMARY KEY, granted INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS build (id TEXT PRIMARY KEY, account INTEGER NOT NULL, query TEXT NOT NULL,
    language TEXT NOT NULL, status TEXT NOT NULL, stage TEXT NOT NULL, created REAL NOT NULL,
    name TEXT NOT NULL DEFAULT '', summary TEXT NOT NULL DEFAULT '', files TEXT NOT NULL DEFAULT '{}',
    reason TEXT NOT NULL DEFAULT '', usd REAL NOT NULL DEFAULT 0, repo TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS trace (build TEXT PRIMARY KEY, at REAL NOT NULL, outcome TEXT NOT NULL,
    query TEXT NOT NULL, plan TEXT NOT NULL, found TEXT NOT NULL, changed TEXT NOT NULL, steps TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS spend (day TEXT PRIMARY KEY, started INTEGER NOT NULL DEFAULT 0,
    done INTEGER NOT NULL DEFAULT 0, failed INTEGER NOT NULL DEFAULT 0, refused INTEGER NOT NULL DEFAULT 0,
    blocked INTEGER NOT NULL DEFAULT 0, published INTEGER NOT NULL DEFAULT 0, hit INTEGER NOT NULL DEFAULT 0,
    miss INTEGER NOT NULL DEFAULT 0, usd REAL NOT NULL DEFAULT 0);
"""


class Denied(Exception):
    """The person cannot do this now. `code` picks the sentence of the page."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class BadBuild(Exception):
    """What the model wrote cannot be used."""


class Refused(Exception):
    """The model will not build this."""


@dataclass(frozen=True)
class Account:
    id: int
    login: str


@dataclass(frozen=True)
class Build:
    """One first version. `status`: working, done, failed or refused."""

    id: str
    account: int
    query: str
    status: str
    stage: str
    name: str
    summary: str
    files: dict[str, str]
    reason: str
    repo: str


def today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def check_files(items: Any) -> dict[str, str]:
    """The files that may go to a repository, or `BadBuild`."""
    files: dict[str, str] = {}
    for item in items if isinstance(items, list) else []:
        path, content = (item.get("path"), item.get("content")) if isinstance(item, dict) else (None, None)
        if not isinstance(path, str) or not isinstance(content, str):
            raise BadBuild("a file without a path or a content")
        if path not in _DOTFILES and not _PATH_RE.fullmatch(path):
            raise BadBuild("a path that is not allowed")
        if path.upper() in ("LICENSE", "LICENSE.MD", "LICENSE.TXT"):
            continue
        if len(content) > MAX_FILE_CHARS or "\0" in content:
            raise BadBuild(f"{path} is too long")
        if _SECRET_RE.search(content):
            raise BadBuild(f"{path} has something that looks like a key")
        files[path] = content
    return files


def problems(files: dict[str, str]) -> list[str]:
    """What is wrong with the whole, found by reading and never by running."""
    found = []
    if "README.md" not in files:
        found.append("README.md is missing")
    if len(files) < 2 or len(files) > MAX_FILES:
        found.append(f"there are {len(files)} files")
    if sum(map(len, files.values())) > MAX_TOTAL_CHARS:
        found.append("the files are too long")
    if any(other.startswith(path + "/") for path in files for other in files):
        found.append("a path is a file and a folder")
    for path, content in files.items():
        try:
            if path.endswith(".py"):
                ast.parse(content)
            elif path.endswith(".json"):
                json.loads(content)
        except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
            found.append(f"{path}: {type(exc).__name__}: {str(exc)[:120]}")
    return found


def clean_name(name: Any, fallback: str) -> str:
    """A repository name GitHub accepts."""
    text = re.sub(r"[^a-z0-9]+", "-", str(name or "").lower()).strip("-")[:60].strip("-")
    return text or fallback


def mit(login: str) -> str:
    """The licence of every first version."""
    return f"""MIT License

Copyright (c) {datetime.now(timezone.utc).year} {login}

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""


def credit(login: str, language: str) -> str:
    """The last lines of the README: who keeps it, who paid, and the truth
    that nobody ran it yet."""
    if language == "en":
        return (f"\n\n---\n\nMaintained by [@{login}](https://github.com/{login}). The first version was written by AI from a "
                "request on [repository.best](https://dev.repository.best) and sponsored by [llms.surf](https://llms.surf). "
                "It was not run or reviewed by a person before it was delivered.\n")
    return (f"\n\n---\n\nMantido por [@{login}](https://github.com/{login}). A primeira versão foi escrita por IA a partir de um "
            "pedido no [repository.best](https://dev.repository.best) e patrocinada pelo [llms.surf](https://llms.surf). "
            "Ninguém executou nem revisou o código antes da entrega.\n")


def pack(build: Build) -> bytes:
    """The files as a zip, inside one folder."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, content in build.files.items():
            archive.writestr(f"{build.name}/{path}", content)
    return out.getvalue()


class GitHub:
    """The few calls to GitHub, kept apart so the tests can replace them."""

    API = "https://api.github.com"

    def __init__(self, client_id: str, client_secret: str, callback: str) -> None:
        self.client_id, self._secret, self.callback = client_id, client_secret, callback

    def authorize_url(self, state: str, verifier: str, scope: str) -> str:
        digest = hashlib.sha256(verifier.encode()).digest()
        return "https://github.com/login/oauth/authorize?" + urlencode({
            "client_id": self.client_id, "redirect_uri": self.callback, "state": state, "scope": scope,
            "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode(), "code_challenge_method": "S256"})

    def token(self, code: str, verifier: str) -> str:
        response = httpx.post("https://github.com/login/oauth/access_token", timeout=20.0,
                              headers={"Accept": "application/json"},
                              data={"client_id": self.client_id, "client_secret": self._secret, "code": code,
                                    "redirect_uri": self.callback, "code_verifier": verifier})
        response.raise_for_status()
        token = response.json().get("access_token")
        if not token:
            raise Denied("login")
        return str(token)

    def _call(self, token: str, method: str, path: str, body: dict | None = None) -> httpx.Response:
        return httpx.request(method, self.API + path, json=body, timeout=30.0,
                             headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})

    def user(self, token: str) -> dict[str, Any]:
        response = self._call(token, "GET", "/user")
        response.raise_for_status()
        return response.json()

    def give_back(self, token: str) -> None:
        """End the permission, so nothing of ours stays in the account."""
        try:
            httpx.request("DELETE", f"{self.API}/applications/{self.client_id}/grant", timeout=20.0,
                          auth=(self.client_id, self._secret), json={"access_token": token},
                          headers={"Accept": "application/vnd.github+json"}).raise_for_status()
        except httpx.HTTPError as exc:
            log.warning("sponsor: a GitHub permission was not given back: %s", type(exc).__name__)

    def create(self, token: str, build: Build) -> str:
        """A public repository with everything in one commit. Its full name."""
        for suffix in ("", "-2", "-3", "-" + build.id[:5].lower().strip("-_")):
            response = self._call(token, "POST", "/user/repos", {
                "name": build.name + suffix, "description": build.summary[:300], "auto_init": True, "private": False})
            if response.status_code != 422:
                break
        response.raise_for_status()
        repo = response.json()
        root, branch = f'/repos/{repo["full_name"]}/git', repo["default_branch"]
        for wait in (0.5, 1, 2, 3, 0):
            # The first commit takes a moment to show up.
            head = self._call(token, "GET", f"{root}/ref/heads/{branch}")
            if head.status_code == 200:
                break
            time.sleep(wait)
        head.raise_for_status()
        tree = self._call(token, "POST", f"{root}/trees", {"tree": [
            {"path": path, "mode": "100644", "type": "blob", "content": content}
            for path, content in build.files.items()]})
        tree.raise_for_status()
        commit = self._call(token, "POST", f"{root}/commits", {
            "message": "First version\n\nWritten by AI, sponsored by llms.surf.",
            "tree": tree.json()["sha"], "parents": [head.json()["object"]["sha"]]})
        commit.raise_for_status()
        self._call(token, "PATCH", f"{root}/refs/heads/{branch}", {"sha": commit.json()["sha"]}).raise_for_status()
        return str(repo["full_name"])


class Sponsor:
    """Accounts, grants, builds and their bill."""

    def __init__(self, key: str, github: GitHub, path: Path, daily_usd: float = DAILY_USD,
                 send: Callable[[dict], dict] | None = None, salt: str = "") -> None:
        self._key, self.github, self.daily_usd = key, github, daily_usd
        self._send = send or self._post
        self._salt = hashlib.sha256(salt.encode()).digest()
        self._lock = threading.RLock()
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False, timeout=10.0)
        self._db.row_factory = sqlite3.Row
        with self._lock, self._db:
            self._db.executescript(_SCHEMA)
            # A build cut by a restart is nobody's fault: the grant comes back.
            self._db.execute("UPDATE used SET granted = 0 WHERE build IN (SELECT id FROM build WHERE status = 'working')")
            self._db.execute("UPDATE build SET status = 'failed', reason = 'restart' WHERE status = 'working'")

    # --- the account -----------------------------------------------------

    def begin(self, query: str, build: str = "") -> tuple[str, str]:
        """Send the person to GitHub: the state, and where to go. Only
        creating a repository asks for a permission."""
        state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
        with self._lock, self._db:
            self._db.execute("DELETE FROM pending WHERE created < ?", (time.time() - STATE_SECONDS,))
            self._db.execute("INSERT INTO pending VALUES (?, ?, ?, ?, ?)", (state, time.time(), verifier, query, build))
        return state, self.github.authorize_url(state, verifier, "public_repo" if build else "")

    def finish(self, state: str, code: str, account: Account | None) -> tuple[str, str, str]:
        """GitHub sent the person back: (session token, query, build). The
        session is empty when the trip was to create a repository."""
        with self._lock, self._db:
            row = self._db.execute("DELETE FROM pending WHERE state = ? AND created > ? RETURNING verifier, query, build",
                                   (state, time.time() - STATE_SECONDS)).fetchone()
        if row is None:
            raise Denied("login")
        token = self.github.token(code, row["verifier"])
        try:
            user = self.github.user(token)
            if row["build"]:
                if account is None or account.id != int(user["id"]):
                    raise Denied("other-account")
                self._publish(token, account, row["build"])
                return "", row["query"], row["build"]
            return self._sign_in(user), row["query"], ""
        finally:
            self.github.give_back(token)

    def _sign_in(self, user: dict[str, Any]) -> str:
        born = datetime.fromisoformat(str(user["created_at"]).replace("Z", "+00:00"))
        if (datetime.now(timezone.utc) - born).days < MIN_ACCOUNT_DAYS:
            raise Denied("new-account")
        token, now = secrets.token_urlsafe(32), time.time()
        with self._lock, self._db:
            self._db.execute("DELETE FROM session WHERE expires < ?", (now,))
            self._db.execute("INSERT INTO account VALUES (?, ?, ?) ON CONFLICT (id) DO UPDATE SET login = excluded.login",
                             (int(user["id"]), str(user["login"]), now))
            self._db.execute("INSERT INTO session VALUES (?, ?, ?)",
                             (self._hash(token), int(user["id"]), now + SESSION_DAYS * 86400))
        return token

    @staticmethod
    def _hash(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def account(self, token: str | None) -> Account | None:
        if not token:
            return None
        with self._lock:
            row = self._db.execute("SELECT a.id, a.login FROM session s JOIN account a ON a.id = s.account "
                                   "WHERE s.token = ? AND s.expires > ?", (self._hash(token), time.time())).fetchone()
        return Account(row["id"], row["login"]) if row else None

    def forget(self, account: Account) -> None:
        """Delete the account and its builds. What stays is a code that only
        says a grant was used, without the name."""
        with self._lock, self._db:
            self._db.execute("DELETE FROM trace WHERE build IN (SELECT id FROM build WHERE account = ?)", (account.id,))
            for table, column in (("session", "account"), ("build", "account"), ("account", "id")):
                self._db.execute(f"DELETE FROM {table} WHERE {column} = ?", (account.id,))

    def _who(self, account: Account) -> str:
        return hashlib.blake2b(str(account.id).encode(), key=self._salt, digest_size=16).hexdigest()

    # --- the build -------------------------------------------------------

    def may_start(self, account: Account) -> str:
        """Why this account cannot start now, or nothing."""
        now, who = time.time(), self._who(account)
        with self._lock:
            granted = self._db.execute("SELECT COUNT(*) FROM used WHERE who = ? AND granted = 1 AND at > ?",
                                       (who, now - GRANT_DAYS * 86400)).fetchone()[0]
            attempts = self._db.execute("SELECT COUNT(*) FROM used WHERE who = ? AND at > ?", (who, now - 86400)).fetchone()[0]
            working = self._db.execute("SELECT COUNT(*) FROM build WHERE status = 'working'").fetchone()[0]
            row = self._db.execute("SELECT usd FROM spend WHERE day = ?", (today(),)).fetchone()
        if granted:
            return "used"
        if attempts >= ATTEMPTS_PER_DAY:
            return "attempts"
        if (row["usd"] if row else 0) + (working + 1) * BUILD_CEILING_USD > self.daily_usd:
            return "budget"
        return "busy" if working >= MAX_PARALLEL else ""

    def start(self, account: Account, query: str, details: str, pieces: Sequence[str], language: str) -> str:
        """Begin one first version, and return its id at once."""
        with self._lock, self._db:
            reason = self.may_start(account)
            if not reason:
                build = secrets.token_urlsafe(16)
                self._db.execute("INSERT INTO used VALUES (?, ?, ?, 1)", (self._who(account), time.time(), build))
                self._db.execute("INSERT INTO build (id, account, query, language, status, stage, created) "
                                 "VALUES (?, ?, ?, ?, 'working', 'plan', ?)", (build, account.id, query, language, time.time()))
        if reason:
            self._count(blocked=1)
            raise Denied(reason)
        self._count(started=1)
        order = "\n".join([
            f"LANGUAGE: {'English' if language == 'en' else 'Brazilian Portuguese'}", f"REQUEST: {query}",
            f"DETAILS: {' '.join(details.split())[:MAX_DETAILS] or '-'}", "PIECES:", *(pieces or ["- none"])])
        threading.Thread(target=self._run, args=(build, account, order, language), daemon=True).start()
        return build

    def _run(self, build: str, account: Account, order: str, language: str) -> None:
        trace: dict[str, Any] = {"plan": {}, "found": [], "changed": [], "steps": []}
        try:
            name, summary, files = self._write(build, order, trace)
        except Refused as exc:
            # What the factory refuses is nobody's lesson.
            self._end(build, "refused", str(exc))
        except Exception as exc:  # A thread has nobody above it to tell.
            log.warning("sponsor: a build failed: %s: %s", type(exc).__name__, str(exc)[:200])
            self._keep(build, "failed", trace | {"found": [*trace["found"], f"{type(exc).__name__}: {str(exc)[:200]}"]})
            self._end(build, "failed", "model")
        else:
            files["README.md"] = files["README.md"].rstrip() + credit(account.login, language)
            files["LICENSE"] = mit(account.login)
            self._keep(build, "done", trace)
            with self._lock, self._db:
                self._db.execute("UPDATE build SET status = 'done', name = ?, summary = ?, files = ? WHERE id = ?",
                                 (name, summary, json.dumps(files), build))
            self._count(done=1)

    def _keep(self, build: str, outcome: str, trace: dict[str, Any]) -> None:
        """The trace for the library. Nothing is kept if the person already
        deleted the build, and the optional details are never kept."""
        with self._lock, self._db:
            self._db.execute(
                "INSERT OR REPLACE INTO trace SELECT id, created, ?, query, ?, ?, ?, ? FROM build WHERE id = ?",
                (outcome, *(json.dumps(trace[part], ensure_ascii=False) for part in ("plan", "found", "changed", "steps")), build))

    def _end(self, build: str, status: str, reason: str) -> None:
        with self._lock, self._db:
            self._db.execute("UPDATE build SET status = ?, reason = ? WHERE id = ?", (status, reason, build))
            self._db.execute("UPDATE used SET granted = 0 WHERE build = ?", (build,))
        self._count(**{status: 1})

    def _write(self, build: str, order: str, trace: dict[str, Any]) -> tuple[str, str, dict[str, str]]:
        """Plan, write and review, in one talk that only grows.

        The provider saves the prefix at the end of each request and of each
        answer. So the next step starts with the previous one, unchanged, and
        the new instruction is always the last message.
        """
        talk = [{"role": "system", "content": stack()}, {"role": "user", "content": f"{order}\n\n{PLAN}"}]
        plan = self._ask(build, talk, trace)
        if plan.get("refuse"):
            raise Refused(" ".join(str(plan["refuse"]).split())[:240])
        trace["plan"] = plan
        name = clean_name(plan.get("name"), "first-version")
        summary = " ".join(str(plan.get("summary") or "").split())[:300]
        talk.append({"role": "user", "content": WRITE})
        self._stage(build, "write")
        files = check_files(self._ask(build, talk, trace).get("files"))
        trace["found"] = problems(files)
        note = "\nA checker already found: " + "; ".join(trace["found"]) if trace["found"] else ""
        talk.append({"role": "user", "content": REVIEW + note})
        self._stage(build, "review")
        try:
            fixes = check_files(self._ask(build, talk, trace).get("files"))
        except (BadBuild, httpx.HTTPError):
            fixes = {}
        reviewed = files | fixes
        if problems(reviewed):
            # A review that breaks what worked is thrown away.
            reviewed, fixes = files, {}
        if problems(reviewed):
            raise BadBuild("; ".join(problems(reviewed)))
        trace["changed"] = sorted(fixes)
        return name, summary, reviewed

    def _ask(self, build: str, talk: list[dict], trace: dict[str, Any]) -> dict[str, Any]:
        """One step. The answer joins the talk exactly as it came: written
        again, with one other space, it would not be the prefix that is saved."""
        reply = self._send({"model": MODEL, "thinking": {"type": "disabled"}, "response_format": {"type": "json_object"},
                            "max_tokens": MAX_OUTPUT_TOKENS, "messages": list(talk)})
        hit, miss, out, usd = price(reply.get("usage") or {}, datetime.now(timezone.utc))
        trace["steps"].append({"hit": hit, "miss": miss, "out": out, "usd": usd})
        with self._lock, self._db:
            self._db.execute("UPDATE build SET usd = usd + ? WHERE id = ?", (usd, build))
        self._count(usd=usd, hit=hit, miss=miss)
        try:
            text = reply["choices"][0]["message"]["content"]
            payload = json.loads(text)
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise BadBuild("the answer is not json") from exc
        if not isinstance(payload, dict):
            raise BadBuild("the answer is not an object")
        talk.append({"role": "assistant", "content": text})
        return payload

    def _post(self, body: dict) -> dict:
        response = httpx.post(URL, json=body, timeout=TIMEOUT_SECONDS, headers={"Authorization": f"Bearer {self._key}"})
        response.raise_for_status()
        return response.json()

    def _stage(self, build: str, stage: str) -> None:
        with self._lock, self._db:
            self._db.execute("UPDATE build SET stage = ? WHERE id = ?", (stage, build))

    def _count(self, **amounts: float) -> None:
        with self._lock, self._db:
            self._db.execute("INSERT OR IGNORE INTO spend (day) VALUES (?)", (today(),))
            sets = ", ".join(f"{name} = {name} + ?" for name in amounts)
            self._db.execute(f"UPDATE spend SET {sets} WHERE day = ?", (*amounts.values(), today()))

    def build(self, build: str, account: Account | None) -> Build | None:
        """One build, only for its owner."""
        if account is None:
            return None
        with self._lock:
            row = self._db.execute("SELECT * FROM build WHERE id = ? AND account = ?", (build, account.id)).fetchone()
        if row is None:
            return None
        return Build(row["id"], row["account"], row["query"], row["status"], row["stage"], row["name"], row["summary"],
                     json.loads(row["files"]), row["reason"], row["repo"])

    def builds(self, account: Account) -> list[Build]:
        with self._lock:
            ids = [row[0] for row in self._db.execute(
                "SELECT id FROM build WHERE account = ? ORDER BY created DESC LIMIT 10", (account.id,))]
        return [found for found in (self.build(item, account) for item in ids) if found]

    def _publish(self, token: str, account: Account, build_id: str) -> None:
        build = self.build(build_id, account)
        if build is None or build.status != "done":
            raise Denied("login")
        with self._lock, self._db:
            # Two tabs, one repository.
            mine = self._db.execute("UPDATE build SET repo = '...' WHERE id = ? AND repo = ''", (build_id,)).rowcount
        if not mine:
            return
        try:
            repo = self.github.create(token, build)
        except Exception as exc:
            with self._lock, self._db:
                self._db.execute("UPDATE build SET repo = '' WHERE id = ?", (build_id,))
            log.warning("sponsor: a repository was not created: %s", type(exc).__name__)
            raise Denied("github") from exc
        with self._lock, self._db:
            self._db.execute("UPDATE build SET repo = ? WHERE id = ?", (repo, build_id))
        self._count(published=1)

    def close(self) -> None:
        with self._lock:
            self._db.close()


def default_db_path() -> Path:
    override = os.environ.get("RB_SPONSOR_DB_PATH")
    return Path(override) if override else Path(__file__).resolve().parents[2] / "data" / "sponsor.sqlite3"


def public_url() -> str:
    return (os.environ.get("RB_PUBLIC_URL") or "https://dev.repository.best").rstrip("/")


def from_environment() -> Sponsor | None:
    """The sponsor, or None until the owner sets the keys."""
    key, client, secret = (os.environ.get(name, "").strip()
                           for name in ("DEEPSEEK_API_KEY", "RB_GITHUB_CLIENT_ID", "RB_GITHUB_CLIENT_SECRET"))
    if not (key and client and secret):
        return None
    return Sponsor(key, GitHub(client, secret, public_url() + "/sponsor/callback"), default_db_path(),
                   float(os.environ.get("RB_BUILD_DAILY_USD") or DAILY_USD), salt=secret)


def draft(query: str, plan: dict[str, Any], found: list[str], changed: list[str]) -> dict[str, Any]:
    """One spec of the llms.surf library, from one good build. It is a draft:
    the review gate of the library decides if it enters."""
    name = clean_name(plan.get("name"), "first-version")
    files = [str(item.get("path")) for item in plan.get("files") or [] if isinstance(item, dict)]
    steps = [" ".join(str(step).split())[:240] for step in plan.get("flow") or []] if isinstance(plan.get("flow"), list) else []
    return {
        "id": f'{clean_name(plan.get("domain"), "general")[:40]}.{name}', "task_class": "SCAFFOLD", "library_source": "local",
        "backend_contract": {"interface": f'{query} -> {" ".join(str(plan.get("summary") or "").split())[:300]}', "files": files},
        "constraints": ["one path that works from start to end", *(f"step: {step}" for step in steps[:8]),
                        *(f"known mistake: {problem}" for problem in found[:5]),
                        *(f"the review had to correct {path}" for path in changed[:5])],
        "oracle": {"kind": "shell", "command": "python3 -m pytest -q"},
    }


def export(path: Path, folder: Path) -> list[Path]:
    """Write the drafts of every good build that is not there yet. JSON is
    YAML too, so the library reads them as they are."""
    if not path.is_file():
        return []
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
        rows = db.execute("SELECT query, plan, found, changed FROM trace WHERE outcome = 'done' ORDER BY at").fetchall()
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for query, *parts in rows:
        spec = draft(query, *map(json.loads, parts))
        target = folder / f'{spec["id"]}.yaml'
        if not target.exists():
            target.write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            written.append(target)
    return written


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 3 or sys.argv[1] != "specs":
        raise SystemExit("usage: python -m rb.sponsor specs DIR")
    for file in export(default_db_path(), Path(sys.argv[2])):
        print(file)
