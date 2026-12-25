"""The maturity of a repository: the numbers a person weighs before
adopting a tool.

The panel answers one question: *is this project mature enough to bet on?*
To answer it with evidence, it shows what the GitHub API says about the
project's life: how many commits it has, whether the last months were
busy, how concentrated the work is on one person, how long a pull
request waits to be merged, how many releases came out in the last year.

Two rules hold everywhere in this module:

1. **No invented score.** There is no "maturity: 8.2/10". The panel shows
   the measured numbers and the comparisons between two periods, each one
   with the period it compares.
2. **No number without its source.** Every figure in the panel comes from
   a field of the GitHub API, read by `rb.github` and cached by
   `bin/fetch-maturity.py`. The page reads the cache; it never calls the
   API while answering a request, and it never estimates.

The store keeps one row per repository and, beside it, the history of the
star count: the GitHub API does not expose when each star was given, so
the directory records the count on every collection, and the curve grows
from the first collection onwards.
"""

from __future__ import annotations

import json
import os
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from . import charts, numbers
from .github import SEARCH_PAGE
from .i18n import t

# The file that holds the cached maturity of the catalog.
DEFAULT_DB = Path(__file__).resolve().parents[2] / "data" / "maturity.sqlite3"

# How many weeks the activity chart shows.
ACTIVITY_WEEKS = 52

# How many weeks the activity comparison uses: the last four weeks against
# the four weeks before them.
TREND_WEEKS = 4

# The part of the commits of the top contributor, in percent. From ONE_PERSON
# on, the project stops when that person stops; from STRONG_LEAD on, there is
# one main maintainer and others who do real work.
ONE_PERSON, STRONG_LEAD = 75, 45

# How many months the merged pull request chart shows.
MERGED_MONTHS = 12


def default_db_path() -> Path:
    """Where the cache of the maturity lives.

    The environment variable exists so that a test, or a second
    collection, can work on another file without touching the real one.
    """
    override = os.environ.get("RB_MATURITY_DB")
    return Path(override) if override else DEFAULT_DB


@dataclass(frozen=True)
class Maturity:
    """The measured maturity of one repository, as the API returned it."""

    full_name: str
    collected_at: str
    stars: int = 0
    forks: int = 0
    watchers: int = 0
    open_issues: int = 0
    created_at: str = ""
    pushed_at: str = ""
    commits_total: int | None = None
    commits_weeks: tuple[int, ...] = ()
    prs_open: int | None = None
    prs_closed: int | None = None
    merged_months: tuple[tuple[str, int, float | None], ...] = ()
    contributors_total: int | None = None
    top_contributor: str = ""
    top_contributor_share: float | None = None
    releases_total: int | None = None
    releases_12m: int | None = None
    last_release_at: str = ""

    def to_payload(self) -> str:
        """The record as the JSON the store keeps."""
        return json.dumps(
            {
                "full_name": self.full_name,
                "collected_at": self.collected_at,
                "stars": self.stars,
                "forks": self.forks,
                "watchers": self.watchers,
                "open_issues": self.open_issues,
                "created_at": self.created_at,
                "pushed_at": self.pushed_at,
                "commits_total": self.commits_total,
                "commits_weeks": list(self.commits_weeks),
                "prs_open": self.prs_open,
                "prs_closed": self.prs_closed,
                "merged_months": [list(item) for item in self.merged_months],
                "contributors_total": self.contributors_total,
                "top_contributor": self.top_contributor,
                "top_contributor_share": self.top_contributor_share,
                "releases_total": self.releases_total,
                "releases_12m": self.releases_12m,
                "last_release_at": self.last_release_at,
            },
            ensure_ascii=False,
        )

    @classmethod
    def from_payload(cls, payload: str) -> "Maturity | None":
        """A record from the JSON the store keeps."""
        try:
            data = json.loads(payload)
        except ValueError:
            return None
        if not isinstance(data, dict):
            return None
        merged = []
        for item in data.get("merged_months") or []:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                median = item[2] if len(item) > 2 else None
                merged.append((str(item[0]), int(item[1]), median))
        return cls(
            full_name=str(data.get("full_name") or ""),
            collected_at=str(data.get("collected_at") or ""),
            stars=int(data.get("stars") or 0),
            forks=int(data.get("forks") or 0),
            watchers=int(data.get("watchers") or 0),
            open_issues=int(data.get("open_issues") or 0),
            created_at=str(data.get("created_at") or ""),
            pushed_at=str(data.get("pushed_at") or ""),
            commits_total=data.get("commits_total"),
            commits_weeks=tuple(int(value) for value in data.get("commits_weeks") or []),
            prs_open=data.get("prs_open"),
            prs_closed=data.get("prs_closed"),
            merged_months=tuple(merged),
            contributors_total=data.get("contributors_total"),
            top_contributor=str(data.get("top_contributor") or ""),
            top_contributor_share=data.get("top_contributor_share"),
            releases_total=data.get("releases_total"),
            releases_12m=data.get("releases_12m"),
            last_release_at=str(data.get("last_release_at") or ""),
        )


@dataclass(frozen=True)
class Signal:
    """One indicator of the panel, with the period it compares."""

    label: str
    value: str
    detail: str = ""
    trend: int | None = None
    source: str = ""


