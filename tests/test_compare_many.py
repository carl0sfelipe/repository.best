"""The comparison of three to five projects."""

import dataclasses

import pytest

from rb import maturity


def _one(**numbers):
    """A project with only the numbers a test talks about."""
    empty = {}
    for field in dataclasses.fields(maturity.Maturity):
        if field.default is dataclasses.MISSING and field.default_factory is dataclasses.MISSING:
            kind = str(field.type)
            empty[field.name] = "" if kind.startswith("str") else () if "uple" in kind or "equence" in kind else None if "None" in kind else 0
    return maturity.Maturity(**(empty | numbers))


def test_each_row_has_its_leader_and_a_closed_door_leads_nothing():
    several = [_one(stars=5, prs_open=0, prs_closed=0), _one(stars=9, prs_open=7, prs_closed=3), _one(stars=9, prs_open=2, prs_closed=1)]
    rows = {row["label"]: row for row in maturity.comparison_of([(one, (), None) for one in several])}
    assert rows["Estrelas"]["cells"] == ["5", "9", "9"] and rows["Estrelas"]["leaders"] == {1, 2}
    # Fewer open pull requests is better, but not when the project takes none.
    assert rows["PRs abertos"]["cells"][0] == "n/d" and rows["PRs abertos"]["leaders"] == {2}
    assert rows["Forks"]["leaders"] == set()


def test_the_address_accepts_five_projects():
    from rb.templates import compare_path

    assert compare_path(["a/b", "c/d", "e/f"]) == "/compare?a=a%2Fb&b=c%2Fd&c=e%2Ff"


class _GitHub:
    """GitHub, as it answers when all is well."""

    def __init__(self, meta, weeks):
        self.meta, self.weeks = meta, weeks

    def repo(self, name):
        return self.meta

    def commit_activity(self, name):
        return self.weeks.pop(0)

    def __getattr__(self, name):
        return lambda *a, **k: (0, "") if name == "releases_in_window" else [] if name not in ("overview", "count") else None


def test_a_refusal_of_github_is_not_a_project_with_zero_stars(tmp_path):
    store = maturity.MaturityStore(tmp_path / "m.sqlite3")
    for refusal in (None, {}, {"message": "rate limit"}):
        with pytest.raises(LookupError):
            maturity.build(_GitHub(refusal, [[]]), "a/b", store)
    # The first call only starts the count of the weeks; the second reads it.
    record = maturity.build(_GitHub({"created_at": "2026-01-01T00:00:00Z", "stargazers_count": 7}, [[], [1, 2]]), "a/b", store)
    assert record.stars == 7 and record.commits_weeks == (1, 2)
