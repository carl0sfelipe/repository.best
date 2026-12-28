"""Two or three projects for what somebody is building right now.

A search answers a question. This answers a coding agent in the middle of a
task, that did not ask to read a list: few projects, each with the reason, and
nothing at all when the catalog has nothing close. It never calls a language
model, so what the agent says about the work stays on this server.

The order comes only from the four things of `RANKED_BY`. Nobody can pay for a
place in it.
"""

from __future__ import annotations

import math
import re
from datetime import datetime
from typing import Any, Mapping, Sequence

from . import hardware, maturity, xray
from .assist import clean_turns
from .catalog import Catalog
from .intent import answer
from .search import _stem, fold, tokenize

MOST = 3
RANKED_BY = ("relevance", "adoption", "freshness", "cost")
KINDS = ("any", "app", "library")

# A project below this covers too little of the request to be put in front of
# somebody who did not ask for a list.
CLOSE_ENOUGH = 0.7
# How much each thing moves the order. Relevance is first on purpose: a famous
# project that does something else is not a suggestion.
WEIGHTS = {"relevance": 0.5, "adoption": 0.25, "freshness": 0.15, "cost": 0.1}
# The stars that count as "everybody knows it"; the scale is logarithmic.
WELL_KNOWN = 100_000

PERMISSIVE = frozenset({"MIT", "MIT-0", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "0BSD", "Unlicense", "Zlib",
                        "CC0-1.0", "PostgreSQL", "BSL-1.0"})
WEAK_COPYLEFT = frozenset({"MPL-2.0", "LGPL-2.1", "LGPL-3.0", "EPL-1.0", "EPL-2.0"})
STRONG_COPYLEFT = frozenset({"GPL-2.0", "GPL-3.0", "AGPL-3.0", "EUPL-1.2", "OSL-3.0"})
# How sure it is that a project does the thing, and how that is said.
RELEVANCE = {"listed": (1.0, "listed for this need"), "described": (1.0, "describes itself as this"),
             "tagged": (0.75, "has this as a topic"), "label": (0.55, "has this only as a topic"), "words": (0.55, "covers the words of the need")}
LICENSE_POINTS = {"permissive": 1.0, "weak_copyleft": 0.8, "strong_copyleft": 0.5, "read_the_license": 0.2}

# A project in these states is not something to start using today.
STOPPED = frozenset({"archived", "abandoned", "inactive"})
SAME_LANGUAGE = {"javascript": "typescript", "js": "typescript", "ts": "typescript", "node": "typescript", "golang": "go",
                 "py": "python", "c++": "cpp", "c#": "csharp"}


def license_kind(spdx: object) -> str:
    """What the license asks of who uses the project. Unknown is said as unknown."""
    name = str(spdx or "")
    if name in PERMISSIVE:
        return "permissive"
    if name in WEAK_COPYLEFT:
        return "weak_copyleft"
    return "strong_copyleft" if name in STRONG_COPYLEFT else "read_the_license"


def _language(name: object) -> str:
    said = str(name or "").strip().lower()
    return SAME_LANGUAGE.get(said, said)


def _days(then: object, now: object) -> int | None:
    try:
        first, last = (datetime.fromisoformat(str(one).replace("Z", "+00:00")) for one in (then, now))
        return max(0, (last - first).days)
    except (TypeError, ValueError):
        return None


def _says(repo: Mapping[str, Any], asked: Sequence[str]) -> str:
    """Where the project says the request, with the words side by side. Many
    projects have "vector" and "database" somewhere; a vector database says it.
    A description is what the project is. A topic is often only a label."""

    def told(*texts: str) -> bool:
        for text in texts:
            words = [_stem(word) for word in re.findall(r"[a-z0-9]+", fold(text))]
            if any(words[at:at + len(asked)] == list(asked) for at in range(len(words) - len(asked) + 1)):
                return True
        return False

    if not asked:
        return ""
    if told(str(repo.get("job") or ""), str(repo.get("description") or ""), str(repo["full_name"]).partition("/")[2]):
        return "described"
    if not told(*map(str, repo.get("topics") or ())):
        return ""
    # A topic that no word of its own texts confirms is the weakest of all.
    own = {_stem(word) for key in ("description", "summary_en") for word in tokenize(str(repo.get(key) or ""))}
    return "tagged" if own & set(asked) else "label"


