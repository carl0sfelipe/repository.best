"""What a person asked for, split into the parts that have to exist.

"I want to generate a video with AI and post it on YouTube" is two needs,
and the useful answer is which project does each one and which part is
missing. The lexical engine in `search.py` counts words; this module knows
the everyday requests listed in `data/intents.json`, in Portuguese and in
English. A request it does not know goes to the lexical engine unchanged.
"""

import json
import re
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from .catalog import Catalog
from .search import candidate_for, fold, search_intents, tokenize
from .verdict import SearchResult

NEEDS_PATH = Path(__file__).resolve().parents[2] / "data" / "intents.json"

# A part nobody described in the data file needs at least this many words
# that mean something: "and Instagram" alone is not a part of a project.
MIN_UNKNOWN_WORDS = 3

_WORD_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_SPLIT_RE = re.compile(r"\s*(?:[,;+]|\b(?:e(?![-])|and|then|depois|also|também)\b)\s*", re.I)
_LEAD_RE = re.compile(
    r"^(?:(?:eu|i|quero|queria|preciso|gostaria|de|want|need|would|like|to|para|me|um|uma|a|an)\s+)+",
    re.I,
)


@dataclass(frozen=True)
class Part:
    """One thing the request needs. No repos means nobody does it yet."""

    pt: str
    en: str
    repos: tuple[str, ...] = ()
    github: str = ""
    # True when the words for GitHub are ours, and not what a visitor typed.
    known: bool = False


@lru_cache(maxsize=1)
def needs() -> list[dict]:
    """The needs of the data file, with each phrase ready to be compared."""
    items = json.loads(NEEDS_PATH.read_text(encoding="utf-8"))["needs"]
    for item in items:
        item["rules"] = [[word.split("|") for word in phrase.split()] for phrase in item["phrases"]]
    return items


def _hit(options: list[str], words: list[str]) -> str | None:
    """The first word that satisfies one position of a phrase."""
    for word in words:
        for option in options:
            if word == option or (option.endswith("*") and word.startswith(option[:-1])):
                return word
    return None


# Two opposite needs with the same words: the order is what tells them apart.
_ORDERED = ((re.compile(r"text[ -]to[ -]speech"), "tts"), (re.compile(r"speech[ -]to[ -]text"), "stt"))


def _needs_in(text: str) -> list[dict]:
    """The needs named in one piece of text, the most specific ones only."""
    text = fold(text)
    for pattern, short in _ORDERED:
        text = pattern.sub(short, text)
    words = _WORD_RE.findall(text)
    found: list[tuple[dict, frozenset[str]]] = []
    for need in needs():
        best: frozenset[str] = frozenset()
        for rule in need["rules"]:
            hits = [_hit(options, words) for options in rule]
            if all(hits) and len(set(hits)) == len(hits) and len(hits) > len(best):
                best = frozenset(hits)
        if best:
            found.append((need, best))
    # In the order of the request: the steps of a journey are told in order.
    found.sort(key=lambda pair: min(words.index(hit) for hit in pair[1]))
    return [need for need, hits in found if not any(hits < other for _, other in found)]


def understand(
    catalog: Catalog, query: str, match_threshold: float, fusion_threshold: float
) -> tuple[Part, ...]:
    """The parts of the request, or nothing when no part is a known need."""
    parts: list[Part] = []
    seen: set[str] = set()
    known = False
    clauses = [clause for clause in _SPLIT_RE.split(query) if clause and clause.strip()]
    if not any(_needs_in(clause) for clause in clauses):
        clauses = [query]
    for clause in clauses:
        found = _needs_in(clause)
        for need in found:
            if need["key"] not in seen:
                seen.add(need["key"])
                parts.append(Part(need["pt"], need["en"], tuple(need["repos"]), need["github"], True))
        known = known or bool(found)
        words = tokenize(clause)
        if not found and len(words) >= MIN_UNKNOWN_WORDS:
            label = _LEAD_RE.sub("", clause.strip())
            best = search_intents(catalog, clause, match_threshold, fusion_threshold).primary
            parts.append(Part(label, label, (best.full_name,) if best else (), " ".join(words)))
    return tuple(parts) if known else ()


def incomplete(result: SearchResult) -> bool:
    """True when something of the request has no project yet."""
    return result.verdict == "GAP" or any(not part.repos for part in result.parts)


def judge(
    catalog: Catalog, query: str, parts: tuple[Part, ...], base: SearchResult, limit: int
) -> SearchResult:
    """The verdict that follows from the parts.

    One project that does every part is a MATCH. Parts done by different
    projects are a FUSION, even when one more part is missing: the page and
    the API say which. With less than two projects and a missing part, it is
    a GAP.
    """
    by_name = {str(repo.get("full_name")): repo for repo in catalog.repos}
    parts = tuple(replace(part, repos=tuple(r for r in part.repos if r in by_name)) for part in parts)
    names = list(dict.fromkeys(name for part in parts for name in part.repos))
    does = {name: sum(name in part.repos for part in parts) for name in names}
    lexical = {candidate.full_name: candidate.score for candidate in base.candidates}
    # Most parts first; then the one whose own text is closest to the words.
    names.sort(key=lambda name: (-does[name], -lexical.get(name, 0.0)))
    candidates = tuple(candidate_for(by_name[name], does[name] / len(parts)) for name in names)

    primary, fusion = None, None
    done = [part for part in parts if part.repos]
    if not done or (len(done) < len(parts) and does[names[0]] == len(done)):
        verdict = "GAP"
    elif does[names[0]] == len(parts):
        verdict, primary = "MATCH", candidates[0]
    else:
        verdict = "FUSION"
        chosen: list[str] = []
        for part in done:
            if not set(part.repos) & set(chosen):
                chosen.append(part.repos[0])
        fusion = tuple(candidate_for(by_name[name], does[name] / len(parts)) for name in chosen)
    return SearchResult(query, verdict, primary, fusion, candidates[:limit], base.threshold_used, parts)


def proposed_pair(catalog: Catalog, query: str, base: SearchResult) -> SearchResult:
    """The pair somebody described for this request, when no single project
    does all of it. A pair with instructions is better than a computed one."""
    from .fusions import load_fusions

    asked = set(tokenize(query))
    if len(asked) < 2 or (base.primary and asked <= set(base.primary.matched_terms)):
        return base
    by_name = {str(repo.get("full_name")): repo for repo in catalog.repos}
    does = {candidate.full_name: set(candidate.matched_terms) for candidate in base.candidates}
    for fusion in load_fusions():
        first, second = (does.get(name, set()) for name in fusion["repos"])
        # Each project has to bring something the other one does not.
        if first - second and second - first and asked <= set(tokenize(fusion["intent"])):
            pair = tuple(candidate_for(by_name[name], 0.5) for name in fusion["repos"])
            others = tuple(one for one in base.candidates if one.full_name not in fusion["repos"])
            return replace(base, verdict="FUSION", primary=None, fusion=pair,
                           candidates=pair + others)
    return base


def answer(
    catalog: Catalog, query: str, match_threshold: float, fusion_threshold: float, limit: int = 10
) -> SearchResult:
    """The answer every surface gives: the parts when the request is known,
    the lexical engine when it is not."""
    base = search_intents(catalog, query, match_threshold, fusion_threshold, limit=len(catalog.repos))
    parts = understand(catalog, query, match_threshold, fusion_threshold)
    if parts:
        return judge(catalog, query, parts, base, limit)
    found = proposed_pair(catalog, query, base)
    return replace(found, candidates=found.candidates[:limit])
