"""Other projects on the charts of a project, in its own page."""

import re

from tests.test_agents import ONE, THREE, TWO, site  # noqa: F401  the fixture

from rb import maturity, side_by_side


def _charts(page):
    return page[page.index('id="graficos"'):]


def test_the_stars_are_the_first_thing_after_the_title(site):  # noqa: F811
    page = site.get(f"/repos/{ONE}?lang=en").text
    assert page.index("repo-title") < page.index('id="comparar"') < page.index('id="estrelas"') < page.index("Project maturity") < page.index("<dl class=\"meta\"")
    # The projects of the same job are one touch away, and nobody is sent to another page.
    assert f'href="/repos/{ONE}?with=' in page and "data-compare-go disabled" not in page


def test_every_chart_has_a_line_for_each_project(site):  # noqa: F811
    page = _charts(site.get(f"/repos/{ONE}?with={TWO}&with={THREE}&lang=en").text)
    for chart in ("ritmo", "prs", "merge"):
        tile = page[page.index(f'id="{chart}"'):].partition("</article>")[0]
        assert [name in tile for name in (ONE, TWO, THREE)] == [True] * 3, chart
        assert len(re.findall(r'<path class="line', tile)) == 3, chart
    # A project without a history of stars is named, not drawn as zero.
    assert f"No star history: {TWO}, {THREE}." in page
    assert "7,654,321" in page and "<h2" not in page.partition("compare-many")[0]


def test_the_address_is_the_state(site):  # noqa: F811
    page = site.get(f"/repos/{ONE}?with={TWO}&with={THREE}&lang=en").text
    assert f'data-swap rel="nofollow" href="/repos/{ONE}?with={THREE}"' in page
    canonical = re.search(r'rel="canonical" href="([^"]+)"', page)[1]
    assert f"/repos/{ONE}" in canonical and "with=" not in canonical
    assert f"/repos/{ONE}?with={TWO}&amp;with={THREE}" in page


def test_a_wrong_name_is_said_and_a_repeated_one_counts_once(site):  # noqa: F811
    page = site.get(f"/repos/{ONE}?with=no/<b>body&with={TWO}&with={TWO.lower()}&with={ONE}&lang=en").text
    assert "The catalog does not have no/&lt;b&gt;body" in page and "<b>body" not in page
    assert page.count('class="drop"') == 1


def test_no_more_than_the_colors_there_are(site, monkeypatch):  # noqa: F811
    monkeypatch.setattr(side_by_side, "MOST", 1)
    page = site.get(f"/repos/{ONE}?with={TWO}&with={THREE}&lang=en").text
    assert page.count('class="drop"') == 1 and 'class="offer"' not in page and "data-pick" not in page.partition("<script")[0]


def test_the_weeks_of_two_projects_fall_on_the_same_day():
    # GitHub starts the week of a project on Saturday, Sunday or Monday.
    assert {side_by_side._sunday(day) for day in ("2026-12-19", "2026-12-20", "2026-12-21")} == {"2026-12-20"}
    panel = {"stars_curve": {"measured": True, "points": maturity.star_curve([("2026-12-05", 3), ("2026-12-12", 4), ("2026-12-19", 1)])}}
    assert [one[0] for one in side_by_side._star_weeks(panel)] == ["2026-12-06", "2026-12-13"]
    assert side_by_side._months([("2026-11-29", 5), ("2026-12-06", 7), ("2026-12-13", 9)], True) == [("2026-11", 5), ("2026-12", 16)]
    assert side_by_side._months([("2026-12-06", 7), ("2026-12-13", 9)], False) == [("2026-12", 9)]


def test_the_comparison_of_many_has_every_chart(site):  # noqa: F811
    page = site.get(f"/compare?a={ONE}&b={TWO}&c={THREE}&lang=en").text
    assert all(f'id="{chart}"' in page for chart in ("ritmo", "prs", "merge", "pessoas"))
