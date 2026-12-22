#!/usr/bin/env python3
"""suggestion-worker.py — turn suggestions into projects of the catalog.

It does three things, one repository at a time:
  1. reads each new suggestion: GitHub first, which costs nothing, then a model;
  2. collects the numbers of what the owner approved, and puts it live;
  3. with --refresh-days, collects again the project whose numbers are oldest.

Usage:
    python bin/suggestion-worker.py                     # runs until it is stopped
    python bin/suggestion-worker.py --once              # empties the queue and exits
    python bin/suggestion-worker.py --refresh-days 7    # also keeps the charts fresh

The GitHub token is the one saved on the admin page, or GITHUB_TOKEN.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from rb import maturity as maturity_module, suggestions as queue, triage, vault  # noqa: E402
from rb.catalog import Catalog  # noqa: E402
from rb.github import GitHub  # noqa: E402
from rb.governance import Governance  # noqa: E402

_spec = importlib.util.spec_from_file_location("seed_metadata", ROOT / "bin" / "fetch-seed-metadata.py")
seed_metadata = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(seed_metadata)

API = "https://api.github.com"
IDLE_SECONDS = 10


def say(text: str) -> None:
    print(f"{queue.now()} {text}", flush=True)


def token() -> str:
    """The token of the admin page; the environment is the way without it."""
    return vault.read("github") or os.environ.get("GITHUB_TOKEN", "").strip()


class Worker:
    def __init__(self, store: queue.Suggestions, maturity_db: Path, key: str, client: httpx.Client | None = None) -> None:
        self.store, self.maturity_db = store, maturity_db
        self.http = client or httpx.Client(timeout=30, follow_redirects=True, headers={
            "User-Agent": "repository-best", "X-GitHub-Api-Version": "2022-11-28"})
        self.use(key)

    def use(self, key: str) -> None:
        """Work with this GitHub token from now on."""
        self.key = key
        self.http.headers["Authorization"] = f"Bearer {key}"

    def catalog(self) -> list[dict[str, Any]]:
        seed = Catalog.load(ROOT / "data" / "seed" / "repos.json").repos
        return [*seed, *self.store.live_rows()]

    def facts(self, repo: str) -> tuple[dict[str, Any] | None, str]:
        """What GitHub says, or why the repository cannot be in the catalog."""
        answer = self.http.get(f"{API}/repos/{repo}")
        if answer.status_code in (404, 451):
            return None, "não existe no GitHub, ou é privado"
        answer.raise_for_status()
        payload = answer.json()
        if payload.get("private"):
            return None, "é privado"
        if payload.get("archived"):
            return None, "está arquivado: ninguém cuida mais dele"
        if not payload.get("license"):
            return None, "não tem licença, então não é open source"
        return seed_metadata.github_row("", "", payload), ""

    def read(self, row: dict[str, Any]) -> bool:
        """Sort one new suggestion. False when the tokens of the day are over."""
        repo = row["repo"]
        facts, problem = self.facts(repo)
        known = self.catalog()
        if facts and facts["full_name"].lower() in {str(one["full_name"]).lower() for one in known}:
            problem = "já está no catálogo"
        if facts and not problem and facts["full_name"].lower() != repo.lower():
            other = self.store.get(facts["full_name"])
            if other:
                problem = f"é o mesmo que {other['repo']}, que já está na fila"
        if problem or facts is None:
            self.store.move(repo, queue.NEW, queue.CLOSED, reason=problem)
            say(f"closed {repo}")
            return True
        page = self.http.get(f"{API}/repos/{facts['full_name']}/readme", headers={"Accept": "application/vnd.github.raw+json"})
        readme = page.text if page.status_code == 200 else "(no README)"
        advice = triage.triage(
            self.store, facts, readme, sorted({str(one.get("category")) for one in known}),
            sorted({str(one.get("saas_replaced")) for one in known if one.get("saas_replaced")}))
        if advice is None:
            return False
        self.store.move(repo, queue.NEW, queue.SORTED, facts=facts, advice=advice,
                        category=advice["category"], replaces=advice["replaces"])
        say(f"sorted {repo}: {advice['verdict']}")
        return True

    def collect(self, full_name: str) -> None:
        """The numbers of the charts, and the security data."""
        cache = maturity_module.MaturityStore(self.maturity_db)
        try:
            with GitHub(self.key) as github:
                record = maturity_module.build(github, full_name, cache)
            # The API answers with nothing when it refuses: that is not a zero.
            if not record.created_at or not record.commits_total:
                raise RuntimeError("GitHub did not give the numbers")
            cache.save(record)
            with Governance(self.key) as governance:
                scorecard, community = governance.scorecard(full_name), governance.community(full_name)
            if scorecard is not None:
                cache.save_scorecard(scorecard)
            if community is not None:
                cache.save_community(community)
        finally:
            cache.close()

    def publish(self, row: dict[str, Any]) -> None:
        """Collect one approved project and put it in the catalog."""
        facts, problem = self.facts(row["facts"]["full_name"])
        if facts is None:
            self.store.move(row["repo"], queue.APPROVED, queue.CLOSED, reason=problem)
            return
        say(f"collecting {facts['full_name']}")
        self.collect(facts["full_name"])
        self.store.move(row["repo"], queue.APPROVED, queue.LIVE, facts=facts)
        say(f"live {facts['full_name']}")

    def oldest(self, days: int) -> str | None:
        """The project whose numbers are the oldest, when they are too old."""
        cache = maturity_module.MaturityStore(self.maturity_db)
        try:
            dates = {str(one["full_name"]): "" for one in self.catalog()}
            for name in dates:
                record = cache.load(name)
                dates[name] = record.collected_at if record else ""
        finally:
            cache.close()
        limit = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        name = min(dates, key=lambda one: dates[one], default=None)
        return name if name and dates[name] < limit else None

    def turn(self, may_sort: bool = True) -> tuple[bool, bool]:
        """One piece of work. Returns (something was done, tokens are left).
        What the owner approved goes first: somebody is waiting for it."""
        for status, work in ((queue.APPROVED, self.publish), (queue.NEW, self.read)):
            if status == queue.NEW and not may_sort:
                continue
            for row in self.store.waiting(status)[:1]:
                try:
                    if work(row) is False:
                        say("the tokens of the day are over: sorting goes on tomorrow")
                        return False, False
                except Exception as error:  # noqa: BLE001 - one project must not stop the queue
                    self.store.failed(row["repo"], f"{type(error).__name__}: {error}")
                    say(f"failed {row['repo']}: {type(error).__name__}: {error}")
                return True, True
        return False, may_sort


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--once", action="store_true", help="empty the queue and exit")
    parser.add_argument("--refresh-days", type=int, default=0, help="collect again what is older than this; 0 is never")
    args = parser.parse_args()
    key = token()
    if not key and args.once:
        print("no GitHub token: save it on the admin page or set GITHUB_TOKEN", file=sys.stderr)
        return 1
    worker = Worker(queue.Suggestions(), Path(os.environ.get("RB_MATURITY_DB_PATH") or maturity_module.DEFAULT_DB), key)
    say("ready")
    stopped_on, tried = "", {}
    while True:
        key = token()
        if not key:
            time.sleep(IDLE_SECONDS)
            continue
        if key != worker.key:
            worker.use(key)
        done, left = worker.turn(stopped_on != queue.today())
        if not left and stopped_on != queue.today():
            stopped_on = queue.today()
        if done:
            continue
        if args.once:
            return 0
        if args.refresh_days:
            name = worker.oldest(args.refresh_days)
            # A project GitHub does not answer for is tried once a day.
            if name and tried.get(name) != queue.today():
                tried[name] = queue.today()
                try:
                    worker.collect(name)
                    say(f"refreshed {name}")
                except Exception as error:  # noqa: BLE001
                    say(f"failed {name}: {type(error).__name__}: {error}")
        time.sleep(IDLE_SECONDS)


if __name__ == "__main__":
    raise SystemExit(main())
