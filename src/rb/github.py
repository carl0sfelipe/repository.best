"""The GitHub REST API, read for the maturity panel of the repository page.

Every number of the panel comes from here. This module never computes a
score of its own and never invents a figure: it reads counts, lists and
instants, and hands them over exactly as the API returned them.

Two techniques do most of the work:

- **Counting without listing.** The API answers `per_page=1` and puts the
  total in the `Link` header (`rel="last"` is the last page number, which
  is the number of items). One request gives the count of commits, of pull
  requests, of contributors or of releases.
- **The weekly activity.** `stats/commit_activity` returns 52 weeks of
  commit counts in a single request. That is the series behind the
  activity chart.

The search API, used for the pull requests merged in each month, has its
own rate limit (30 requests per minute). The collector paces itself
accordingly.
"""

import json
import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

import httpx

API_ROOT = "https://api.github.com"

# The header the API uses to tell the last page of a listing.
_LINK_LAST = re.compile(r'<[^>]*[?&]page=(\d+)>;\s*rel="last"')

# The window of the activity series: 52 weeks.
ACTIVITY_WEEKS = 52

# How many pull requests one search answer holds. A month with more merged
# pull requests than this is measured on a sample, and the page says so.
SEARCH_PAGE = 100


@dataclass(frozen=True)
class MergedMonth:
    """The pull requests merged in one month."""

    month: str
    count: int
    median_merge_hours: float | None


