"""The engineering x-ray of a project, as plain numbers for a coding agent.

The pages draw these numbers; the MCP tools send them. What was not measured is
`None`, never zero, and every x-ray says the day it was measured.
"""

from __future__ import annotations

import dataclasses
import difflib
from typing import Any, Iterable, Mapping, Sequence
from urllib.parse import quote

from . import hardware, maturity
from .catalog import Catalog
from .search import tokenize
from .templates import plain_text

SITE = "https://repository.best"

# The states of the panel, in the words of the API.
STATUS = {
    "com atividade": "active", "sem release recente": "active_without_recent_release",
    "movimento baixo": "low_activity", "abandonado": "abandoned", "inativo": "inactive",
}

# What leads a comparison, and in which direction.
HIGHER = ("stars", "stars_last_4_weeks", "stars_per_month", "commits_last_4_weeks", "commits_per_year",
          "contributors", "releases_12m")
LOWER = ("pr_backlog_days", "pr_merge_median_hours", "top_contributor_share_pct")

# What a list of candidates says about each one.
SHORT = ("stars", "stars_last_4_weeks", "commits_per_year", "contributors", "pr_backlog_days",
         "pr_merge_median_hours", "top_contributor_share_pct", "measured_at")


def record_of(store: maturity.MaturityStore, repo: Mapping[str, Any]) -> maturity.Maturity | None:
    """What was measured of a project, with the stars every page shows."""
    record = store.get(str(repo["full_name"]))
    return record and dataclasses.replace(record, stars=int(repo.get("stars") or 0))


def find(catalog: Catalog, name: str) -> dict[str, Any] | None:
    """The project a person or an agent named: owner/name in any case, an
    address of GitHub, or the name alone when only one project has it."""
    said = str(name or "").strip().lower().removesuffix(".git").rstrip("/")
    said = said.partition("github.com/")[2] or said
    if not said:
        return None
    if "/" in said:
        said = "/".join(said.split("/")[:2])
        return next((repo for repo in catalog.repos if str(repo["full_name"]).lower() == said), None)
    same = [repo for repo in catalog.repos if str(repo["full_name"]).lower().partition("/")[2] == said]
    return same[0] if len(same) == 1 else None


def names_like(catalog: Catalog, text: str, limit: int = 10) -> list[dict[str, Any]]:
    """The projects whose name has these letters, the most starred first."""
    said = str(text or "").strip().lower()
    if not said:
        return []
    found = [repo for repo in catalog.repos if said in str(repo["full_name"]).lower()]

    def rank(repo: Mapping[str, Any]) -> tuple[bool, int]:
        owner, _, name = str(repo["full_name"]).lower().partition("/")
        return not (name.startswith(said) or owner.startswith(said)), -int(repo.get("stars") or 0)

    return sorted(found, key=rank)[:limit]


def unknown(catalog: Catalog, name: str) -> dict[str, Any]:
    """The answer about a project the catalog does not have."""
    every = {str(repo["full_name"]).lower(): str(repo["full_name"]) for repo in catalog.repos}
    said = str(name or "").strip()[:140]
    near = [str(repo["full_name"]) for repo in names_like(catalog, said.rpartition("/")[2], 3)]
    near += [every[one] for one in difflib.get_close_matches(said.lower(), every, 3, 0.75)]
    return {"error": "not_in_catalog", "repo": said, "similar": list(dict.fromkeys(near))[:3],
            "hint": "use owner/name; suggest_repository can queue a project that is missing"}


def license_of(repo: Mapping[str, Any]) -> str | None:
    """The SPDX name. NOASSERTION is GitHub saying that it did not recognize it."""
    spdx = repo.get("license_spdx") or None
    return "nonstandard: read the LICENSE file" if spdx == "NOASSERTION" else spdx


def _number(value: float | None) -> float | int | None:
    return None if value is None else int(value) if float(value).is_integer() else round(value, 1)


