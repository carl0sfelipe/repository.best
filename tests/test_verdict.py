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

    result = classify("logs", [other, best], match_threshold=0.50, fusion_threshold=0.25)

    assert isinstance(result, SearchResult)
    assert result.verdict == "MATCH"
    assert result.primary is best
    assert result.fusion is None
    assert result.threshold_used == 0.50
    assert result.candidates == (best, other)


def test_classify_returns_gap_when_nothing_passes() -> None:
    first = make_candidate("grafana/grafana", 0.20)
    second = make_candidate("netdata/netdata", 0.10)

    result = classify("logs", [first, second], match_threshold=0.50, fusion_threshold=0.25)

    assert result.verdict == "GAP"
    assert result.primary is None
    assert result.fusion is None


def test_classify_returns_fusion_when_only_the_pair_passes() -> None:
    first = make_candidate("grafana/grafana", 0.40)
    second = make_candidate("netdata/netdata", 0.40)
    third = make_candidate("signoz/signoz", 0.05)

    result = classify("logs", [third, first, second], match_threshold=0.50, fusion_threshold=0.30)

    assert result.verdict == "FUSION"
    assert result.primary is None
    assert result.fusion == (first, second)
    assert result.threshold_used == 0.30


def test_classify_prefers_match_over_fusion_when_both_pass() -> None:
    best = make_candidate("grafana/grafana", 0.90)
    second = make_candidate("netdata/netdata", 0.80)

    result = classify("logs", [best, second], match_threshold=0.50, fusion_threshold=0.30)

    assert result.verdict == "MATCH"
    assert result.primary is best
    assert result.fusion is None


def test_classify_ignores_candidates_scored_at_zero_when_pairing() -> None:
    first = make_candidate("grafana/grafana", 0.30)
    zero = make_candidate("netdata/netdata", 0.0)

    result = classify("logs", [first, zero], match_threshold=0.50, fusion_threshold=0.25)

    assert result.verdict == "GAP"
    assert result.fusion is None


def test_classify_picks_the_pair_with_the_highest_average() -> None:
    first = make_candidate("a/one", 0.40)
    second = make_candidate("b/two", 0.40)
    third = make_candidate("c/three", 0.10)

    result = classify("logs", [first, second, third], match_threshold=0.50, fusion_threshold=0.30)

    assert result.verdict == "FUSION"
    assert result.fusion == (first, second)


def test_classify_handles_an_empty_candidate_list() -> None:
    result = classify("logs", [], match_threshold=0.50, fusion_threshold=0.25)

    assert result.verdict == "GAP"
    assert result.primary is None
    assert result.fusion is None
    assert result.candidates == ()


def test_classify_sorts_candidates_by_score() -> None:
    low = make_candidate("a/low", 0.10)
    high = make_candidate("b/high", 0.90)

    result = classify("logs", [low, high], match_threshold=0.50, fusion_threshold=0.25)

    assert result.candidates == (high, low)
    assert result.primary is high


def test_candidate_and_result_are_frozen() -> None:
    candidate = make_candidate("grafana/grafana", 0.5)

    with pytest.raises(Exception):
        candidate.score = 0.9  # type: ignore[misc]