class GitHub:
    """A reader of the public GitHub API, with a token.

    The token raises the rate limit from 60 requests per hour to 5000.
    Without it the module still works, but a catalog of 51 repositories
    does not fit in one hour.
    """

    def __init__(
        self,
        token: str | None = None,
        client: httpx.Client | None = None,
        timeout: float = 30.0,
        pause: float = 2.2,
    ) -> None:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "repository-best-maturity",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self._client = client or httpx.Client(headers=headers, timeout=timeout)
        self._owns_client = client is None
        # The pause between the calls of the search API, the one with the
        # tight limit: 30 requests per minute.
        self._pause = pause

    def close(self) -> None:
        """Close the HTTP client, when this object owns it."""
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "GitHub":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- the primitives -------------------------------------------------

    def _get(self, path: str, params: dict[str, Any] | None = None) -> httpx.Response | None:
        """One GET. None when the API refused or the network failed."""
        try:
            response = self._client.get(f"{API_ROOT}{path}", params=params or {})
        except httpx.HTTPError:
            return None
        return response

    def _json(self, path: str, params: dict[str, Any] | None = None) -> Any:
        """One GET, parsed as JSON. None when the API refused."""
        response = self._get(path, params)
        if response is None or response.status_code != 200:
            return None
        try:
            return response.json()
        except ValueError:
            return None

    def count(self, path: str, params: dict[str, Any] | None = None) -> int | None:
        """How many items a listing holds, counted in a single request.

        The API answers one item per page and says how many pages there
        are in the `Link` header. The last page number is the count.
        """
        query = {"per_page": 1}
        query.update(params or {})
        response = self._get(path, query)
        if response is None or response.status_code != 200:
            return None
        link = response.headers.get("link") or ""
        found = _LINK_LAST.search(link)
        if not found:
            # A listing with a single page has no `last` relation: the
            # number of items is the number of items returned.
            try:
                payload = response.json()
            except ValueError:
                return None
            return len(payload) if isinstance(payload, list) else None
        return int(found.group(1))

    # -- the reads the panel needs --------------------------------------

    def repo(self, full_name: str) -> dict[str, Any] | None:
        """The metadata of one repository."""
        payload = self._json(f"/repos/{full_name}")
        return payload if isinstance(payload, dict) else None

    def commit_activity(self, full_name: str) -> list[int]:
        """The commits of each of the last 52 weeks, oldest first."""
        payload = self._json(f"/repos/{full_name}/stats/commit_activity")
        if not isinstance(payload, list):
            return []
        weeks: list[int] = []
        for week in payload:
            if isinstance(week, dict):
                weeks.append(int(week.get("total") or 0))
        return weeks[-ACTIVITY_WEEKS:]

    def contributors(self, full_name: str, limit: int = 100) -> list[tuple[str, int]]:
        """The contributors of the repository, with their commit counts.

        The list comes sorted by commits, so the first entry is the person
        who committed the most. That is what the concentration of the
        project is measured from.
        """
        payload = self._json(
            f"/repos/{full_name}/contributors", {"per_page": limit, "anon": "false"}
        )
        if not isinstance(payload, list):
            return []
        people: list[tuple[str, int]] = []
        for person in payload:
            if isinstance(person, dict):
                people.append(
                    (str(person.get("login") or "?"), int(person.get("contributions") or 0))
                )
        return people

    def releases(self, full_name: str, limit: int = 100) -> list[dict[str, Any]]:
        """The releases of the repository, newest first."""
        payload = self._json(
            f"/repos/{full_name}/releases", {"per_page": min(limit, 100)}
        )
        if not isinstance(payload, list):
            return []
        return [item for item in payload if isinstance(item, dict)]

    def releases_in_window(
        self, full_name: str, days: int = 365, max_pages: int = 12
    ) -> tuple[int, str]:
        """How many releases came out in the last days, and when the last one did.

        The listing is paginated and the window is not: the pages are
        read until one of them holds a release older than the window.
        """
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        count = 0
        last = ""
        for page in range(1, max_pages + 1):
            payload = self._json(
                f"/repos/{full_name}/releases", {"per_page": 100, "page": page}
            )
            if not isinstance(payload, list) or not payload:
                break
            oldest = ""
            for release in payload:
                published = str(release.get("published_at") or "")
                if not published:
                    continue
                if not last:
                    last = published
                if published < oldest or not oldest:
                    oldest = published
                moment = _parse_instant(published)
                if moment is not None and moment >= cutoff:
                    count += 1
            moment = _parse_instant(oldest)
            if moment is not None and moment < cutoff:
                break
        return count, last

    def star_history(self, full_name: str, max_pages: int = 100) -> list[tuple[str, int]]:
        """The stars of each week of the life of the repository, oldest first.

        The endpoint is `stargazers/history`: the API groups the stars by
        calendar week and tells how many came on each day of the week. The
        weeks arrive newest first and the pages walk backwards in time, so
        the pages are read to the end and the series is put in order.

        This is the same source the star-history.com site reads to draw
        its curve. The site itself publishes no data of its own: its
        charts come from here.
        """
        weeks: list[tuple[str, int]] = []
        for page in range(1, max_pages + 1):
            payload = self._json(
                f"/repos/{full_name}/stargazers/history",
                {"per_page": 30, "page": page},
            )
            if not isinstance(payload, list) or not payload:
                break
            for week in payload:
                if not isinstance(week, dict):
                    continue
                moment = datetime.fromtimestamp(
                    int(week.get("week") or 0), tz=timezone.utc
                )
                weeks.append(
                    (moment.date().isoformat(), int(week.get("total") or 0))
                )
            if len(payload) < 30:
                break
            # A short pause between the pages: this endpoint is a core
            # one, and a burst of requests invites the secondary limit.
            time.sleep(0.12)
        weeks.sort(key=lambda item: item[0])
        return weeks

    def merged_by_month(self, full_name: str, months: int = 12) -> list[MergedMonth]:
        """How many pull requests were merged in each of the last months.

        The search is the only thing that counts by date. All the months are
        asked in one GraphQL request. When GitHub does not answer it, there
        is one request per month: the collector paces them, because that
        endpoint allows 30 requests per minute.
        """
        together = self._merged_together(full_name, months)
        if together is not None:
            return together
        result: list[MergedMonth] = []
        now = datetime.now(timezone.utc)
        for offset in range(months):
            if offset:
                pace(self._pause)
            first, last = _month_window(now, offset)
            query = (
                f"repo:{full_name} is:pr is:merged merged:{first}..{last}"
            )
            payload = self._json(
                "/search/issues",
                {"q": query, "per_page": SEARCH_PAGE, "sort": "created", "order": "desc"},
            )
            if not isinstance(payload, dict):
                continue
            count = int(payload.get("total_count") or 0)
            items = payload.get("items") or []
            durations = _merge_durations(items)
            result.append(
                MergedMonth(
                    month=first[:7],
                    count=count,
                    median_merge_hours=(
                        _median(durations) if durations else None
                    ),
                )
            )
        return result

    def overview(self, full_name: str) -> dict[str, Any] | None:
        """The counts of a repository in a single request, or None.

        They are the ones `count` and `releases_in_window` read one by one.
        The releases are left out when the last year has more than a page.
        """
        owner, _, name = full_name.partition("/")
        asked = f"""query {{ repository(owner: {json.dumps(owner)}, name: {json.dumps(name)}) {{
          defaultBranchRef {{ target {{ ... on Commit {{ history {{ totalCount }} }} }} }}
          open: pullRequests(states: OPEN) {{ totalCount }} closed: pullRequests(states: [CLOSED, MERGED]) {{ totalCount }}
          releases(first: 100, orderBy: {{field: CREATED_AT, direction: DESC}}) {{ totalCount nodes {{ publishedAt }} }} }} }}"""
        try:
            response = self._client.post(f"{API_ROOT}/graphql", json={"query": asked}, timeout=60.0)
            payload = response.json() if response.status_code == 200 else {}
            found = payload["data"]["repository"]
            facts = {
                "commits": found["defaultBranchRef"]["target"]["history"]["totalCount"],
                "prs_open": found["open"]["totalCount"],
                "prs_closed": found["closed"]["totalCount"],
                "releases": found["releases"]["totalCount"],
            }
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
            return None
        dates = [node["publishedAt"] for node in found["releases"]["nodes"] if node.get("publishedAt")]
        cutoff = datetime.now(timezone.utc) - timedelta(days=365)
        recent = [date for date in dates if (_parse_instant(date) or cutoff) >= cutoff and _parse_instant(date)]
        if len(found["releases"]["nodes"]) < 100 or len(recent) < len(dates):
            facts["window"] = (len(recent), dates[0] if dates else "")
        return facts

    def _merged_together(self, full_name: str, months: int) -> list[MergedMonth] | None:
        """The months of `merged_by_month` in a single request, or None."""
        now = datetime.now(timezone.utc)
        windows = [_month_window(now, offset) for offset in range(months)]
        asked = " ".join(
            f"m{index}: search(type: ISSUE, first: {SEARCH_PAGE}, query: "
            + json.dumps(f"repo:{full_name} is:pr is:merged merged:{first}..{last} sort:created-desc")
            + ") { issueCount nodes { ... on PullRequest { createdAt closedAt } } }"
            for index, (first, last) in enumerate(windows)
        )
        try:
            response = self._client.post(f"{API_ROOT}/graphql", json={"query": f"query {{ {asked} }}"}, timeout=60.0)
            payload = response.json() if response.status_code == 200 else {}
        except (httpx.HTTPError, ValueError, AttributeError):
            return None
        data = payload.get("data") or {}
        # Half an answer would draw a month without pull requests.
        if payload.get("errors") or any(not data.get(f"m{index}") for index in range(months)):
            return None
        result = []
        for index, (first, _) in enumerate(windows):
            found = data[f"m{index}"]
            durations = _merge_durations(
                {"created_at": node.get("createdAt"), "closed_at": node.get("closedAt")} for node in found["nodes"] if node)
            result.append(MergedMonth(
                month=first[:7], count=int(found["issueCount"]), median_merge_hours=_median(durations) if durations else None))
        return result

    def rate_limit_remaining(self) -> int | None:
        """How many core requests are left in the current hour."""
        response = self._get("/rate_limit")
        if response is None or response.status_code != 200:
            return None
        try:
            payload = response.json()
        except ValueError:
            return None
        try:
            return int(payload["resources"]["core"]["remaining"])
        except (KeyError, TypeError, ValueError):
            return None


