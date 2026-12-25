"""The three-mode verdict: MATCH, FUSION or GAP."""

from dataclasses import dataclass
from typing import Literal, Sequence

Verdict = Literal["MATCH", "FUSION", "GAP"]


@dataclass(frozen=True)
class Candidate:
    """One catalog repository, scored against one query."""

    full_name: str
    category: str
    saas_replaced: str
    stars: int
    license_spdx: str | None
    pushed_at: str
    description: str
    topics: tuple[str, ...]
    score: float
    matched_terms: tuple[str, ...]
    origem: str = ""
    data_catalogacao: str = ""
    status_ativo: str = ""
    descricao_curta: str = ""
    summary_pt: str = ""
    summary_en: str = ""
    post_url: str = ""
    job: str = ""
    language: str = ""


@dataclass(frozen=True)
class SearchResult:
    """The three-mode answer for one query."""

    query: str
    verdict: Verdict
    primary: Candidate | None
    fusion: tuple[Candidate, ...] | None
    candidates: tuple[Candidate, ...]
    threshold_used: float
    # The parts of the request (`rb.intent.Part`), when it was understood.
    parts: tuple = ()
    # What the answer can be built with. A piece never makes a MATCH: a
    # library that recognizes speech is not an application that does it.
    pieces: tuple[Candidate, ...] = ()


def _matched(candidate: Candidate) -> set[str]:
    """The terms of the query this candidate matched."""
    return set(candidate.matched_terms)


def _pair_coverage(
    first: Candidate, second: Candidate, terms: Sequence[str]
) -> float:
    """How much of the intent the two candidates cover together.

    The coverage is the share of the query terms that at least one of the
    two matched. Two repositories that answer the same half of the question
    cover no more than the stronger one alone, so their coverage is small.
    """
    universe = set(terms)
    if not universe:
        return 0.0
    covered = (_matched(first) | _matched(second)) & universe
    return len(covered) / len(universe)


def _is_complementary(
    first: Candidate, second: Candidate, terms: Sequence[str]
) -> bool:
    """True when the second candidate covers a term the first one misses."""
    universe = set(terms)
    extra = (_matched(second) - _matched(first)) & universe
    return bool(extra)


def _pair_score(
    first: Candidate, second: Candidate, terms: Sequence[str]
) -> float:
    """The score of a pair of candidates.

    It is the share of the query terms the two cover together, multiplied
    by the score of the stronger of the two: a fusion answers the question
    when the two together cover it AND the stronger half is a good answer
    on its own.
    """
    return _pair_coverage(first, second, terms) * max(first.score, second.score)


def strongest_pair(
    matched: Sequence[Candidate], terms: Sequence[str]
) -> tuple[tuple[Candidate, Candidate] | None, float]:
    """The complementary pair that answers best, and its score."""
    best_pair: tuple[Candidate, Candidate] | None = None
    best_pair_score = 0.0
    # Of those that cover the same terms only the best can be in the pair, and
    # `matched` comes best first: a large catalog has few different covers.
    covers: dict[frozenset[str], Candidate] = {}
    for candidate in matched:
        covers.setdefault(frozenset(_matched(candidate)), candidate)
    matched = list(covers.values())
    for i in range(len(matched)):
        for j in range(i + 1, len(matched)):
            first, second = matched[i], matched[j]
            if not _is_complementary(first, second, terms):
                continue
            score = _pair_score(first, second, terms)
            if best_pair is None or score > best_pair_score:
                best_pair = (first, second)
                best_pair_score = score
    return best_pair, best_pair_score


def classify(
    query: str,
    candidates: list[Candidate],
    match_threshold: float,
    fusion_threshold: float,
    terms: Sequence[str],
) -> SearchResult:
    """Decide MATCH / FUSION / GAP.

    MATCH   -> the best candidate has score >= match_threshold.
    FUSION  -> no candidate reaches match_threshold, but a PAIR of
               complementary candidates covers the intent well enough.
    GAP     -> neither.

    A candidate that matched nothing (score 0.0) is not a candidate: it
    stays out of the ranked list. A GAP that shows ten repositories with
    score 0.000 announces "it does not exist" and then lists ten
    repositories that have nothing to do with the question.

    The score of a pair is the share of the query terms the two cover
    together, multiplied by the score of the stronger of the two, and the
    pair considered is the best one of that. Only complementary pairs
    count: the second repository has to cover at least one term the first
    one misses. Two repositories that answer the same half of the question
    are a duplicate, not a fusion.

    `terms` are the terms of the query after tokenization, the same ones
    the candidates were scored against.
    """
    ordered = sorted(candidates, key=lambda c: c.score, reverse=True)
    matched = [c for c in ordered if c.score > 0]

    if not matched:
        return SearchResult(
            query=query,
            verdict="GAP",
            primary=None,
            fusion=None,
            candidates=(),
            threshold_used=match_threshold,
        )

    best = matched[0]
    if best.score >= match_threshold:
        return SearchResult(
            query=query,
            verdict="MATCH",
            primary=best,
            fusion=None,
            candidates=tuple(matched),
            threshold_used=match_threshold,
        )

    best_pair, best_pair_score = strongest_pair(matched, terms)
    if best_pair is not None and best_pair_score >= fusion_threshold:
        return SearchResult(
            query=query,
            verdict="FUSION",
            primary=None,
            fusion=best_pair,
            candidates=tuple(matched),
            threshold_used=fusion_threshold,
        )

    return SearchResult(
        query=query,
        verdict="GAP",
        primary=None,
        fusion=None,
        candidates=tuple(matched),
        threshold_used=match_threshold,
    )
