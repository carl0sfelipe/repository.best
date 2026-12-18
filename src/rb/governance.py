"""The governance of a project: how it is run, not how fast it moves.

The maturity panel of `rb.maturity` measures the activity of a project:
commits, pull requests, stars. This module measures the other half —
whether the project is run like a project that will still be there in
three years. It reads three sources, all of them free and none of them
needing a key of their own:

- **OpenSSF Scorecard** (`api.securityscorecards.dev`): a weekly scan
  that answers fourteen questions about the hygiene of the repository —
  branch protection, code review, signed releases, pinned dependencies,
  fuzzing, and so on. Each answer is a number from 0 to 10, and `-1`
  means the check could not run, which is not the same as a zero.
- **The community profile of the GitHub** (`/community/profile`): the
  files a project has — README, contributing guide, code of conduct,
  licence, issue and pull request templates — and the percentage of
  health the GitHub gives them.
- **The rulesets of the repository** (`/rulesets`): the rules the
  project set on itself to protect the default branch.

Nothing here is a score invented by the directory. Every number is
returned by the source, and the panel names the source of each one.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

# The service that ships the Scorecard results.
SCORECARD_ROOT = "https://api.securityscorecards.dev"

# The name of each check, in the language of the page. The name the
# source uses stays in the data; this is the name the reader reads.
CHECK_NAMES: dict[str, str] = {
    "Maintained": "Mantido",
    "Code-Review": "Revisão de código",
    "Dangerous-Workflow": "Workflow perigoso",
    "CII-Best-Practices": "Boas práticas do CII",
    "License": "Licença",
    "Token-Permissions": "Permissões de token",
    "Branch-Protection": "Proteção do branch",
    "Security-Policy": "Política de segurança",
    "Signed-Releases": "Releases assinadas",
    "Binary-Artifacts": "Artefatos binários",
    "Packaging": "Empacotamento",
    "Fuzzing": "Fuzzing",
    "SAST": "Análise estática",
    "Pinned-Dependencies": "Dependências fixadas",
}

# The files of the community profile, and the name each one gets here.
COMMUNITY_FILES: tuple[tuple[str, str], ...] = (
    ("readme", "README"),
    ("contributing", "Guia de contribuição"),
    ("code_of_conduct", "Código de conduta"),
    ("license", "Licença"),
    ("issue_template", "Modelo de issue"),
    ("pull_request_template", "Modelo de pull request"),
)


@dataclass(frozen=True)
class Scorecard:
    """The OpenSSF Scorecard of one repository."""

    full_name: str
    date: str = ""
    score: float | None = None
    checks: tuple[tuple[str, int, str], ...] = ()
    # The reason why the source has no answer for this repository.
    missing: str = ""

    def to_payload(self) -> str:
        """The record as the JSON the store keeps."""
        import json

        return json.dumps(
            {
                "full_name": self.full_name,
                "date": self.date,
                "score": self.score,
                "checks": [list(item) for item in self.checks],
                "missing": self.missing,
            },
            ensure_ascii=False,
        )

    @classmethod
    def from_payload(cls, payload: str) -> "Scorecard | None":
        """A record from the JSON the store keeps."""
        import json

        try:
            data = json.loads(payload)
        except ValueError:
            return None
        if not isinstance(data, dict):
            return None
        checks = []
        for item in data.get("checks") or []:
            if isinstance(item, (list, tuple)) and len(item) >= 3:
                checks.append((str(item[0]), int(item[1]), str(item[2])))
        return cls(
            full_name=str(data.get("full_name") or ""),
            date=str(data.get("date") or ""),
            score=data.get("score"),
            checks=tuple(checks),
            missing=str(data.get("missing") or ""),
        )


@dataclass(frozen=True)
class Community:
    """The community profile of one repository."""

    full_name: str
    health: int | None = None
    files: tuple[tuple[str, bool], ...] = ()
    license: str = ""
    rulesets: int = 0
    rulesets_active: int = 0

    def to_payload(self) -> str:
        """The record as the JSON the store keeps."""
        import json

        return json.dumps(
            {
                "full_name": self.full_name,
                "health": self.health,
                "files": [list(item) for item in self.files],
                "license": self.license,
                "rulesets": self.rulesets,
                "rulesets_active": self.rulesets_active,
            },
            ensure_ascii=False,
        )

    @classmethod
    def from_payload(cls, payload: str) -> "Community | None":
        """A record from the JSON the store keeps."""
        import json

        try:
            data = json.loads(payload)
        except ValueError:
            return None
        if not isinstance(data, dict):
            return None
        files = []
        for item in data.get("files") or []:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                files.append((str(item[0]), bool(item[1])))
        return cls(
            full_name=str(data.get("full_name") or ""),
            health=data.get("health"),
            files=tuple(files),
            license=str(data.get("license") or ""),
            rulesets=int(data.get("rulesets") or 0),
            rulesets_active=int(data.get("rulesets_active") or 0),
        )


class Governance:
    """A reader of the governance sources, with the token of the GitHub.

    The Scorecard asks for no key at all. The community profile and the
    rulesets come from the GitHub, so they use the same token as the rest
    of the collection.
    """

    def __init__(
        self,
        token: str | None = None,
        client: httpx.Client | None = None,
        timeout: float = 30.0,
    ) -> None:
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "repository-best-maturity",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self._client = client or httpx.Client(headers=headers, timeout=timeout)
        self._owns_client = client is None

    def close(self) -> None:
        """Close the HTTP client, when this object owns it."""
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "Governance":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def scorecard(self, full_name: str) -> Scorecard | None:
        """The Scorecard of one repository.

        A repository the scan has not reached answers 404: that is not a
        zero, it is the absence of an answer, and the record says so.
        """
        try:
            response = self._client.get(
                f"{SCORECARD_ROOT}/projects/github.com/{full_name}"
            )
        except httpx.HTTPError:
            return None
        if response.status_code == 404:
            return Scorecard(full_name=full_name, missing="o OpenSSF ainda não examinou este repositório")
        if response.status_code != 200:
            return None
        try:
            payload = response.json()
        except ValueError:
            return None
        if not isinstance(payload, dict):
            return None
        checks: list[tuple[str, int, str]] = []
        for check in payload.get("checks") or []:
            if not isinstance(check, dict):
                continue
            name = str(check.get("name") or "")
            try:
                score = int(check.get("score"))
            except (TypeError, ValueError):
                continue
            reason = str(check.get("reason") or "")
            checks.append((name, score, reason))
        score_value = payload.get("score")
        return Scorecard(
            full_name=full_name,
            date=str(payload.get("date") or ""),
            score=float(score_value) if isinstance(score_value, (int, float)) else None,
            checks=tuple(checks),
        )

    def community(self, full_name: str) -> Community | None:
        """The community profile of one repository."""
        profile = self._github_json(f"/repos/{full_name}/community/profile")
        if not isinstance(profile, dict):
            return None
        raw_files = profile.get("files") or {}
        files = [
            (label, bool(raw_files.get(key)))
            for key, label in COMMUNITY_FILES
        ]
        health = profile.get("health_percentage")
        licence = ""
        licence_field = raw_files.get("license")
        if isinstance(licence_field, dict):
            licence = str(licence_field.get("spdx_id") or licence_field.get("name") or "")

        rules = self._github_json(f"/repos/{full_name}/rulesets")
        rulesets = len(rules) if isinstance(rules, list) else 0
        active = (
            sum(1 for item in rules if isinstance(item, dict) and item.get("enforcement") == "active")
            if isinstance(rules, list)
            else 0
        )

        return Community(
            full_name=full_name,
            health=int(health) if isinstance(health, (int, float)) else None,
            files=tuple(files),
            license=licence,
            rulesets=rulesets,
            rulesets_active=active,
        )

    def _github_json(self, path: str) -> Any:
        """One GET on the GitHub, parsed as JSON."""
        try:
            response = self._client.get(f"https://api.github.com{path}")
        except httpx.HTTPError:
            return None
        if response.status_code != 200:
            return None
        try:
            return response.json()
        except ValueError:
            return None
