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
    with ThreadPoolExecutor(6) as pool:
        answers = list(pool.map(lambda row: fetch(row[1], token), requested))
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