def _freshness(status: str, days: int | None) -> float:
    if status == "low_activity" or days is None:
        return 0.2
    return 1.0 if days <= 30 else 0.7 if days <= 90 else 0.4


def _machine(name: str) -> dict[str, Any] | None:
    """What the author says it needs to run, or None when nothing is said."""
    needs = hardware.facts(name)
    return {key: value for key, value in needs.items() if value} if needs and needs["sources"] else None


def suggest(
    catalog: Catalog, store: maturity.MaturityStore, thresholds: tuple[float, float], need: str,
    language: str = "", kind: str = "any", permissive_only: bool = False, limit: int = MOST, site: str = xray.SITE,
) -> dict[str, Any]:
    """The projects worth a look for one need, best first, or an empty list."""
    need = (clean_turns([str(need or "")]) or [""])[0]
    found = answer(catalog, need, *thresholds, limit=20)
    known = {str(repo["full_name"]): repo for repo in catalog.repos}
    # A request the catalog understands has its projects chosen by hand.
    chosen = {name for part in found.parts for name in part.repos}
    asked = [_stem(word) for word in tokenize(need)]
    spoken = _language(language)

    rows = []
    for candidate in {one.full_name: one for one in (*found.candidates, *found.pieces)}.values():
        repo = known[candidate.full_name]
        library = not repo.get("saas_replaced")
        if (kind == "app" and library) or (kind == "library" and not library):
            continue
        by_hand = candidate.full_name in chosen
        said = "listed" if by_hand else _says(repo, asked) or "words"
        if not by_hand and candidate.score < CLOSE_ENOUGH:
            continue
        # The pieces of a request that was understood were found by its words.
        if chosen and said == "words":
            continue
        # Code in another language is no use as a library. A server is.
        if library and spoken and _language(repo.get("language")) != spoken:
            continue
        rights = license_kind(repo.get("license_spdx"))
        if permissive_only and rights != "permissive":
            continue
        facts = xray.health(store, repo, site)
        if facts["status"] in STOPPED:
            continue
        idle = _days(facts.get("last_push_at"), facts["measured_at"] or catalog.fetched_at)
        points = {
            "relevance": RELEVANCE[said][0],
            "adoption": min(1.0, math.log10(max(facts["stars"], 1)) / math.log10(WELL_KNOWN)),
            "freshness": _freshness(facts["status"], idle),
            "cost": LICENSE_POINTS[rights],
        }
        rows.append((said, sum(WEIGHTS[key] * points[key] for key in WEIGHTS), facts["stars"], facts, {
            "relevance": RELEVANCE[said][1],
            "adoption": {"stars": facts["stars"], "stars_last_4_weeks": facts.get("stars_last_4_weeks")},
            "freshness": {"status": facts["status"], "last_push_at": facts.get("last_push_at"),
                          "last_release_at": facts.get("last_release_at"), "measured_at": facts["measured_at"]},
            "cost": {"license": facts["license"], "license_kind": rights, "replaces_paid": facts["replaces"],
                     "hardware": _machine(candidate.full_name)},
        }, "library" if library else "app"))
    # Two that surely do it are better than three with a guess among them.
    sure = [row for row in rows if row[0] != "words"]
    rows = sure if len(sure) > 1 else rows
    rows.sort(key=lambda row: (-row[1], -row[2], row[3]["repo"]))

    picks = [{"repo": facts["repo"], "url": facts["url"], "about": facts["about"], "kind": what,
              "language": facts["language"], **why} for _, _, _, facts, why, what in rows[:max(1, min(int(limit), MOST))]]
    result: dict[str, Any] = {"need": need, "suggestions": picks, "ranked_by": list(RANKED_BY), "sponsored": False}
    if len(picks) > 1:
        result["compare_url"] = xray.compare_url([one["repo"] for one in picks], site)
    if not picks:
        result["hint"] = "nothing close enough: try once with fewer words (the kind of thing, 1 to 3 words), or say nothing"
    return result
