#!/usr/bin/env python3
"""Collect the maturity of the catalog from the GitHub API.

Every number written here comes from the API response — nothing is typed
by hand and nothing is estimated. The record is cached in SQLite, and the
site reads the cache; it never calls the API while answering a page.

The star count is recorded on every collection. The GitHub API does not
expose when each star was given, so the curve of stars is the one the
directory measures itself, starting from the collection of the seed.

Usage:
    GITHUB_TOKEN=... python3 bin/fetch-maturity.py                # the catalog
    GITHUB_TOKEN=... python3 bin/fetch-maturity.py --repo grafana/grafana
    python3 bin/fetch-maturity.py --out /tmp/maturity.sqlite3 --months 6

Without a token the script still works, but the rate limit of 60
requests per hour does not fit a catalog of 51 repositories.

Exit: 0 = every repository was collected, 1 = at least one failed (the
failures are listed at the end, so they are visible).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from rb import maturity as maturity_module  # noqa: E402
from rb.github import GitHub  # noqa: E402

CATALOG = ROOT / "data" / "seed" / "repos.json"

# The search API allows 30 requests per minute. The collector pauses
# between them, so the collection takes its time instead of failing.
SEARCH_PAUSE = 2.2


def token_from_environment() -> str | None:
    """The token of the collector: the environment first, then the CLI."""
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        return token.strip()
    try:
        found = subprocess.run(
            ["gh", "auth", "token"], capture_output=True, text=True, timeout=20
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if found.returncode != 0:
        return None
    return found.stdout.strip() or None


def catalog_repositories() -> list[tuple[str, tuple[str, int] | None]]:
    """The repositories of the catalog, with the star count of the seed.

    The seed point is the first observation of the star curve: it is a
    real count, taken at a real instant.
    """
    if not CATALOG.is_file():
        return []
    payload = json.loads(CATALOG.read_text(encoding="utf-8"))
    fetched_at = str(payload.get("fetched_at") or "")
    repositories = []
    for repo in payload.get("repos") or []:
        if not isinstance(repo, dict):
            continue
        full_name = str(repo.get("full_name") or "")
        if not full_name:
            continue
        seed: tuple[str, int] | None = None
        if fetched_at:
            seed = (fetched_at, int(repo.get("stars") or 0))
        repositories.append((full_name, seed))
    return repositories


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", action="append", default=[], help="collect only this repository")
    parser.add_argument("--months", type=int, default=12, help="months of merged pull requests")
    parser.add_argument("--out", default=str(maturity_module.DEFAULT_DB), help="the cache file")
    parser.add_argument("--pause", type=float, default=SEARCH_PAUSE, help="seconds between search calls")
    parser.add_argument(
        "--stars-only",
        action="store_true",
        help="read only the star history of each repository",
    )
    parser.add_argument(
        "--governance",
        action="store_true",
        help="read only the governance of each repository (OpenSSF, community, rulesets)",
    )
    args = parser.parse_args()

    token = token_from_environment()
    if not token:
        print("no token: set GITHUB_TOKEN or run `gh auth login`", file=sys.stderr)
        return 1

    repositories = catalog_repositories()
    if args.repo:
        wanted = set(args.repo)
        repositories = [item for item in repositories if item[0] in wanted]
    if not repositories:
        print("the catalog is empty", file=sys.stderr)
        return 1

    store = maturity_module.MaturityStore(Path(args.out))
    failures: list[str] = []

    if args.governance:
        # The governance: how the project is run, not how fast it moves.
        from rb.governance import Governance

        with Governance(token) as governance:
            for index, (full_name, _seed) in enumerate(repositories, start=1):
                print(f"[{index}/{len(repositories)}] {full_name}", flush=True)
                try:
                    scorecard = governance.scorecard(full_name)
                    if scorecard is not None:
                        store.save_scorecard(scorecard)
                    community = governance.community(full_name)
                    if community is not None:
                        store.save_community(community)
                except Exception as error:  # noqa: BLE001 - one failure must not stop the collection
                    failures.append(f"{full_name}: {error}")
                    print(f"    failed: {error}", flush=True)
                    continue
                said = (
                    f"scorecard {scorecard.score} de 10"
                    if scorecard is not None and scorecard.score is not None
                    else (scorecard.missing if scorecard is not None else "sem scorecard")
                )
                print(f"    {said}", flush=True)
        store.close()
        if failures:
            print("\nfailures:", file=sys.stderr)
            for failure in failures:
                print(f"  {failure}", file=sys.stderr)
            return 1
        print(f"\ncollected the governance of {len(repositories)} repositories into {args.out}")
        return 0

    with GitHub(token, pause=args.pause) as github:
        for index, (full_name, seed) in enumerate(repositories, start=1):
            print(f"[{index}/{len(repositories)}] {full_name}", flush=True)
            if args.stars_only:
                # Only the history of the stars: the source that the
                # curve of stars comes from now.
                try:
                    weeks = github.star_history(full_name)
                except Exception as error:  # noqa: BLE001 - one failure must not stop the collection
                    failures.append(f"{full_name}: {error}")
                    print(f"    failed: {error}", flush=True)
                    continue
                if not weeks:
                    failures.append(f"{full_name}: the API did not answer the history")
                    print("    failed: no history", flush=True)
                    continue
                store.save_star_weeks(full_name, weeks)
                print(f"    {len(weeks)} semanas · {sum(stars for _, stars in weeks)} estrelas", flush=True)
                continue
            try:
                record = maturity_module.build(
                    github, full_name, store, months=args.months, seed_point=seed
                )
            except Exception as error:  # noqa: BLE001 - one failure must not stop the collection
                failures.append(f"{full_name}: {error}")
                print(f"    failed: {error}", flush=True)
                continue
            store.save(record)
            print(
                f"    {record.commits_total} commits · {record.contributors_total} "
                f"contribuidores · {record.stars} estrelas",
                flush=True,
            )

    store.close()
    if failures:
        print("\nfailures:", file=sys.stderr)
        for failure in failures:
            print(f"  {failure}", file=sys.stderr)
        return 1
    print(f"\ncollected {len(repositories)} repositories into {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