def _month_window(now: datetime, offset: int) -> tuple[str, str]:
    """The first and the last day of the month, `offset` months back."""
    year = now.year
    month = now.month - offset
    while month <= 0:
        month += 12
        year -= 1
    if month == 12:
        next_year, next_month = year + 1, 1
    else:
        next_year, next_month = year, month + 1
    first = f"{year:04d}-{month:02d}-01"
    last = f"{next_year:04d}-{next_month:02d}-01"
    return first, last


def _merge_durations(items: Iterable[Any]) -> list[float]:
    """How long each merged pull request waited, in hours."""
    durations: list[float] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        created = _parse_instant(item.get("created_at"))
        closed = _parse_instant(item.get("closed_at"))
        if created is None or closed is None:
            continue
        hours = (closed - created).total_seconds() / 3600.0
        if hours >= 0:
            durations.append(hours)
    return durations


def _parse_instant(value: object) -> datetime | None:
    """An ISO instant as a datetime, or None."""
    text = str(value or "")
    if not text:
        return None
    try:
        moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment


def _median(values: list[float]) -> float:
    """The middle of a list of numbers."""
    if not values:
        raise ValueError("the median of an empty list is not defined")
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2 == 1:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2.0


def pace(seconds: float) -> None:
    """Wait, so that the rate limit is not exceeded."""
    if seconds > 0:
        time.sleep(seconds)


def days_since(instant: str | None, today: datetime | None = None) -> int | None:
    """How many days ago an ISO instant was."""
    moment = _parse_instant(instant)
    if moment is None:
        return None
    now = today or datetime.now(timezone.utc)
    return max(0, (now - moment).days)


def months_between(start: str | None, end: str | None = None) -> float | None:
    """How many months separate two ISO instants."""
    first = _parse_instant(start)
    if first is None:
        return None
    last = _parse_instant(end) or datetime.now(timezone.utc)
    days = (last - first).days
    return max(days / 30.44, 0.0)


def weeks_ago(count: int) -> datetime:
    """The instant of `count` weeks ago."""
    return datetime.now(timezone.utc) - timedelta(weeks=count)
