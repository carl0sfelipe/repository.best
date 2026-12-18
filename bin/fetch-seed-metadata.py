#!/usr/bin/env python3
"""Fetch real GitHub metadata for the seed list.

Every field written here comes from the GitHub REST API response — nothing is
typed by hand. The fetch records the moment it ran so a later reader can tell
how old a number is.

Usage:
    GITHUB_TOKEN=... python3 bin/fetch-seed-metadata.py

Exit: 0 = every seed repo resolved, 1 = at least one failed (the partial file
is still written, so the failure is visible instead of silently shrinking the
catalog).
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEED = ROOT / "data" / "seed" / "repos.tsv"
CONTRIB = ROOT / "data" / "contrib" / "repos"
OUT = ROOT / "data" / "seed" / "repos.json"

API = "https://api.github.com/repos/{repo}"
FIELDS = (
    "full_name",
    "stargazers_count",
    "forks_count",
    "open_issues_count",
    "license",
    "pushed_at",
    "created_at",
    "description",
    "html_url",
    "archived",
    "topics",
    "default_branch",
)


def fetch(repo: str, token: str) -> tuple[dict | None, str]:
    """Return (payload, error). Exactly one of the two is meaningful."""
    req = urllib.request.Request(
        API.format(repo=repo),
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "repository-best-seed",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        try:
            msg = json.loads(body).get("message", body)
        except json.JSONDecodeError:
            msg = body[:200]
        return None, f"HTTP {exc.code}: {msg}"
    except urllib.error.URLError as exc:
        return None, f"network: {exc.reason}"

    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        return None, f"invalid JSON: {exc}"

    # A redirect or an error body can still decode as JSON. Treat anything
    # without a full_name as a failure — that is the exact shape that made a
    # 404 look like a row of data.
    if "full_name" not in payload:
        return None, f"unexpected payload: {payload.get('message', raw[:120])}"
    return payload, ""


def wanted() -> list[tuple[str, str, str]]:
    """The (category, repo, saas) rows: the seed list, then the proposals."""
    rows = []
    for line in SEED.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            category, repo, saas = line.split("\t")
            rows.append((category, repo, saas))
    for path in sorted(CONTRIB.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        rows.append((data["category"], data["repo"], data["replaces"]))
    return rows


def main() -> int:
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        print("GITHUB_TOKEN is required (env var name only, never the value in a file)")
        return 3

    rows: list[dict] = []
    failures: list[tuple[str, str]] = []

    for category, repo, saas in wanted():
        payload, error = fetch(repo, token)
        if payload is None:
            failures.append((repo, error))
            print(f"FAIL {repo}: {error}", file=sys.stderr)
            continue
        license_spdx = (payload.get("license") or {}).get("spdx_id")
        rows.append(
            {
                "category": category,
                "saas_replaced": saas,
                "full_name": payload["full_name"],
                "stars": payload["stargazers_count"],
                "forks": payload["forks_count"],
                "open_issues": payload["open_issues_count"],
                "license_spdx": license_spdx,
                "pushed_at": payload["pushed_at"],
                "created_at": payload["created_at"],
                "description": payload.get("description") or "",
                "html_url": payload["html_url"],
                "archived": payload.get("archived", False),
                "topics": payload.get("topics") or [],
                "default_branch": payload.get("default_branch", "main"),
            }
        )

    document = {
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "https://api.github.com/repos/{owner}/{repo}",
        "count": len(rows),
        "repos": rows,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT} with {len(rows)} repos")

    if failures:
        print(f"{len(failures)} seed repos failed to resolve:", file=sys.stderr)
        for repo, error in failures:
            print(f"  {repo}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
