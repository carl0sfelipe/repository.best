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
from itertools import zip_longest
from pathlib import Path

from .catalog import Catalog
from .search import STOPWORDS, _having, _stem, candidate_for, fold, is_named, product_named, said_together, says, search_intents, tokenize
from .verdict import Candidate, SearchResult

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
    # True when the request is for something to build with, so a library or a
    # framework is the whole answer.
    pieces: bool = False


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


# A need marked `whole` is made of common words ("code", "video"): it is only
# what was asked when the request says nothing else. "Open" and "aberto" do say
# something: "video com codigo aberto" is not a video made with code.
_SMALL = STOPWORDS - {"open", "source", "aberto"}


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
            if need.get("whole") and any(word not in hits and word not in _SMALL for word in words):
                continue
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
                parts.extend(Part(one["pt"], one["en"], tuple(one["repos"]), one["github"], True, bool(need.get("pieces")))
                             for one in need.get("parts") or [need])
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
    whole = [name for name in names if does[name] == len(parts)
             and (by_name[name].get("saas_replaced") or all(part.pieces for part in parts))]
    # Most parts first; then the order of the need, which is best first.
    names.sort(key=lambda name: -does[name])
    candidates = tuple(candidate_for(by_name[name], does[name] / len(parts)) for name in names)

    primary, fusion = None, None
    done = [part for part in parts if part.repos]
    if whole:
        verdict, primary = "MATCH", next(one for one in candidates if one.full_name == whole[0])
    elif not done or does[names[0]] == len(done):
        # Nothing, one part of several, or one piece that still needs a product around it.
        verdict = "GAP"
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
    if catalog.pieces.repos:
        found = search_intents(catalog.pieces, query, 1.0, 1.0, limit=len(catalog.pieces.repos))
        does |= {candidate.full_name: set(candidate.matched_terms) for candidate in found.candidates}
    for fusion in load_fusions():
        first, second = (does.get(name, set()) for name in fusion["repos"])
        # Each project has to bring something the other one does not.
        if first - second and second - first and asked <= set(tokenize(fusion["intent"])):
            pair = tuple(candidate_for(by_name[name], 0.5) for name in fusion["repos"])
            others = tuple(one for one in base.candidates if one.full_name not in fusion["repos"])
            return replace(base, verdict="FUSION", primary=None, fusion=pair,
                           candidates=pair + others)
    return base


# A piece asked for by its name is the answer when the name is not just a word:
# the project has it as its owner too, few projects say it, or everybody knows it.
FEW, FAMOUS = 12, 30_000


def named_piece(catalog: Catalog, query: str) -> Candidate | None:
    """The library or framework whose name is the whole request."""
    found = [repo for repo in catalog.pieces.repos if is_named(repo, query)]
    if not found:
        return None
    best = max(found, key=lambda repo: int(repo.get("stars") or 0))
    owner, _, name = str(best["full_name"]).lower().partition("/")
    clear = ("/" in query or owner == name or int(best.get("stars") or 0) >= FAMOUS
             or len(_having(catalog).get(_stem(name), ())) <= FEW)
    return candidate_for(best, 1.0) if clear else None


# How much of a request a piece has to cover, and how many are shown.
PIECE_SCORE, PIECES_SHOWN = 0.6, 6

# From this score on, a piece is the answer and not only something to build with.
PIECE_ANSWERS = 0.8
# How much more a piece needs to pass a finished project that also matches.
CLEARLY_BETTER, A_BIT_BETTER, SAID_BETTER = 0.1, 0.05, 0.15


def pieces_for(catalog: Catalog, query: str, parts: tuple[Part, ...] = ()) -> tuple[Candidate, ...]:
    """What somebody could build the answer with, the best of each part."""
    if not catalog.pieces.repos:
        return ()
    asked = [text for part in parts for text in (part.github, part.en) if text] or [query]
    lists = [[one for one in search_intents(catalog.pieces, text, 1.0, 1.0, limit=PIECES_SHOWN).candidates if one.score >= PIECE_SCORE]
             for text in dict.fromkeys(asked)]
    word = tokenize(query)
    if len(word) == 1 and any(is_named(repo, query) for repo in catalog.repos):
        # Beside a project asked for by its name, only what names it too.
        known = {str(repo["full_name"]): repo for repo in catalog.pieces.repos}
        lists = [[one for one in found if says(known[one.full_name], word[0])] for found in lists]
    # One of each list in turn, so that the first part does not take it all.
    turns = [one for row in zip_longest(*lists) for one in row if one is not None]
    named = {name for part in parts for name in part.repos}
    return tuple({one.full_name: one for one in turns if one.full_name not in named}.values())[:PIECES_SHOWN]


def better_piece(catalog: Catalog, query: str, found: SearchResult, piece: Candidate) -> bool:
    """True when a library answers better than the finished project that won.

    "Make a chart in python": a trading platform has both words, far apart; a
    chart library says them in one sentence."""
    best = found.primary
    if found.verdict != "MATCH" or best is None or is_named({"full_name": best.full_name}, query) or product_named(query):
        return False
    if piece.score >= best.score + CLEARLY_BETTER:
        return True
    known = {str(repo["full_name"]): repo for repo in catalog.repos}
    said = [said_together(catalog, known[one.full_name], query) for one in (piece, best)]
    return piece.score >= best.score + A_BIT_BETTER and said[0] >= said[1] + SAID_BETTER


def answer(
    catalog: Catalog, query: str, match_threshold: float, fusion_threshold: float, limit: int = 10
) -> SearchResult:
    """The answer every surface gives: the parts when the request is known,
    the lexical engine when it is not."""
    products = catalog.finished
    base = search_intents(products, query, match_threshold, fusion_threshold, limit=len(products.repos))
    parts = understand(products, query, match_threshold, fusion_threshold)
    pieces = pieces_for(catalog, query, parts)
    if parts:
        return replace(judge(catalog, query, parts, base, limit), pieces=pieces)
    asked = named_piece(catalog, query)
    if asked and not (base.primary and is_named({"full_name": base.primary.full_name}, query)):
        others = tuple(one for one in base.candidates if one.score >= match_threshold)
        return replace(base, verdict="MATCH", primary=asked, fusion=None, candidates=(asked, *others)[:limit],
                       pieces=tuple(one for one in pieces if one.full_name != asked.full_name))
    found = proposed_pair(catalog, query, base)
    if pieces and pieces[0].score >= PIECE_ANSWERS and (found.verdict == "GAP" or better_piece(catalog, query, found, pieces[0])):
        # "Java cache library": the tool is all that was asked for. To say that
        # nothing exists, with the right project below, sends the person away.
        others = tuple(one for one in found.candidates if one.score >= match_threshold)
        return replace(found, verdict="MATCH", primary=pieces[0], candidates=(pieces[0], *others)[:limit], pieces=pieces[1:])
    return replace(found, candidates=found.candidates[:limit], pieces=pieces)
