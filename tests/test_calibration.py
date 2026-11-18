"""Tests for the measured calibration of the MATCH and FUSION thresholds."""

import json
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
CALIBRATION_PATH = REPO_ROOT / "data" / "eval" / "calibration.json"

VERDICTS = ("MATCH", "FUSION", "GAP")


@pytest.fixture(scope="module")
def calibration() -> dict:
    return json.loads(CALIBRATION_PATH.read_text(encoding="utf-8"))


def test_calibration_file_exists_and_is_valid_json() -> None:
    assert CALIBRATION_PATH.is_file()

    payload = json.loads(CALIBRATION_PATH.read_text(encoding="utf-8"))

    assert isinstance(payload, dict)


def test_calibration_has_every_expected_key(calibration: dict) -> None:
    for key in (
        "match_threshold",
        "fusion_threshold",
        "accuracy",
        "measured_at",
        "queries_total",
        "per_verdict",
    ):
        assert key in calibration, f"calibration is missing the key {key}"


def test_calibration_thresholds_are_inside_the_unit_interval(calibration: dict) -> None:
    assert 0.0 < calibration["match_threshold"] < 1.0
    assert 0.0 < calibration["fusion_threshold"] < 1.0


def test_calibration_accuracy_is_high_enough(calibration: dict) -> None:
    assert calibration["accuracy"] >= 0.60


def test_calibration_was_measured_on_enough_queries(calibration: dict) -> None:
    assert calibration["queries_total"] >= 20


def test_calibration_reports_every_verdict(calibration: dict) -> None:
    per_verdict = calibration["per_verdict"]

    assert isinstance(per_verdict, dict)
    for verdict in VERDICTS:
        assert verdict in per_verdict, f"per_verdict is missing {verdict}"
        stats = per_verdict[verdict]
        assert "correct" in stats
        assert "total" in stats
        assert stats["correct"] <= stats["total"]
