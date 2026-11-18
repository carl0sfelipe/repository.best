"""Tests for the answer wall."""

from pathlib import Path

from rb.wall import AnswerWall


def test_first_record_has_one_occurrence(tmp_path: Path) -> None:
    wall = AnswerWall(tmp_path / "wall.sqlite3")
    try:
        entry = wall.record("alternative to datadog for logs")
        assert entry.occurrences == 1
        assert entry.query == "alternative to datadog for logs"
        assert entry.first_seen == entry.last_seen
    finally:
        wall.close()


def test_equivalent_query_is_deduplicated(tmp_path: Path) -> None:
    wall = AnswerWall(tmp_path / "wall.sqlite3")
    try:
        wall.record("alternative to datadog for logs")
        entry = wall.record("logs datadog alternative")
        assert entry.occurrences == 2
        assert len(wall.list_all()) == 1
    finally:
        wall.close()


def test_different_query_creates_a_second_line(tmp_path: Path) -> None:
    wall = AnswerWall(tmp_path / "wall.sqlite3")
    try:
        wall.record("alternative to datadog for logs")
        wall.record("self hosted password manager for teams")
        entries = wall.list_all()
        assert len(entries) == 2
        assert {entry.query for entry in entries} == {
            "alternative to datadog for logs",
            "self hosted password manager for teams",
        }
    finally:
        wall.close()


def test_intent_boilerplate_does_not_merge_two_demands(tmp_path: Path) -> None:
    wall = AnswerWall(tmp_path / "wall.sqlite3")
    try:
        wall.record("open source alternative to stripe for billing")
        wall.record("open source alternative to github for git hosting")
        entries = wall.list_all()
        assert len(entries) == 2
        assert all(entry.occurrences == 1 for entry in entries)
    finally:
        wall.close()


def test_a_demand_named_briefly_is_the_same_demand(tmp_path: Path) -> None:
    wall = AnswerWall(tmp_path / "wall.sqlite3")
    try:
        wall.record("alternative to datadog for logs")
        entry = wall.record("datadog logs")
        assert entry.occurrences == 2
        assert len(wall.list_all()) == 1
    finally:
        wall.close()


def test_wall_is_sorted_by_occurrences(tmp_path: Path) -> None:
    wall = AnswerWall(tmp_path / "wall.sqlite3")
    try:
        wall.record("secret manager for teams")
        wall.record("alternative to datadog for logs")
        wall.record("alternative to datadog for logs")
        entries = wall.list_all()
        assert entries[0].occurrences == 2
        assert entries[1].occurrences == 1
    finally:
        wall.close()


def test_database_survives_a_reopen(tmp_path: Path) -> None:
    path = tmp_path / "wall.sqlite3"
    wall = AnswerWall(path)
    wall.record("alternative to datadog for logs")
    wall.close()

    reopened = AnswerWall(path)
    try:
        entries = reopened.list_all()
        assert len(entries) == 1
        assert entries[0].occurrences == 1
    finally:
        reopened.close()