def health(store: maturity.MaturityStore, repo: Mapping[str, Any], site: str = SITE) -> dict[str, Any]:
    """The whole x-ray of one project of the catalog."""
    name = str(repo["full_name"])
    facts: dict[str, Any] = {
        "repo": name, "url": f"{site}/repos/{name}",
        "about": plain_text(repo.get("summary_en") or repo.get("description"))[:240],
        "category": repo.get("category"), "replaces": repo.get("saas_replaced") or None,
        "license": license_of(repo), "language": repo.get("language") or None, "archived": bool(repo.get("archived")),
        "stars": int(repo.get("stars") or 0), "hardware": hardware.facts(name),
    }
    record = record_of(store, repo)
    if record is None:
        return facts | {"status": "archived" if facts["archived"] else "not_measured", "last_push_at": repo.get("pushed_at"), "measured_at": None}
    weeks = store.star_weeks(name)
    value = maturity._compare_values(record, weeks)
    # The last week is still open, so it is left out. No weeks is no data.
    stars, commits = [count for _, count in weeks][:-1], list(record.commits_weeks)[:-1]

    def four(counts: Sequence[int], back: int = 0) -> int | None:
        piece = counts[len(counts) - 4 - back:len(counts) - back]
        return sum(piece) if len(counts) >= 4 + back else None

    return facts | {
        "status": "archived" if facts["archived"] else STATUS.get(maturity.state_of(record)[0], "unknown"),
        "stars_last_4_weeks": four(stars), "stars_previous_4_weeks": four(stars, 4),
        "stars_per_month": _number(value["stars_per_month"]) if weeks else None,
        "commits_total": record.commits_total,
        "commits_last_4_weeks": four(commits), "commits_previous_4_weeks": four(commits, 4),
        "commits_per_year": _number(round(value["commits_per_year"] or 0)) if record.commits_total else None,
        "contributors": record.contributors_total,
        "top_contributor_share_pct": _number(value["concentration_share"]),
        "prs_open": _number(value["prs_open"]), "pr_backlog_days": _number(value["backlog_days"]),
        "pr_merge_median_hours": _number(value["merge_median_hours"]),
        "releases_12m": record.releases_12m, "last_release_at": record.last_release_at or None,
        "last_push_at": record.pushed_at or None, "measured_at": record.collected_at,
    }


def short(store: maturity.MaturityStore, repo: Mapping[str, Any], site: str = SITE) -> dict[str, Any]:
    """The x-ray for a list: only what was measured, in few words."""
    full = health(store, repo, site)
    keep = ("repo", "url", "about", "category", "replaces", "license", "language", "status", *SHORT)
    return {key: full[key] for key in keep if full.get(key) is not None}


def compare_url(names: Iterable[str], site: str = SITE) -> str:
    return f"{site}/compare?" + "&".join(f"{key}={quote(name, safe='/')}" for key, name in zip("abcde", names))


def compare(store: maturity.MaturityStore, repos: Sequence[Mapping[str, Any]], site: str = SITE) -> dict[str, Any]:
    """The x-rays side by side, and who leads each number. There is no grade."""
    several = [health(store, repo, site) for repo in repos]
    leaders = {}
    for key in (*HIGHER, *LOWER):
        known = {one["repo"]: one.get(key) for one in several if one.get(key) is not None}
        # A project leads only against somebody.
        if len(known) > 1 and len(set(known.values())) > 1:
            best = (min if key in LOWER else max)(known.values())
            leaders[key] = [name for name, number in known.items() if number == best]
    return {"repos": several, "leaders": leaders, "lower_is_better": list(LOWER),
            "url": compare_url([one["repo"] for one in several], site)}


def fusions(every: Sequence[Mapping[str, Any]], query: str = "", limit: int = 10) -> list[dict[str, Any]]:
    """The recipes, or the ones about a request, the closest first."""
    asked = set(tokenize(query or ""))

    def common(one: Mapping[str, Any]) -> int:
        text = " ".join(str(one.get(key) or "") for key in ("intent", "intent_pt", "makes", "makes_pt", "how"))
        return len(asked & set(tokenize(f"{text} {' '.join(one['repos'])}".replace("/", " "))))

    ranked = [(common(one), one) for one in every]
    if asked:
        ranked = sorted((pair for pair in ranked if pair[0]), key=lambda pair: -pair[0])
    return [{key: one[key] for key in ("intent", "makes", "repos", "how", "status", "proof", "kit") if one.get(key)}
            for _, one in ranked[:limit]]
