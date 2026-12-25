#!/usr/bin/env python3
"""Fetch real GitHub metadata for the seed list.

Every field written here comes from the GitHub API response — nothing is
typed by hand. Projects are asked in groups, by the search, because one request for
each does not fit in the 5,000 an hour GitHub gives. The fetch records the moment it ran so a later reader can tell
how old a number is.

Usage:
    GITHUB_TOKEN=... python3 bin/fetch-seed-metadata.py

Exit: 0 = every seed repo resolved, 1 = at least one failed (the partial file
is still written, so the failure is visible instead of silently shrinking the
catalog), 2 = GitHub refused for its limit of requests (nothing is written).
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEED = ROOT / "data" / "seed" / "repos.tsv"
CONTRIB = ROOT / "data" / "contrib" / "repos"
OUT = ROOT / "data" / "seed" / "repos.json"
EXTRAS = ROOT / "data" / "seed" / "repos-extras.json"

# Curated fields that do not come from the GitHub payload. A later fetch
# writes them back from repos-extras.json, and also keeps any other key the
# catalog already stored for that repository.
CURATED_FIELDS = (
    "origem",
    "data_catalogacao",
    "status_ativo",
    "descricao_curta",
    "post_url",
)
STATUSES = {"ativo", "arquivado", "inativo"}



GROUP = 100


def ask(url: str, token: str) -> tuple[dict, str]:
    """(answer, error) of one request; the limits of a minute are waited for."""
    request = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": "repository-best-seed"})
    problem = ""
    for turn in range(4):
        try:
            with urllib.request.urlopen(request, timeout=60) as reply:
                return json.loads(reply.read()), ""
        except urllib.error.HTTPError as error:
            problem = f"HTTP {error.code}: {error.read().decode('utf-8', 'replace')[:200]}"
            if error.code not in (403, 429, 500, 502, 503):
                break
            wait = float(error.headers.get("x-ratelimit-reset") or 0) - time.time()
            if wait > 70:  # the limit of the hour: do not wait for it here
                break
            time.sleep(max(wait, 2 ** turn))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
            problem = f"network: {error}"
            time.sleep(2 ** turn)
    return {}, problem


def fetch_group(repos: list[str], token: str) -> dict[str, tuple[dict | None, str]]:
    """(payload, error) for each project of the group; exactly one of the two."""
    query = urllib.parse.quote(" ".join(f"repo:{repo}" for repo in repos) + " fork:true")
    body, _ = ask(f"https://api.github.com/search/repositories?per_page=100&q={query}", token)
    found = {str(item["full_name"]).lower(): item for item in body.get("items") or []}
    answers: dict[str, tuple[dict | None, str]] = {}
    for repo in repos:
        if repo.lower() in found:
            answers[repo] = (found[repo.lower()], "")
            continue
        # The search does not follow a project that changed its name.
        payload, error = ask(f"https://api.github.com/repos/{repo}", token)
        answers[repo] = (payload, "") if "full_name" in payload else (None, error or "unexpected answer")
    return answers


def wanted(seed: Path, contrib: Path | None) -> tuple[list[tuple[str, str, str]], list[tuple[str, str]]]:
    """The (category, repo, saas) rows and the lines that could not be read.

    The seed list comes first, then the proposals of the community.
    """
    rows: list[tuple[str, str, str]] = []
    failures: list[tuple[str, str]] = []
    for line in seed.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 3:
            failures.append((line, "expected category, owner/name and saas"))
            print(f"FAIL {line}: expected three columns", file=sys.stderr)
            continue
        rows.append((parts[0], parts[1], parts[2]))
    for path in sorted(contrib.glob("*.json")) if contrib else ():
        data = json.loads(path.read_text(encoding="utf-8"))
        rows.append((data["category"], data["repo"], data.get("replaces", "")))
    return rows, failures


def _load_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def extras_by_name(path: Path) -> dict[str, dict]:
    """Curated fields keyed by full name.

    The file is either `{"repos": {name: fields}}` or a flat object of
    names. A catalog document (it has "fetched_at") is not a field map.
    """
    raw = _load_json(path)
    if not isinstance(raw, dict):
        return {}
    repos = raw.get("repos") if "fetched_at" not in raw else None
    source = repos if isinstance(repos, dict) else raw if "fetched_at" not in raw else {}
    return {
        str(name): dict(fields)
        for name, fields in source.items()
        if isinstance(fields, dict)
    }


def previous_by_name(path: Path) -> dict[str, dict]:
    """The catalog already on disk, keyed by full name."""
    raw = _load_json(path)
    found: dict[str, dict] = {}
    for repo in raw.get("repos") or []:
        if isinstance(repo, dict) and repo.get("full_name"):
            found[str(repo["full_name"])] = repo
    return found


def github_row(category: str, saas: str, payload: dict) -> dict:
    """The fields that come from the GitHub API, and nothing else."""
    license_spdx = (payload.get("license") or {}).get("spdx_id")
    return {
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
        "archived": bool(payload.get("archived", False)),
        "topics": payload.get("topics") or [],
        "default_branch": payload.get("default_branch") or "main",
        "language": payload.get("language") or "",
    }


def apply_curated(row: dict, previous: dict | None, extras: dict | None) -> dict:
    """Keep curated fields across a fetch.

    GitHub numbers replace the previous ones. Keys the API does not know
    (origem, the short description, and anything else already stored) are
    copied back. `repos-extras.json` is the source of the curated fields,
    so a fetch from an empty catalog still restores them. An archived
    repository is `arquivado` even when the extras still say `ativo`.
    """
    merged = dict(row)
    if previous:
        for key, value in previous.items():
            if key not in merged:
                merged[key] = value
    if extras:
        for key in CURATED_FIELDS:
            value = extras.get(key)
            if value not in (None, ""):
                merged[key] = value
    # A repository can be catalogued before GitHub has topics. The curated
    # list fills that gap and is not used once the API publishes its own.
    if not merged.get("topics"):
        curated_topics = (extras or {}).get("topics") or (previous or {}).get("topics") or []
        if curated_topics:
            merged["topics"] = list(curated_topics)
    if merged.get("archived"):
        if merged.get("status_ativo"):
            merged["status_ativo"] = "arquivado"
    elif merged.get("status_ativo") not in (None, "") and merged.get("status_ativo") not in STATUSES:
        merged.pop("status_ativo", None)
    return merged


def main(seed: Path | None = None, out: Path | None = None, extras: Path | None = None) -> int:
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        print("GITHUB_TOKEN is required (env var name only, never the value in a file)")
        return 3

    seed_path = seed or SEED
    out_path = out or OUT
    extras_path = extras or EXTRAS
    curated = extras_by_name(extras_path)
    previous = previous_by_name(out_path)

    rows: list[dict] = []
    # A seed given by the caller is the whole request: the proposals of the
    # community belong to the seed of the directory.
    requested, failures = wanted(seed_path, None if seed else CONTRIB)

    # Few at a time: GitHub refuses a crowd. The order of the list stays.
    names = [repo for _, repo, _ in requested]
    with ThreadPoolExecutor(3) as pool:
        groups = pool.map(lambda at: fetch_group(names[at:at + GROUP], token), range(0, len(names), GROUP))
        known = {repo: answer for group in groups for repo, answer in group.items()}
    answers = [known[repo] for repo in names]
    if any("rate limit" in error.lower() for _, error in answers):
        print("GitHub refused for its limit of requests: the catalog was left as it was", file=sys.stderr)
        return 2
    for (category, repo, saas), (payload, error) in zip(requested, answers):
        if payload is None:
            failures.append((repo, error))
            print(f"FAIL {repo}: {error}", file=sys.stderr)
            continue
        row = github_row(category, saas, payload)
        full_name = str(row["full_name"])
        row = apply_curated(
            row,
            previous.get(full_name) or previous.get(repo),
            curated.get(full_name) or curated.get(repo),
        )
        rows.append(row)

    document = {
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "https://api.github.com/repos/{owner}/{repo}",
        "count": len(rows),
        "repos": rows,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {out_path} with {len(rows)} repos")

    if failures:
        print(f"{len(failures)} seed repos failed to resolve:", file=sys.stderr)
        for repo, error in failures:
            print(f"  {repo}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
