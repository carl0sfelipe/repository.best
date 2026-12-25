"""Tests of the maturity of a repository.

The panel shows the numbers a person weighs before adopting a tool. The
rules tested here are the ones that decide what the panel says: the
trend of a figure, the state of a project, and the fact that a month in
progress is not compared with a month that finished.
"""

from datetime import datetime, timedelta, timezone

from rb.maturity import (
    Maturity,
    MaturityStore,
    signals_of,
    state_of,
    view_model,
)


def _maturity(**overrides) -> Maturity:
    """A record of a repository, with the fields of the test."""
    now = datetime.now(timezone.utc)
    fields = {
        "full_name": "someone/something",
        "collected_at": now.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "stars": 1000,
        "forks": 100,
        "watchers": 20,
        "open_issues": 5,
        "created_at": (now - timedelta(days=365)).isoformat().replace("+00:00", "Z"),
        "pushed_at": (now - timedelta(days=2)).isoformat().replace("+00:00", "Z"),
        "commits_total": 1000,
        "commits_weeks": tuple([10] * 52),
        "prs_open": 5,
        "prs_closed": 200,
        "merged_months": (
            ("2026-11", 10, 2.0),
            ("2026-10", 12, 3.0),
            ("2026-09", 8, 4.0),
        ),
        "contributors_total": 20,
        "top_contributor": "alice",
        "top_contributor_share": 0.25,
        "releases_total": 30,
        "releases_12m": 4,
        "last_release_at": now.isoformat().replace("+00:00", "Z"),
    }
    fields.update(overrides)
    return Maturity(**fields)  # type: ignore[arg-type]


def test_the_store_keeps_the_record_and_the_history(tmp_path):
    """The record and the history of the stars are two tables."""
    store = MaturityStore(tmp_path / "maturity.sqlite3")
    store.save(_maturity())
    store.add_star_snapshot("someone/something", "2026-11-01T00:00:00Z", 900)
    store.add_star_snapshot("someone/something", "2026-11-18T00:00:00Z", 1000)

    assert store.get("someone/something").stars == 1000
    assert store.get("nobody/nothing") is None
    assert store.star_history("someone/something") == [
        ("2026-11-01T00:00:00Z", 900),
        ("2026-11-18T00:00:00Z", 1000),
    ]
    # The same instant is recorded once: a second collection of the same
    # day does not add a point to the curve.
    store.add_star_snapshot("someone/something", "2026-11-18T00:00:00Z", 1000)
    assert len(store.star_history("someone/something")) == 2


def test_the_record_survives_the_round_trip(tmp_path):
    """What goes into the store comes back the same."""
    store = MaturityStore(tmp_path / "maturity.sqlite3")
    original = _maturity()
    store.save(original)

    recovered = store.get(original.full_name)

    assert recovered is not None
    assert recovered.commits_weeks == original.commits_weeks
    assert recovered.merged_months == original.merged_months
    assert recovered.top_contributor_share == original.top_contributor_share


def test_the_trend_of_the_commits_compares_two_periods():
    """The signal of the commits compares four weeks with the four before."""
    # The last week is in progress, so it is out of the comparison.
    weeks = [1] * 47 + [10] * 4 + [3]
    signals = signals_of(_maturity(commits_weeks=tuple(weeks)))
    commits = next(s for s in signals if s.label == "Commits nas últimas 4 semanas completas")

    assert commits.value == "40"
    assert "as 4 semanas anteriores: 4" in commits.detail
    assert commits.trend == 1


def test_the_month_in_progress_is_not_compared():
    """The month that has not finished is left out of the comparison."""
    signals = signals_of(_maturity())
    merged = next(s for s in signals if s.label == "PRs mesclados")

    # The month in progress is 2026-11, with 10 merges; the comparison
    # is between 2026-10 (12) and 2026-09 (8).
    assert merged.value == "12"
    assert "em 10/2026" in merged.detail
    assert merged.trend == 1


def test_the_state_follows_the_rules():
    """The state is one of the sentences the rules say."""
    now = datetime.now(timezone.utc)

    alive = state_of(_maturity(pushed_at=now.isoformat()))
    assert alive[0] == "com atividade"

    stale = state_of(
        _maturity(pushed_at=(now - timedelta(days=500)).isoformat())
    )
    assert stale[0] == "abandonado"
    assert "500" in stale[1]

    slow = state_of(
        _maturity(pushed_at=(now - timedelta(days=200)).isoformat())
    )
    assert slow[0] == "movimento baixo"

    without_release = state_of(_maturity(releases_12m=0))
    assert without_release[0] == "sem release recente"


def test_the_panel_has_no_score_and_says_where_the_numbers_came_from():
    """The view model carries the numbers and their source, not a score."""
    panel = view_model(_maturity(), [("2026-11-01T00:00:00Z", 900)])

    assert panel["state"]["label"] == "com atividade"
    assert panel["collected_label"]
    assert all("source" in signal for signal in panel["signals"])
    assert all("value" in signal for signal in panel["signals"])
    # No composite score anywhere.
    assert not any("score" in key for key in panel)
    assert panel["facts"], "the panel shows the numbers of the project"
    assert panel["activity"]["weeks"], "the panel shows the weeks of commits"
    assert panel["merged"], "the panel shows the months of merged pull requests"


def test_the_star_curve_says_where_the_points_come_from():
    """With one point there is no curve, and the page says why."""
    one = view_model(_maturity(), [])
    assert one["stars_curve"]["points"], "the current count is a point"
    assert "GitHub não expõe" in one["stars_curve"]["note"]

    two = view_model(_maturity(), [("2026-11-01T00:00:00Z", 900)])
    assert len(two["stars_curve"]["points"]) == 1
    assert two["stars_curve"]["points"][0]["stars"] == 900


def test_what_was_not_measured_never_wins_the_comparison():
    """A project without medians or scan has no number, and no green cell."""
    from rb.maturity import comparison

    measured = _maturity()
    unknown = _maturity(merged_months=(), top_contributor_share=None)
    rows = {row["label"]: row for row in comparison(measured, unknown, (), (), None, None)}

    for label in ("Governança (OpenSSF)", "Concentração do maior contribuidor", "Fila de PRs, em dias"):
        assert rows[label]["b"] == "n/d"
        assert rows[label]["leader"] == ""


def test_the_week_in_progress_never_looks_like_a_fall():
    """Six equal weeks and a Monday: the pace did not change."""
    from rb.maturity import insights_of

    maturity = _maturity()
    text = insights_of(maturity, [50] * 51 + [2], [], [])["activity"]
    assert "quase o mesmo" in text
