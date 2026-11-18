"""Tests of the reader of the governance sources.

The governance of a project is measured by three sources: the OpenSSF
Scorecard, the community profile of the GitHub, and the rulesets of the
repository. The tests here use a transport that answers without the
network, and check that what the panel shows is what the source said.
"""

import httpx

from rb.governance import Governance


def _governance(handler) -> Governance:
    """A reader whose transport is the one of the test."""
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return Governance(client=client)


def test_the_scorecard_answers_the_checks_of_the_repository():
    """The Scorecard brings a score and the checks behind it."""
    payload = {
        "date": "2026-11-09",
        "score": 7.4,
        "checks": [
            {"name": "Maintained", "score": 10, "reason": "30 commit(s)"},
            {"name": "Branch-Protection", "score": -1, "reason": "internal error"},
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    scorecard = _governance(handler).scorecard("grafana/grafana")

    assert scorecard is not None
    assert scorecard.score == 7.4
    assert scorecard.date == "2026-11-09"
    assert scorecard.checks[0] == ("Maintained", 10, "30 commit(s)")
    # A check that could not run is -1, not zero: the difference is
    # between "the practice does not exist" and "we could not look".
    assert scorecard.checks[1][1] == -1


def test_a_repository_the_scan_did_not_reach_is_not_a_zero():
    """A 404 means the OpenSSF did not examine the repository."""
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(404, text="")

    scorecard = _governance(handler).scorecard("anomalyco/opencode")

    assert scorecard is not None
    assert scorecard.score is None
    assert scorecard.missing
    assert calls == ["https://api.securityscorecards.dev/projects/github.com/anomalyco/opencode"]


def test_the_community_profile_lists_the_files_of_the_project():
    """The profile says which files the project keeps."""
    profile = {
        "health_percentage": 87,
        "files": {
            "readme": {"url": "..."},
            "license": {"spdx_id": "AGPL-3.0"},
            "issue_template": None,
        },
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/community/profile"):
            return httpx.Response(200, json=profile)
        if request.url.path.endswith("/rulesets"):
            return httpx.Response(
                200,
                json=[
                    {"name": "Required PRs", "enforcement": "active"},
                    {"name": "Old one", "enforcement": "disabled"},
                ],
            )
        return httpx.Response(404, json={})

    community = _governance(handler).community("grafana/grafana")

    assert community is not None
    assert community.health == 87
    assert community.license == "AGPL-3.0"
    assert community.rulesets == 2
    assert community.rulesets_active == 1
    files = dict(community.files)
    assert files["README"] is True
    assert files["Modelo de issue"] is False
