"""Tests for the three-mode verdict."""

import dataclasses

import pytest

from rb.verdict import Candidate, SearchResult, classify


def make_candidate(full_name: str, score: float, **overrides: object) -> Candidate:
    fields: dict[str, object] = {
        "full_name": full_name,
        "category": "observability",
        "saas_replaced": "Datadog",
        "stars": 1000,
        "license_spdx": "MIT",
        "pushed_at": "2026-11-18T04:55:31Z",
        "description": "An open source platform.",
        "topics": ("observability",),
        "score": score,
        "matched_terms": ("logs",),
    }
    fields.update(overrides)
    return Candidate(**fields)


def test_classify_returns_match_when_the_best_candidate_passes() -> None:
    best = make_candidate("grafana/grafana", 0.80)
    other = make_candidate("netdata/netdata", 0.30)

    result = classify(
        "logs", [other, best], match_threshold=0.50, fusion_threshold=0.25,
        terms=["logs"],
    )

    assert isinstance(result, SearchResult)
    assert result.verdict == "MATCH"
    assert result.primary is best
    assert result.fusion is None
    assert result.threshold_used == 0.50
    assert result.candidates == (best, other)


def test_classify_returns_gap_when_nothing_passes() -> None:
    first = make_candidate("grafana/grafana", 0.20, matched_terms=("logs",))
    second = make_candidate("netdata/netdata", 0.10, matched_terms=("metrics",))

    result = classify(
        "logs", [first, second], match_threshold=0.50, fusion_threshold=0.25,
        terms=["logs", "metrics"],
    )

    assert result.verdict == "GAP"
    assert result.primary is None
    assert result.fusion is None


def test_classify_returns_fusion_when_only_the_pair_passes() -> None:
    first = make_candidate("grafana/grafana", 0.40, matched_terms=("logs",))
    second = make_candidate("netdata/netdata", 0.40, matched_terms=("metrics",))
    third = make_candidate("signoz/signoz", 0.05, matched_terms=("logs",))

    result = classify(
        "logs", [third, first, second], match_threshold=0.50,
        fusion_threshold=0.30, terms=["logs", "metrics"],
    )

    assert result.verdict == "FUSION"
    assert result.primary is None
    assert result.fusion == (first, second)
    assert result.threshold_used == 0.30


def test_classify_prefers_match_over_fusion_when_both_pass() -> None:
    best = make_candidate("grafana/grafana", 0.90)
    second = make_candidate("netdata/netdata", 0.80)

    result = classify(
        "logs", [best, second], match_threshold=0.50, fusion_threshold=0.30,
        terms=["logs"],
    )

    assert result.verdict == "MATCH"
    assert result.primary is best
    assert result.fusion is None


def test_classify_ignores_candidates_scored_at_zero_when_pairing() -> None:
    first = make_candidate("grafana/grafana", 0.30, matched_terms=("logs",))
    zero = make_candidate("netdata/netdata", 0.0, matched_terms=())

    result = classify(
        "logs", [first, zero], match_threshold=0.50, fusion_threshold=0.25,
        terms=["logs"],
    )

    assert result.verdict == "GAP"
    assert result.fusion is None


def test_classify_leaves_the_candidates_matched_at_zero_out_of_the_list() -> None:
    """A repository that matched nothing is not a candidate.

    A GAP that lists ten repositories with score 0.000 announces that the
    catalog does not cover the question and then lists ten repositories
    that have nothing to do with it.
    """
    first = make_candidate("grafana/grafana", 0.30, matched_terms=("logs",))
    zero = make_candidate("netdata/netdata", 0.0, matched_terms=())

    result = classify(
        "logs", [first, zero], match_threshold=0.50, fusion_threshold=0.25,
        terms=["logs"],
    )

    assert result.candidates == (first,)


def test_classify_picks_the_complementary_pair_and_not_the_near_duplicate() -> None:
    """The pair of a fusion has to answer two different halves.

    Two repositories of the same category that match the same terms cover
    no more than the stronger one alone: they are a duplicate, not a
    fusion. The pair that answers the question is the one where the second
    repository covers what the first one misses.
    """
    analytics = make_candidate(
        "plausible/analytics", 0.33, matched_terms=("track",)
    )
    duplicate = make_candidate(
        "PostHog/posthog", 0.30, matched_terms=("track",)
    )
    other_half = make_candidate(
        "CapSoftware/Cap", 0.17, matched_terms=("record",)
    )

    result = classify(
        "record a demo and track the analytics",
        [analytics, duplicate, other_half],
        match_threshold=0.42,
        fusion_threshold=0.15,
        terms=["record", "track"],
    )

    assert result.verdict == "FUSION"
    assert result.fusion == (analytics, other_half)


def test_classify_does_not_call_a_redundant_pair_a_fusion() -> None:
    """Two repositories that answer the same half are not a fusion."""
    first = make_candidate("grafana/grafana", 0.40, matched_terms=("logs",))
    second = make_candidate("signoz/signoz", 0.40, matched_terms=("logs",))

    result = classify(
        "logs", [first, second], match_threshold=0.50, fusion_threshold=0.30,
        terms=["logs"],
    )

    assert result.verdict == "GAP"
    assert result.fusion is None


def test_classify_handles_an_empty_candidate_list() -> None:
    result = classify(
        "logs", [], match_threshold=0.50, fusion_threshold=0.25, terms=["logs"]
    )

    assert result.verdict == "GAP"
    assert result.primary is None
    assert result.fusion is None
    assert result.candidates == ()


def test_classify_sorts_candidates_by_score() -> None:
    low = make_candidate("a/low", 0.10)
    high = make_candidate("b/high", 0.90)

    result = classify(
        "logs", [low, high], match_threshold=0.50, fusion_threshold=0.25,
        terms=["logs"],
    )

    assert result.candidates == (high, low)
    assert result.primary is high


def test_candidate_and_result_are_frozen() -> None:
    candidate = make_candidate("grafana/grafana", 0.5)

    with pytest.raises(Exception):
        candidate.score = 0.9  # type: ignore[misc]

    result = classify(
        "logs", [candidate], match_threshold=0.50, fusion_threshold=0.25,
        terms=["logs"],
    )

    with pytest.raises(dataclasses.FrozenInstanceError):
        result.verdict = "MATCH"  # type: ignore[misc]
