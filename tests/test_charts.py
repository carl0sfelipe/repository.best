"""The time charts: dates on one axis, values on the other, oldest on the left."""

import html
import json
import re

from rb import charts


def _data(chart: str) -> dict:
    return json.loads(html.unescape(re.search(r'data-tc="([^"]*)"', chart).group(1)))


def test_the_values_of_an_axis_are_round():
    assert charts.nice_ticks(0, 87) == [0, 25, 50, 75, 100]
    assert charts.nice_ticks(0, 6.1) == [0, 2, 4, 6, 8]
    ticks = charts.nice_ticks(68300, 78007)
    assert ticks[0] <= 68300 and ticks[-1] >= 78007


def test_time_runs_from_left_to_right_whatever_the_order_of_the_data():
    chart = charts.time_chart(
        [{"name": "PRs", "points": [("2026-11", 3), ("2026-09", 1), ("2026-10", 2)]}],
        label="PRs", kind="bar", period="month",
    )
    rows = _data(chart)["rows"]
    assert [row[1] for row in rows] == ["09/2026", "10/2026", "11/2026"]
    assert rows[0][0] < rows[1][0] < rows[2][0]


def test_every_chart_has_dates_values_and_a_table():
    weeks = charts.week_starts("2026-11-18T10:00:00Z", 52)
    chart = charts.time_chart(
        [{"name": "Commits", "points": [(week, 5) for week in weeks]}],
        label="Commits", kind="bar", running=True,
    )
    axis = chart.split('class="tc-x"')[1]
    assert "dez<br>2025" in axis and "jan<br>2026" in axis
    assert chart.count("<b>") >= 3
    assert chart.count("<tr>") == 53
    assert _data(chart)["rows"][-1][3] == "em andamento"


def test_a_week_starts_on_a_sunday():
    assert charts.week_starts("2026-11-18T10:00:00Z", 2) == ["2026-11-08", "2026-11-15"]
    assert charts.week_starts("2026-11-15T00:00:00Z", 1) == ["2026-11-15"]


def test_a_month_without_a_median_is_a_gap_and_not_a_zero():
    chart = charts.time_chart(
        [{"name": "m", "points": [("2026-08", 1.0), ("2026-09", None), ("2026-10", 2.0)]}],
        label="m", period="month",
    )
    assert _data(chart)["rows"][1][2] == ["n/d"]
    assert chart.count('class="line s1"') == 2


def test_a_name_from_outside_is_text_and_never_markup():
    chart = charts.time_chart(
        [{"name": "<img src=x>", "points": [("2026-09", 1), ("2026-10", 2)]}] * 2,
        label='"><script>', period="month",
    )
    assert "<img" not in chart and "<script>" not in chart