@dataclass
class MaturityStore:
    """The cached maturity of the catalog, in SQLite.

    Two tables: one row per repository with the whole record, and the
    history of the star count, one row per collection. The second table
    is what makes the star curve possible: the API does not say when a
    star was given, so the directory measures it.
    """

    path: Path = field(default_factory=default_db_path)
    _connection: sqlite3.Connection | None = field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        """The path may come as a string; the store needs a Path."""
        if not isinstance(self.path, Path):
            self.path = Path(self.path)

    def _connect(self) -> sqlite3.Connection:
        if self._connection is None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(self.path, check_same_thread=False)
            connection.row_factory = sqlite3.Row
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS maturity (
                    full_name TEXT PRIMARY KEY,
                    collected_at TEXT NOT NULL,
                    payload TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS star_snapshot (
                    full_name TEXT NOT NULL,
                    at TEXT NOT NULL,
                    stars INTEGER NOT NULL,
                    PRIMARY KEY (full_name, at)
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS star_week (
                    full_name TEXT NOT NULL,
                    week TEXT NOT NULL,
                    stars INTEGER NOT NULL,
                    PRIMARY KEY (full_name, week)
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS scorecard (
                    full_name TEXT PRIMARY KEY,
                    payload TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS community (
                    full_name TEXT PRIMARY KEY,
                    payload TEXT NOT NULL
                )
                """
            )
            connection.commit()
            self._connection = connection
        return self._connection

    def save(self, maturity: Maturity) -> None:
        """Store the record of one repository, replacing the older one."""
        connection = self._connect()
        connection.execute(
            "INSERT OR REPLACE INTO maturity (full_name, collected_at, payload) "
            "VALUES (?, ?, ?)",
            (maturity.full_name, maturity.collected_at, maturity.to_payload()),
        )
        connection.commit()

    def get(self, full_name: str) -> Maturity | None:
        """The record of one repository, or None."""
        row = self._connect().execute(
            "SELECT payload FROM maturity WHERE full_name = ?", (full_name,)
        ).fetchone()
        if row is None:
            return None
        return Maturity.from_payload(str(row["payload"]))

    def full_names(self) -> list[str]:
        """Every repository the store knows about."""
        rows = self._connect().execute(
            "SELECT full_name FROM maturity ORDER BY full_name"
        ).fetchall()
        return [str(row["full_name"]) for row in rows]

    def add_star_snapshot(self, full_name: str, at: str, stars: int) -> None:
        """Record the star count of one collection.

        The same instant is recorded only once: a second run of the
        collector does not add a point to the curve.
        """
        connection = self._connect()
        connection.execute(
            "INSERT OR REPLACE INTO star_snapshot (full_name, at, stars) VALUES (?, ?, ?)",
            (full_name, at, int(stars)),
        )
        connection.commit()

    def star_history(self, full_name: str) -> list[tuple[str, int]]:
        """The recorded star counts of one repository, oldest first."""
        rows = self._connect().execute(
            "SELECT at, stars FROM star_snapshot WHERE full_name = ? ORDER BY at",
            (full_name,),
        ).fetchall()
        return [(str(row["at"]), int(row["stars"])) for row in rows]

    def save_star_weeks(self, full_name: str, weeks: Sequence[tuple[str, int]]) -> None:
        """Record the stars of each week, replacing the older series.

        The weeks come from the API of the star history: one row per week,
        with how many stars that week received. The series is replaced as
        a whole, because a second collection reads the whole history
        again.
        """
        connection = self._connect()
        connection.execute("DELETE FROM star_week WHERE full_name = ?", (full_name,))
        connection.executemany(
            "INSERT OR REPLACE INTO star_week (full_name, week, stars) VALUES (?, ?, ?)",
            [(full_name, week, int(stars)) for week, stars in weeks],
        )
        connection.commit()

    def star_weeks(self, full_name: str) -> list[tuple[str, int]]:
        """The stars of each week of one repository, oldest first."""
        rows = self._connect().execute(
            "SELECT week, stars FROM star_week WHERE full_name = ? ORDER BY week",
            (full_name,),
        ).fetchall()
        return [(str(row["week"]), int(row["stars"])) for row in rows]

    def save_scorecard(self, scorecard: Any) -> None:
        """Store the OpenSSF Scorecard of one repository."""
        connection = self._connect()
        connection.execute(
            "INSERT OR REPLACE INTO scorecard (full_name, payload) VALUES (?, ?)",
            (scorecard.full_name, scorecard.to_payload()),
        )
        connection.commit()

    def get_scorecard(self, full_name: str) -> Any:
        """The OpenSSF Scorecard of one repository, or None."""
        from .governance import Scorecard

        row = self._connect().execute(
            "SELECT payload FROM scorecard WHERE full_name = ?", (full_name,)
        ).fetchone()
        if row is None:
            return None
        return Scorecard.from_payload(str(row["payload"]))

    def save_community(self, community: Any) -> None:
        """Store the community profile of one repository."""
        connection = self._connect()
        connection.execute(
            "INSERT OR REPLACE INTO community (full_name, payload) VALUES (?, ?)",
            (community.full_name, community.to_payload()),
        )
        connection.commit()

    def get_community(self, full_name: str) -> Any:
        """The community profile of one repository, or None."""
        from .governance import Community

        row = self._connect().execute(
            "SELECT payload FROM community WHERE full_name = ?", (full_name,)
        ).fetchone()
        if row is None:
            return None
        return Community.from_payload(str(row["payload"]))

    def close(self) -> None:
        """Close the connection."""
        if self._connection is not None:
            self._connection.close()
            self._connection = None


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


def _days_since(instant: str) -> int | None:
    """How many days ago an ISO instant was."""
    moment = _parse_instant(instant)
    if moment is None:
        return None
    return max(0, (datetime.now(timezone.utc) - moment).days)


def _trend(current: int | None, previous: int | None) -> int | None:
    """Whether a figure went up, went down or stayed the same."""
    if current is None or previous is None:
        return None
    if current > previous:
        return 1
    if current < previous:
        return -1
    return 0


def _steady(current: float, previous: float) -> bool:
    """Whether two periods are too close to call it a movement.

    10% or less is noise, and so is a handful: 5 stars after 4 is not a rise.
    """
    return abs(current - previous) <= max(4, 0.1 * max(current, previous))


def _trend_text(trend: int | None) -> str:
    """The arrow of a trend."""
    if trend is None:
        return ""
    return {1: "▲", -1: "▼", 0: "="}.get(trend, "")


def state_of(maturity: Maturity) -> tuple[str, str]:
    """The state of the project, in words, from the measured numbers.

    The rules are written out, and the page shows the rule that fired.
    There is no score: the state is one of four sentences, each one
    read from a number the API returned.
    """
    days = _days_since(maturity.pushed_at)
    if maturity.stars and maturity.commits_total == 0:
        return ("inativo", t("O repositório tem estrelas, mas nenhum commit no histórico."))
    if days is None:
        return ("desconhecido", t("A API não disse quando foi o último push."))
    if days > 365:
        return (
            "abandonado",
            t("Sem push há {days} dias. O código está lá, mas ninguém mexeu nele no último ano.", days=numbers.number(days)),
        )
    if days > 180:
        return (
            "movimento baixo",
            t("Sem push há {days} dias. O código está lá, mas o ritmo do projeto caiu: ninguém mexeu nele há mais de meio ano.", days=numbers.number(days)),
        )
    if maturity.releases_12m is not None and maturity.releases_12m == 0:
        return (
            "sem release recente",
            t("Teve commits nos últimos meses, mas nenhum release em 12 meses."),
        )
    return (
        "com atividade",
        f'{t("Último push em {date} e", date=numbers.date(maturity.pushed_at))}'
        ' '
        + (
            t("{m} releases em 12 meses.", m=numbers.number(maturity.releases_12m))
            if maturity.releases_12m is not None
            else t("atividade recente.")
        ),
    )


def signals_of(
    maturity: Maturity, star_weeks: Sequence[tuple[str, int]] = ()
) -> list[Signal]:
    """The indicators of the panel.

    Each one is a number with the period it compares, so the reader can
    tell a real movement from a snapshot.
    """
    signals: list[Signal] = []
    weeks = list(maturity.commits_weeks)
    age_days = _days_since(maturity.created_at)

    # The stars, per month. When the API of the star history was read,
    # this is the real average of the closed months; without it, the
    # average since the creation, which says so.
    months = stars_by_month(star_weeks)
    closed_months = [item for item in months if item[0] != _current_month()]
    if closed_months:
        window = closed_months[-12:]
        average = sum(count for _, count in window) / len(window)
        signals.append(
            Signal(
                label=t("Estrelas por mês"),
                value=numbers.decimal(average, 1),
                detail=(
                    t("média dos últimos {window} meses fechados. A API do GitHub conta as estrelas semana a semana", window=numbers.number(len(window)))
                ),
                source="stargazers/history",
            )
        )
    elif maturity.stars and age_days is not None and age_days > 0:
        per_month = maturity.stars / (age_days / 30.44)
        signals.append(
            Signal(
                label=t("Estrelas por mês"),
                value=numbers.decimal(per_month, 1),
                detail=(
                    t("média desde a criação, em {age_days} meses", age_days=numbers.number(max(1, round(age_days / 30.44))))
                ),
                source=t("stargazers_count ÷ idade"),
            )
        )

    # The commits of the last four weeks against the four before them.
    if len(weeks) > TREND_WEEKS * 2:
        closed_weeks = weeks[:-1]
        recent = sum(closed_weeks[-TREND_WEEKS:])
        previous = sum(closed_weeks[-TREND_WEEKS * 2 : -TREND_WEEKS])
        signals.append(
            Signal(
                label=t("Commits nas últimas 4 semanas completas"),
                value=numbers.number(recent),
                detail=t("as 4 semanas anteriores: {previous}", previous=numbers.number(previous)),
                trend=_trend(recent, previous),
                source="stats/commit_activity",
            )
        )

    # The pull requests merged in the last complete month against the one
    # before it. The month in progress is left out of the comparison: it
    # would always look like a fall.
    if len(maturity.merged_months) >= 3:
        _, last_count, _ = maturity.merged_months[1]
        _, before_count, _ = maturity.merged_months[2]
        last_month = maturity.merged_months[1][0]
        signals.append(
            Signal(
                label=t("PRs mesclados"),
                value=numbers.number(last_count),
                detail=t("em {last_month}. No mês anterior: {before_count}", last_month=numbers.month(last_month), before_count=numbers.number(before_count)),
                trend=_trend(last_count, before_count),
                source="search/issues (is:merged)",
            )
        )

    # How many of the last 52 weeks had any commit at all.
    if weeks:
        active = sum(1 for week in weeks if week > 0)
        signals.append(
            Signal(
                label=t("Semanas com commit"),
                value=t("{active} de {weeks}", active=numbers.number(active), weeks=numbers.number(len(weeks))),
                detail=t("nas últimas 52 semanas"),
                source="stats/commit_activity",
            )
        )

    # The concentration of the work on one person.
    if maturity.top_contributor_share is not None and maturity.top_contributor:
        share = maturity.top_contributor_share * 100
        signals.append(
            Signal(
                label=t("Concentração do trabalho"),
                value=f"{numbers.decimal(share, 1)}%",
                detail=(
                    t("dos commits são de {top_contributor}", top_contributor=maturity.top_contributor)
                    + (
                        f' {t("(projeto com pouca gente no leme)")}'
                        if share >= 40
                        else f' {t("(o trabalho está distribuído)")}'
                    )
                ),
                source="contributors",
            )
        )

    # How long a pull request waits to be merged. The month in progress
    # is left out: it holds only the pull requests merged so far, which
    # are the fast ones, and would pull the median down.
    closed_months = maturity.merged_months[1:]
    medians = [median for _, _, median in closed_months if median is not None]
    if medians:
        median = sorted(medians)[len(medians) // 2]
        # A month with more merged pull requests than one search answer
        # holds is measured on a sample. The indicator says so.
        sampled = [month for month, count, _ in closed_months if count > SEARCH_PAGE]
        detail = t("mediana dos PRs mesclados de cada mês fechado")
        if sampled:
            detail += (
                ' '
                f'{t("(em {sampled} {houve} mais de {search_page} PRs mesclados, e a mediana foi medida numa amostra de {search_page2})", sampled=numbers.number(len(sampled)), houve=t("mês houve") if len(sampled) == 1 else t("meses houve"), search_page=numbers.number(SEARCH_PAGE), search_page2=numbers.number(SEARCH_PAGE))}'
            )
        signals.append(
            Signal(
                label=t("Tempo até o merge"),
                value=_duration_text(median),
                detail=detail,
                source="search/issues (is:merged)",
            )
        )

    # The commits per year: the figure that compares a five year old
    # project with a one year old one.
    if maturity.commits_total and age_days is not None and age_days > 0:
        per_year = maturity.commits_total / (age_days / 365.25)
        signals.append(
            Signal(
                label=t("Commits por ano"),
                value=numbers.number(int(round(per_year))),
                detail=t("média desde a criação, para comparar projetos de idades diferentes"),
                source=t("commits ÷ idade"),
            )
        )

    # The releases of the last year.
    if maturity.releases_12m is not None:
        signals.append(
            Signal(
                label=t("Releases em 12 meses"),
                value=numbers.number(maturity.releases_12m),
                detail=(
                    t("último release: {last_release_at}", last_release_at=_date_text(maturity.last_release_at))
                    if maturity.last_release_at
                    else t("o repositório não publica releases")
                ),
                source="releases",
            )
        )

    return signals


def _duration_text(hours: float) -> str:
    """A duration in hours, said the way a person says it."""
    if hours < 1:
        return f"{numbers.number(int(round(hours * 60)))} min"
    if hours < 48:
        return f"{numbers.decimal(hours, 1)} h"
    return t("{hours} dias", hours=numbers.decimal(hours / 24, 1))


def _date_text(value: str) -> str:
    """An ISO instant as a date in the language of the reader."""
    return numbers.date(value)


def insights_of(
    maturity: Maturity,
    weeks: Sequence[int],
    merged: Sequence[Mapping[str, Any]],
    points: Sequence[Mapping[str, Any]],
) -> dict[str, str]:
    """One sentence per chart: what the measured numbers say.

    A chart without a sentence is a decoration. Each sentence here is
    built from the same numbers the chart draws, so the reader does not
    have to do the reading alone. Nothing here is estimated: a sentence
    that cannot be built from a measured figure is left empty.
    """
    out: dict[str, str] = {}

    # The rhythm of the code: the last four weeks against the four before.
    if len(weeks) > TREND_WEEKS * 2:
        closed_weeks = weeks[:-1]
        recent = sum(closed_weeks[-TREND_WEEKS:])
        previous = sum(closed_weeks[-TREND_WEEKS * 2 : -TREND_WEEKS])
        if _steady(recent, previous):
            movement = t("o ritmo é quase o mesmo")
        elif recent > previous:
            movement = t("o ritmo subiu")
        else:
            movement = t("o ritmo caiu")
        out["activity"] = (
            t("Nas últimas {trend_weeks} semanas completas foram {recent} commits; nas {trend_weeks2} anteriores, {previous}: {movement}.", trend_weeks=TREND_WEEKS, recent=numbers.number(recent), trend_weeks2=TREND_WEEKS, previous=numbers.number(previous), movement=movement)
        )

    # The volume of pull requests, and the month it happened in.
    closed = [item for item in merged if not item.get("partial")]
    if len(closed) >= 2:
        last = closed[0]
        before = closed[1]
        out["merged"] = (
            t("Em {label} foram mesclados {count} pull requests; em {label2}, {count2}.", label=last.get('label'), count=numbers.number(last.get('count')), label2=before.get('label'), count2=numbers.number(before.get('count')))
        )

    # The time to the merge: the median of the closed months, and the
    # extremes of the same series.
    medians = [
        (item.get("label"), float(item.get("median")))
        for item in closed
        if item.get("median") is not None
    ]
    if medians:
        values = sorted(value for _, value in medians)
        middle = values[len(values) // 2]
        fastest = min(medians, key=lambda pair: pair[1])
        slowest = max(medians, key=lambda pair: pair[1])
        sentence = (
            t("A mediana dos meses fechados foi de {middle}; o mais rápido foi {fastest} ({fastest2}) e o mais lento, {slowest} ({slowest2}).", middle=_duration_text(middle), fastest=fastest[0], fastest2=_duration_text(fastest[1]), slowest=slowest[0], slowest2=_duration_text(slowest[1]))
        )
        out["merge_time"] = sentence

    # The concentration of the work.
    if maturity.top_contributor_share is not None:
        share = maturity.top_contributor_share * 100
        others = 100 - share
        who = maturity.top_contributor or t("o maior contribuidor")
        sentence = (
            t("{who} responde por {share}% dos commits; os outros {contributors_total} contribuidores respondem pelos outros {others}%.", who=who, share=numbers.decimal(share, 1), contributors_total=numbers.number(max(0, (maturity.contributors_total or 1) - 1)), others=numbers.decimal(others, 1))
        )
        if share >= ONE_PERSON:
            sentence += f' {t("Um projeto assim depende muito de uma pessoa.")}'
        elif share >= STRONG_LEAD:
            sentence += f' {t("Há um mantenedor principal forte, com a comunidade dividindo os commits.")}'
        else:
            sentence += f' {t("A manutenção está bem distribuída entre os contribuidores.")}'
        out["concentration"] = sentence

    # The queue of pull requests against the rhythm of the merges.
    backlog = _backlog_of(maturity, merged)
    if backlog:
        out["backlog"] = (
            t("Há {open_label} pull requests abertos hoje. O projeto mesclou {per_month_label} por mês em média nos {months} meses fechados: a fila de hoje equivale a {days_label} dias de trabalho no ritmo atual.", open_label=backlog['open_label'], per_month_label=backlog['per_month_label'], months=backlog['months'], days_label=backlog['days_label'])
        )

    # The stars the directory measured itself.
    if len(points) >= 2:
        first = int(points[0].get("stars") or 0)
        last = int(points[-1].get("stars") or 0)
        difference = last - first
        out["stars"] = (
            t("{last} estrelas na última coleta", last=numbers.number(last))
            + (
                t(", {difference} a mais que na primeira.", difference=numbers.number(difference))
                if difference
                else t(", as mesmas da primeira coleta.")
            )
        )

    return out


# How many weeks of stars the weekly chart shows.
STAR_WEEKS = 52


def star_curve(weeks: Sequence[tuple[str, int]]) -> list[dict[str, Any]]:
    """The curve of stars, accumulated from the weekly series.

    The API gives the stars of each week; the curve is their sum, from
    the oldest week to the newest.
    """
    points: list[dict[str, Any]] = []
    running = 0
    for week, stars in weeks:
        running += int(stars)
        points.append(
            {"at": week, "stars": running, "label": numbers.date(week), "added": int(stars)}
        )
    return points


def star_weekly(
    weeks: Sequence[tuple[str, int]], limit: int = STAR_WEEKS
) -> list[dict[str, Any]]:
    """The stars of each of the last weeks, newest last."""
    return [
        {"week": week, "stars": int(stars), "label": numbers.date(week)}
        for week, stars in weeks[-limit:]
    ]


def _current_month() -> str:
    """The month that is still running, as `AAAA-MM`."""
    return datetime.now(timezone.utc).strftime("%Y-%m")


def stars_by_month(weeks: Sequence[tuple[str, int]]) -> list[tuple[str, int]]:
    """The stars of each month, from the weekly series."""
    months: dict[str, int] = {}
    for week, stars in weeks:
        month = str(week)[:7]
        months[month] = months.get(month, 0) + int(stars)
    return sorted(months.items())


def _governance_of(scorecard: Any, community: Any) -> dict[str, Any]:
    """How the project is run, for the panel of governance.

    The Scorecard answers fourteen questions with a number from 0 to 10;
    a `-1` means the check could not run, and that is not a zero. The
    community profile says which files the project keeps, and the
    rulesets say how many rules it set on itself.
    """
    if scorecard is None and community is None:
        return {}

    checks: list[dict[str, Any]] = []
    if scorecard is not None:
        from .governance import CHECK_NAMES

        for name, value, reason in scorecard.checks:
            checks.append(
                {
                    "name": t(CHECK_NAMES.get(name, name)),
                    "source_name": name,
                    "score": value,
                    "unknown": value < 0,
                    "reason": reason,
                }
            )
        checks.sort(key=lambda item: (item["unknown"], item["score"], item["name"]))

    score = scorecard.score if scorecard is not None else None
    insight = ""
    if score is not None:
        worst = [item for item in checks if not item["unknown"] and item["score"] < 6]
        sentence = (
            t("O OpenSSF Scorecard deu {score} de 10 em {date}.", score=numbers.decimal(score, 1), date=numbers.date(scorecard.date))
        )
        if worst:
            sentence += " " + t("O ponto mais fraco é {name}, com {score}.", name=worst[0]["name"], score=worst[0]["score"])
        insight = sentence
    elif scorecard is not None and scorecard.missing:
        insight = t(scorecard.missing)

    files: list[dict[str, Any]] = []
    health: int | None = None
    license_text = ""
    rulesets = 0
    rulesets_active = 0
    if community is not None:
        health = community.health
        license_text = community.license
        rulesets = community.rulesets
        rulesets_active = community.rulesets_active
        for label, present in community.files:
            files.append({"label": t(label), "present": bool(present)})

    if health is not None and not insight:
        insight = (
            t("O GitHub dá {health}% de saúde a este projeto: os arquivos que ele mantém e a licença que ele publica.", health=health)
        )

    return {
        "score": score,
        "score_label": numbers.decimal(score, 1) if score is not None else "",
        "date": scorecard.date if scorecard is not None else "",
        "date_label": numbers.date(scorecard.date) if scorecard is not None else "",
        "missing": t(scorecard.missing) if scorecard is not None else "",
        "checks": checks,
        "health": health,
        "files": files,
        "license": license_text,
        "rulesets": rulesets,
        "rulesets_active": rulesets_active,
        "insight": insight,
    }


def _stars_insight(weeks: Sequence[Mapping[str, Any]]) -> str:
    """What the stars of the last weeks say about the attention."""
    # The last week has not finished: counting it would always look like a fall.
    weeks = weeks[:-1]
    if len(weeks) < TREND_WEEKS * 2:
        return ""
    recent = sum(int(item.get("stars") or 0) for item in weeks[-TREND_WEEKS:])
    previous = sum(
        int(item.get("stars") or 0) for item in weeks[-TREND_WEEKS * 2 : -TREND_WEEKS]
    )
    if _steady(recent, previous):
        movement = t("a atenção é quase a mesma")
    elif recent > previous:
        movement = t("a atenção subiu")
    else:
        movement = t("a atenção caiu")
    return (
        t("Nas últimas {trend_weeks} semanas completas o projeto ganhou {recent} estrelas; nas {trend_weeks2} anteriores, {previous}: {movement}.", trend_weeks=TREND_WEEKS, recent=numbers.number(recent), trend_weeks2=TREND_WEEKS, previous=numbers.number(previous), movement=movement)
    )


def _stars_curve_insight(points: Sequence[Mapping[str, Any]]) -> str:
    """What the whole curve says."""
    if len(points) < 2:
        return ""
    first = points[0]
    last = points[-1]
    total = int(last.get("stars") or 0)
    return (
        t("{total} estrelas desde {label}, acumuladas semana a semana pela API do GitHub.", total=numbers.number(total), label=first.get('label'))
    )


def _concentration_of(maturity: Maturity) -> dict[str, Any]:
    """How the work is spread, for the chart of the concentration."""
    if maturity.top_contributor_share is None:
        return {}
    share = maturity.top_contributor_share * 100
    return {
        "share": round(share, 1),
        "share_label": numbers.decimal(share, 1),
        "others_label": numbers.decimal(100 - share, 1),
        "top_contributor": maturity.top_contributor or t("o maior contribuidor"),
        "contributors_total": maturity.contributors_total,
    }


def _backlog_of(maturity: Maturity, merged: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The queue of pull requests against the rhythm of the merges.

    Two numbers in the same unit: how many pull requests are waiting
    today, and how many the project closes in a month. From the two
    comes the only question that matters to someone waiting for a
    review: how long does the queue take to clear?
    """
    if not maturity.prs_open:
        return {}
    closed = [
        int(item.get("count") or 0)
        for item in merged
        if not item.get("partial")
    ]
    if not closed:
        return {}
    average = sum(closed) / len(closed)
    if average <= 0:
        return {}
    days = maturity.prs_open / average * 30.44
    return {
        "open": maturity.prs_open,
        "open_label": numbers.number(maturity.prs_open),
        "per_month": average,
        "per_month_label": numbers.number(int(round(average))),
        "months": len(closed),
        "days_label": numbers.decimal(days, 1),
    }


def _headline_of(
    maturity: Maturity, weeks: Sequence[int], merged: Sequence[Mapping[str, Any]], scorecard: Any
) -> list[dict[str, Any]]:
    """The four questions a person asks before adopting a project.

    Each one has one number, and the number is measured. A question without
    an answer says so: the card stays, so the gap is visible.
    """
    cards: list[dict[str, Any]] = []

    closed = list(weeks[:-1])
    card: dict[str, Any] = {"question": t("O projeto está andando?"), "target": "ritmo", "value": numbers.missing(),
                            "detail": t("o GitHub ainda não devolveu os commits por semana")}
    if len(closed) >= TREND_WEEKS * 2:
        recent = sum(closed[-TREND_WEEKS:])
        previous = sum(closed[-TREND_WEEKS * 2 : -TREND_WEEKS])
        card |= {
            "value": numbers.number(recent),
            "detail": t("commits nas últimas 4 semanas completas; nas 4 anteriores, {previous}", previous=numbers.number(previous)),
            "spark": [sum(closed[i : i + TREND_WEEKS]) for i in range(len(closed) % TREND_WEEKS, len(closed), TREND_WEEKS)],
        }
        if previous:
            change = round((recent - previous) / previous * 100)
            card["delta"] = f"{'+' if change > 0 else '−' if change < 0 else ''}{numbers.number(abs(change))}%"
            card["delta_tone"] = "flat" if _steady(recent, previous) else "up" if change > 0 else "down"
    cards.append(card)

    medians = [float(m["median"]) for m in reversed(merged) if not m["partial"] and m["median"] is not None]
    card = {"question": t("Responde a quem contribui?"), "target": "merge", "value": numbers.missing(),
            "detail": t("sem pull request mesclado nos meses medidos")}
    if medians:
        card |= {
            "value": _duration_text(sorted(medians)[len(medians) // 2]),
            "detail": t("é o tempo mediano para aceitar um pull request"),
            "spark": medians,
        }
    cards.append(card)

    card = {"question": t("Depende de uma pessoa só?"), "target": "pessoas", "value": numbers.missing(),
            "detail": t("o GitHub não devolveu os contribuidores")}
    if maturity.top_contributor_share is not None:
        share = maturity.top_contributor_share * 100
        card |= {
            "value": f"{numbers.decimal(share, 1)}%",
            "detail": t("dos commits são de {top_contributor}", top_contributor=maturity.top_contributor or t("o maior contribuidor")),
            "share": share,
            "tone": "warn" if share >= ONE_PERSON else "accent",
        }
    cards.append(card)

    card = {"question": t("Segue práticas de segurança?"), "target": "governanca", "value": numbers.missing(),
            "detail": t("o OpenSSF ainda não examinou este repositório")}
    score = scorecard.score if scorecard is not None else None
    if score is not None:
        card |= {
            "value": t("{score} de 10", score=numbers.decimal(score, 1)),
            "detail": t("na varredura do OpenSSF de {date}", date=numbers.date(scorecard.date)),
            "share": score * 10,
            "tone": "danger" if score < 4 else "warn" if score < 7 else "ok",
        }
    cards.append(card)
    return cards


# The rows of the comparison table: what is compared, and which way is
# better. A row without a direction only says which is bigger.
COMPARE_ROWS: tuple[tuple[str, str, str], ...] = (
    ("stars", "Estrelas", "higher"),
    ("forks", "Forks", "higher"),
    ("watchers", "Observadores", "higher"),
    ("commits_total", "Commits", "higher"),
    ("contributors_total", "Contribuidores", "higher"),
    ("prs_open", "PRs abertos", "lower"),
    ("prs_closed", "PRs fechados", "higher"),
    ("open_issues", "Issues abertas", "lower"),
    ("releases_12m", "Releases em 12 meses", "higher"),
    ("commits_per_year", "Commits por ano", "higher"),
    ("stars_per_month", "Estrelas por mês", "higher"),
    ("concentration_share", "Concentração do maior contribuidor", "lower"),
    ("backlog_days", "Fila de PRs, em dias", "lower"),
    ("merge_median_hours", "Tempo mediano até o merge", "lower"),
    ("governance_score", "Governança (OpenSSF)", "higher"),
)

_DECIMAL_ROWS = ("commits_per_year", "stars_per_month", "concentration_share",
                 "backlog_days", "merge_median_hours", "governance_score")


def _compare_values(
    maturity: Maturity,
    star_weeks: Sequence[tuple[str, int]] = (),
    scorecard: Any = None,
) -> dict[str, float | None]:
    """The numbers of one repository, for the comparison table.

    What was not measured is `None`, never zero: a zero would win every row
    where less is better.
    """
    age_days = _days_since(maturity.created_at)
    weeks = list(maturity.commits_weeks)
    closed = list(maturity.merged_months[1:])
    medians = [
        float(median) for _, _, median in closed if median is not None
    ]
    merged_counts = [count for _, count, _ in closed]
    average = sum(merged_counts) / len(merged_counts) if merged_counts else 0.0
    backlog_days = (
        maturity.prs_open / average * 30.44
        if maturity.prs_open is not None and average
        else None
    )
    # No pull request ever, open or closed: the project does not take them.
    takes_prs = bool(maturity.prs_open or maturity.prs_closed)
    return {
        "stars": float(maturity.stars or 0),
        "forks": float(maturity.forks or 0),
        "watchers": float(maturity.watchers or 0),
        "commits_total": float(maturity.commits_total or 0),
        "contributors_total": float(maturity.contributors_total or 0),
        "prs_open": float(maturity.prs_open or 0) if takes_prs else None,
        "prs_closed": float(maturity.prs_closed or 0) if takes_prs else None,
        "open_issues": float(maturity.open_issues or 0),
        "releases_12m": float(maturity.releases_12m or 0),
        "commits_per_year": (
            maturity.commits_total / (age_days / 365.25)
            if maturity.commits_total and age_days
            else 0.0
        ),
        "stars_per_month": _stars_per_month(maturity, star_weeks),
        "concentration_share": (
            maturity.top_contributor_share * 100
            if maturity.top_contributor_share is not None
            else None
        ),
        "backlog_days": backlog_days,
        "merge_median_hours": (
            sorted(medians)[len(medians) // 2] if medians else None
        ),
        "governance_score": float(scorecard.score) if (
            scorecard is not None and scorecard.score is not None
        ) else None,
    }


def _stars_per_month(
    maturity: Maturity, star_weeks: Sequence[tuple[str, int]] = ()
) -> float:
    """The stars of a month, on average.

    With the history of the stars, this is the average of the closed
    months the API counted. Without it, the total divided by the age of
    the project.
    """
    closed = [
        count
        for month, count in stars_by_month(star_weeks)
        if month != _current_month()
    ][-12:]
    if closed:
        return sum(closed) / len(closed)
    age_days = _days_since(maturity.created_at)
    if maturity.stars and age_days:
        return maturity.stars / (age_days / 30.44)
    return 0.0


def _compare_text(key: str, value: float | None) -> str:
    if value is None:
        return numbers.missing()
    return numbers.decimal(value, 1) if key in _DECIMAL_ROWS else numbers.number(int(round(value)))


def comparison_of(
    several: Sequence[tuple[Maturity, Sequence[tuple[str, int]], Any]],
) -> list[dict[str, Any]]:
    """Several repositories, row by row, by the rule of the comparison of two.

    `several` has the maturity, the weeks of stars and the scorecard of each.
    A row leads only against somebody: with one number there is no leader.
    """
    values = [_compare_values(*one) for one in several]
    rows = []
    for key, label, direction in COMPARE_ROWS:
        cells = [one.get(key) for one in values]
        known = [one for one in cells if one is not None]
        best = (min(known) if direction == "lower" else max(known)) if len(known) > 1 and len(set(known)) > 1 else None
        rows.append({
            "label": t(label), "cells": [_compare_text(key, one) for one in cells],
            "leaders": {at for at, one in enumerate(cells) if best is not None and one == best},
        })
    return rows


def comparison(
    first: Maturity,
    second: Maturity,
    first_weeks: Sequence[tuple[str, int]] = (),
    second_weeks: Sequence[tuple[str, int]] = (),
    first_scorecard: Any = None,
    second_scorecard: Any = None,
) -> list[dict[str, Any]]:
    """Two repositories side by side, row by row.

    Every row says the number of each one, how many times one is the
    other, and which of them leads in the direction that matters for
    that row. Nothing is weighted and nothing is scored: the rows are
    the numbers the API answered.
    """
    left = _compare_values(first, first_weeks, first_scorecard)
    right = _compare_values(second, second_weeks, second_scorecard)
    rows: list[dict[str, Any]] = []
    for key, label, direction in COMPARE_ROWS:
        a = left.get(key)
        b = right.get(key)
        if a is None or b is None:
            rows.append(
                {
                    "label": t(label),
                    "a": numbers.missing() if a is None else numbers.decimal(a, 1),
                    "b": numbers.missing() if b is None else numbers.decimal(b, 1),
                    "ratio": "",
                    "leader": "",
                    "direction": direction,
                }
            )
            continue
        a_text, b_text = _compare_text(key, a), _compare_text(key, b)
        if a and b:
            ratio = max(a, b) / min(a, b)
            ratio_text = f"{numbers.decimal(ratio, 1)}×"
        else:
            ratio_text = ""
        if a == b:
            leader = ""
        elif direction == "lower":
            leader = "a" if a < b else "b"
        else:
            leader = "a" if a > b else "b"
        rows.append(
            {
                "label": t(label),
                "a": a_text,
                "b": b_text,
                "ratio": ratio_text,
                "leader": leader,
                "direction": direction,
            }
        )
    return rows


def view_model(
    maturity: Maturity,
    history: Sequence[tuple[str, int]] = (),
    star_weeks: Sequence[tuple[str, int]] = (),
    scorecard: Any = None,
    community: Any = None,
) -> dict[str, Any]:
    """The panel as plain data, for the templates.

    The templates receive numbers already formatted and never compute
    anything: what the panel shows is decided here, where the rules are
    written.
    """
    weeks = list(maturity.commits_weeks)
    merged = [
        {
            "month": month,
            "label": numbers.month(month),
            "count": count,
            "median": median,
            "partial": index == 0,
            # The search API answers one page of a hundred pull requests.
            # A month with more than that is measured on a sample, and the
            # page says so instead of passing the sample for the whole.
            "sampled": count > SEARCH_PAGE,
            "sample": min(count, SEARCH_PAGE),
        }
        for index, (month, count, median) in enumerate(maturity.merged_months)
    ]
    # The curve of stars comes from the API of the star history when the
    # collector read it. Without it, the points the directory measured
    # itself are the curve, and the page says which of the two it shows.
    curve_points = star_curve(star_weeks)
    measured = [
        {"at": at, "stars": stars, "label": numbers.date_time(at)} for at, stars in history
    ]
    points = curve_points or measured
    if not points:
        points = [{"at": "", "stars": maturity.stars, "label": t("coleta atual")}]
    weekly = star_weekly(star_weeks)

    state_label, state_detail = state_of(maturity)

    return {
        "collected_at": maturity.collected_at,
        "collected_label": _date_text(maturity.collected_at),
        "stars": maturity.stars,
        "pushed_at": maturity.pushed_at,
        "pushed_label": _date_text(maturity.pushed_at),
        "state": {"label": state_label, "detail": state_detail},
        "headline": _headline_of(maturity, weeks, merged, scorecard),
        "signals": [
            {
                "label": signal.label,
                "value": signal.value,
                "detail": signal.detail,
                "trend": signal.trend,
                "trend_text": _trend_text(signal.trend),
                "source": signal.source,
            }
            for signal in signals_of(maturity, star_weeks)
        ],
        "facts": [
            {"label": t("Estrelas"), "value": numbers.number(maturity.stars)},
            {"label": "Forks", "value": numbers.number(maturity.forks)},
            {"label": t("Observadores"), "value": numbers.number(maturity.watchers)},
            {"label": "Commits", "value": numbers.number(maturity.commits_total or 0)},
            {"label": t("Contribuidores"), "value": numbers.number(maturity.contributors_total or 0)},
            {"label": t("PRs abertos"), "value": numbers.number(maturity.prs_open or 0)},
            {"label": t("PRs fechados"), "value": numbers.number(maturity.prs_closed or 0)},
            {"label": t("Issues abertas"), "value": numbers.number(maturity.open_issues)},
            {"label": "Releases", "value": numbers.number(maturity.releases_total or 0)},
        ],
        "activity": {
            "weeks": weeks,
            # The Sunday each week starts on, counted back from the collection.
            "starts": charts.week_starts(maturity.collected_at, len(weeks)) if weeks else [],
            "max": max(weeks) if weeks else 0,
        },
        "merged": merged,
        # How many pull requests one search answer holds. The templates
        # need it to explain a median measured on a sample.
        "search_page": SEARCH_PAGE,
        "insights": insights_of(maturity, weeks, merged, points),
        "concentration": _concentration_of(maturity),
        "backlog": _backlog_of(maturity, merged),
        "stars_curve": {
            "points": points,
            "note": _stars_note(points, bool(curve_points)),
            "measured": bool(curve_points),
        },
        "governance": _governance_of(scorecard, community),
        "stars_weekly": {
            "weeks": weekly,
            "max": max((int(item.get("stars") or 0) for item in weekly), default=0),
            "note": (
                t("As estrelas de cada semana, como a API do GitHub as conta (a mesma fonte que o star-history.com lê).")
            ),
            "insight": _stars_insight(weekly),
            "curve_insight": _stars_curve_insight(curve_points),
        },
    }


def _stars_note(points: Sequence[dict[str, Any]], measured: bool) -> str:
    """What to say about the star curve."""
    if measured:
        return (
            t("A curva vem da API de histórico de estrelas do GitHub, a mesma fonte que o star-history.com lê. As semanas começam no domingo e podem estar deslocadas em um dia.")
        )
    if len(points) < 2:
        return (
            t("O GitHub não expõe a data de cada estrela. O diretório registra a contagem a cada coleta, e a curva cresce a partir daí.")
        )
    return (
        t("Pontos colhidos pelo próprio diretório: o GitHub não expõe a data de cada estrela.")
    )


def summary_of(store: MaturityStore, full_name: str) -> dict[str, Any] | None:
    """The maturity of one repository, in three numbers, for a card.

    The search page shows the candidates side by side, and the question
    that follows a match is "which one of these is alive?". The card
    answers it with the state, the commits per year and the number of
    contributors.
    """
    record = store.get(full_name)
    if record is None:
        return None
    state_label, _ = state_of(record)
    age_days = _days_since(record.created_at)
    per_year = None
    if record.commits_total and age_days:
        per_year = int(round(record.commits_total / (age_days / 365.25)))
    return {
        "state": state_label,
        "commits_per_year": numbers.number(per_year) if per_year else "",
        "contributors": numbers.number(record.contributors_total or 0),
    }


def snapshot_instant() -> str:
    """The instant of a collection, in ISO."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace(
        "+00:00", "Z"
    )


def build(
    github: Any,
    full_name: str,
    store: MaturityStore,
    months: int = MERGED_MONTHS,
    seed_point: tuple[str, int] | None = None,
) -> Maturity:
    """Read one repository from the API and return its maturity.

    `seed_point` is the star count the catalog was collected with: it
    becomes the first point of the star curve, because it is a real
    observation of a real instant.
    """
    now = snapshot_instant()
    meta = github.repo(full_name)
    if not meta or not meta.get("created_at"):
        # GitHub answers with nothing when it refuses: that is not a zero.
        raise LookupError(f"GitHub did not give the numbers of {full_name}")
    # GitHub counts the weeks only when it is asked, and answers later: the
    # first call starts the count, and the last one of this function reads it.
    weeks = github.commit_activity(full_name)

    # The counts in one request, when GitHub gives them; else one by one.
    at_once = getattr(github, "overview", None)
    facts = (at_once(full_name) if at_once else None) or {}

    def counted(key: str, path: str, params: dict[str, Any] | None = None) -> int | None:
        return facts[key] if key in facts else github.count(f"/repos/{full_name}/{path}", *([params] if params else []))

    people = github.contributors(full_name)
    commits_total = counted("commits", "commits")
    top_share: float | None = None
    top_name = ""
    if people:
        total = sum(count for _, count in people)
        # The share of the whole project, when the total is known: the
        # sum of the contributors covers only the ones the API listed.
        denominator = commits_total or total
        if denominator > 0:
            top_name, top_count = people[0]
            top_share = top_count / denominator

    releases_12m, last_release = facts.get("window") or github.releases_in_window(full_name, days=365)

    maturity = Maturity(
        full_name=full_name,
        collected_at=now,
        stars=int(meta.get("stargazers_count") or 0),
        forks=int(meta.get("forks_count") or 0),
        watchers=int(meta.get("subscribers_count") or 0),
        open_issues=int(meta.get("open_issues_count") or 0),
        created_at=str(meta.get("created_at") or ""),
        pushed_at=str(meta.get("pushed_at") or ""),
        commits_total=commits_total,
        commits_weeks=tuple(weeks or github.commit_activity(full_name)),
        prs_open=counted("prs_open", "pulls", {"state": "open"}),
        prs_closed=counted("prs_closed", "pulls", {"state": "closed"}),
        merged_months=tuple(
            (item.month, item.count, item.median_merge_hours)
            for item in github.merged_by_month(full_name, months)
        ),
        contributors_total=github.count(f"/repos/{full_name}/contributors"),
        top_contributor=top_name,
        top_contributor_share=top_share,
        releases_total=counted("releases", "releases"),
        releases_12m=releases_12m,
        last_release_at=last_release,
    )

    if seed_point is not None:
        store.add_star_snapshot(full_name, seed_point[0], seed_point[1])
    store.add_star_snapshot(full_name, now, maturity.stars)

    # The stars of each week, when the API of the star history answers.
    # It is the same source the star-history.com site reads, and it is
    # what makes the curve of stars a real history instead of a handful
    # of points the directory measured itself.
    reader = getattr(github, "star_history", None)
    if reader is not None:
        weeks = reader(full_name)
        if weeks:
            store.save_star_weeks(full_name, weeks)
    return maturity


def merge_histories(store: MaturityStore, full_name: str) -> list[tuple[str, int]]:
    """The star history of one repository, oldest first."""
    return store.star_history(full_name)


def repositories_of(store: MaturityStore) -> Iterable[str]:
    """Every repository the store knows about."""
    return store.full_names()
