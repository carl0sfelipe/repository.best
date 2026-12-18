"""Tests of the reader of the GitHub API.

The counts of the maturity panel come from two places: the `Link` header
of a listing, and the series the API returns. The tests here use a
transport that answers without the network, and check that what the
panel shows is what the API said.
"""

import httpx

from rb.github import GitHub, _median, _month_window


def _github(handler) -> GitHub:
    """A reader whose transport is the one of the test."""
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return GitHub(client=client)


def test_the_count_comes_from_the_link_header():
    """One request per page gives the count of the listing."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={
                "link": (
                    '<https://api.github.com/repositories/1/commits?per_page=1&page=2>; rel="next", '
                    '<https://api.github.com/repositories/1/commits?per_page=1&page=22888>; rel="last"'
                )
            },
            json=[{"sha": "abc"}],
        )

    assert _github(handler).count("/repos/a/b/commits") == 22888


def test_a_listing_of_one_page_is_counted_by_its_items():
    """Without a `last` relation, the items are the count."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[{"sha": "a"}, {"sha": "b"}])

    assert _github(handler).count("/repos/a/b/contributors") == 2


def test_a_refused_request_is_no_count():
    """The panel shows no data where the API refused."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"message": "rate limit exceeded"})

    assert _github(handler).count("/repos/a/b/commits") is None


def test_the_activity_is_the_series_of_52_weeks():
    """The activity of a repository is 52 weeks of commits."""

    def handler(request: httpx.Request) -> httpx.Response:
        weeks = [{"total": index} for index in range(60)]
        return httpx.Response(200, json=weeks)

    weeks = _github(handler).commit_activity("a/b")

    assert len(weeks) == 52
    assert weeks[0] == 8
    assert weeks[-1] == 59


def test_the_merged_pull_requests_are_counted_by_month():
    """The search API answers the count of a month and the dates of the PRs."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "total_count": 2,
                "items": [
                    {
                        "created_at": "2026-10-01T10:00:00Z",
                        "closed_at": "2026-10-01T12:00:00Z",
                    },
                    {
                        "created_at": "2026-10-02T10:00:00Z",
                        "closed_at": "2026-10-03T10:00:00Z",
                    },
                ],
            },
        )

    months = _github(handler).merged_by_month("a/b", months=2)

    assert len(months) == 2
    assert months[0].count == 2
    # Two hours and twenty four hours: the median is the middle of the two.
    assert months[0].median_merge_hours == 13.0


def test_the_releases_of_the_window_are_counted_page_by_page():
    """The window of the releases is read until a page is older than it."""

    def handler(request: httpx.Request) -> httpx.Response:
        page = int(request.url.params.get("page", "1"))
        if page == 1:
            return httpx.Response(
                200,
                json=[
                    {"published_at": "2026-11-10T00:00:00Z"},
                    {"published_at": "2026-11-01T00:00:00Z"},
                ],
            )
        return httpx.Response(
            200,
            json=[{"published_at": "2020-01-01T00:00:00Z"}],
        )

    count, last = _github(handler).releases_in_window("a/b", days=365)

    assert count == 2
    assert last == "2026-11-10T00:00:00Z"


def test_the_window_of_a_month_is_the_first_and_the_last_day():
    """The month of the search is a closed range."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"total_count": 0, "items": []})

    months = _github(handler).merged_by_month("a/b", months=1)
    assert months[0].month == _month_window(
        __import__("datetime").datetime.now(__import__("datetime").timezone.utc), 0
    )[0][:7]


def test_the_median_of_an_even_list_is_the_middle():
    """The median of the merge times is the middle of the list."""
    assert _median([1.0, 3.0]) == 2.0
    assert _median([1.0, 2.0, 3.0]) == 2.0


def test_the_history_of_stars_is_read_page_by_page():
    """The star history is the series of the weeks, oldest first.

    The API answers the newest week first and walks backwards in time
    through the pages, so the reader has to put the series in order.
    """
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        page = int(request.url.params.get("page", "1"))
        calls.append(str(page))
        if page == 1:
            # A full page: the reader has to ask for the next one.
            return httpx.Response(
                200,
                json=[
                    {"week": 1794700800 - index * 604800, "total": 100 - index, "days": []}
                    for index in range(30)
                ],
            )
        return httpx.Response(
            200,
            json=[
                {"week": 1776600000, "total": 1926, "days": [299, 286, 277, 307, 304, 240, 213]},
            ],
        )

    weeks = _github(handler).star_history("a/b")

    assert calls == ["1", "2"]
    # The series is in order, from the oldest week to the newest.
    assert weeks[0][0] < weeks[-1][0]
    assert weeks[0] == ("2026-04-19", 1926)
    assert weeks[-1] == ("2026-11-15", 100)
    assert len(weeks) == 31


def test_a_refused_history_is_no_series():
    """Where the API refuses, the panel shows no history."""
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append("1")
        return httpx.Response(403, json={"message": "rate limit exceeded"})

    assert _github(handler).star_history("a/b") == []
    assert calls == ["1"]
