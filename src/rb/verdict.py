"""The three-mode verdict: MATCH, FUSION or GAP."""

from dataclasses import dataclass
from typing import Literal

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


@dataclass(frozen=True)
class SearchResult:
    """The three-mode answer for one query."""

    query: str
    verdict: Verdict
    primary: Candidate | None
    fusion: tuple[Candidate, Candidate] | None
    candidates: tuple[Candidate, ...]
    threshold_used: float


def classify(
    query: str,
    candidates: list[Candidate],
    match_threshold: float,
    fusion_threshold: float,
) -> SearchResult:
    """Decide MATCH / FUSION / GAP.

    MATCH   -> the best candidate has score >= match_threshold.
    FUSION  -> no candidate reaches match_threshold, but the best PAIR of
               candidates has a combined score >= fusion_threshold.
    GAP     -> neither.

    The combined score of a pair is the average of the two candidate scores,
    and the pair considered is the one with the highest average among the
    candidates whose score is above zero. `threshold_used` reports the
    threshold that produced the verdict.
    """
    ordered = sorted(candidates, key=lambda c: c.score, reverse=True)

    if not ordered:
        return SearchResult(
            query=query,
            verdict="GAP",
            primary=None,
            fusion=None,
            candidates=(),
            threshold_used=match_threshold,
        )

    best = ordered[0]
    if best.score >= match_threshold:
        return SearchResult(
            query=query,
            verdict="MATCH",
            primary=best,
            fusion=None,
            candidates=tuple(ordered),
            threshold_used=match_threshold,
        )

    positive = [c for c in ordered if c.score > 0]
    best_pair: tuple[Candidate, Candidate] | None = None
    best_pair_score = 0.0
    for i in range(len(positive)):
        for j in range(i + 1, len(positive)):
            average = (positive[i].score + positive[j].score) / 2
            if best_pair is None or average > best_pair_score:
                best_pair = (positive[i], positive[j])
                best_pair_score = average

    if best_pair is not None and best_pair_score >= fusion_threshold:
        return SearchResult(
            query=query,
            verdict="FUSION",
            primary=None,
            fusion=best_pair,
            candidates=tuple(ordered),
            threshold_used=fusion_threshold,
        )

    return SearchResult(
        query=query,
        verdict="GAP",
        primary=None,
        fusion=None,
        candidates=tuple(ordered),
        threshold_used=match_threshold,
    )
