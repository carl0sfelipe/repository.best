"""Other projects on the charts of a project, without leaving its page.

`/repos/one/two?with=three/four&with=five/six` is the whole state: the address
can be shared, and it works without JavaScript. With it, the script of the
page swaps only this section.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Mapping, Sequence
from urllib.parse import quote

from . import charts
from .i18n import t
from .templates import (
    _add_field, _decimal, _escape, _hardware_cells, _language_cells, _license_cells, _repo_path, _tile, _details_note,
)

# The charts have five colors, one for the project of the page.
MOST = 4
# A longer range is drawn by month: nobody reads five hundred weeks.
BY_MONTH = 160

One = tuple[Mapping[str, Any], Mapping[str, Any]]


def path_of(name: str, others: Sequence[str] = ()) -> str:
    return _repo_path(name) + ("?" + "&".join(f"with={quote(one, safe='/')}" for one in others) if others else "")


def bar(name: str, others: Sequence[str], offers: Sequence[str], missing: Sequence[str] = (), base_url: str = "") -> str:
    """Who is on the charts, and the field that puts one more."""
    chips = f'<span class="who"><i class="s1"></i>{_escape(name)}</span>'
    for number, one in enumerate(others, 2):
        left = path_of(name, [other for other in others if other != one])
        chips += (
            f'<span class="who"><i class="s{number}"></i><a href="{_escape(_repo_path(one))}">{_escape(one)}</a>'
            f'<a class="drop" data-swap rel="nofollow" href="{_escape(left)}" aria-label="{_escape(t("Tirar {name}", name=one))}">×</a></span>')
    form = more = ""
    if len(others) < MOST:
        kept = "".join(f'<input type="hidden" name="with" value="{_escape(one)}">' for one in others)
        form = f'<form action="{_escape(_repo_path(name))}" method="get" data-swap>{kept}{_add_field()}<button class="btn btn--sm" type="submit">{t("Comparar aqui")}</button></form>'
        more = "".join(
            f'<a class="offer" data-swap rel="nofollow" href="{_escape(path_of(name, [*others, one]))}">+ {_escape(one)}</a>'
            for one in offers if one not in others)
    share = ""
    if others:
        link = _escape((base_url or "") + path_of(name, others))
        share = f'<button class="btn btn--ghost btn--sm" type="button" data-copy="{link}" data-toast="{_escape(t("Link copiado"))}">{t("Copiar link da comparação")}</button>'
    notes = "".join(
        f'<p class="small" role="alert">{t("O catálogo não tem {name}, ou ele ainda não foi medido.", name=_escape(one))} <a href="/suggest">{t("Sugerir um projeto")}</a></p>'
        for one in missing)
    return (
        f'<div class="versus" id="comparar"><div class="whos">{chips}</div><div class="add">{form}{share}</div></div>'
        + (f'<div class="offers"><span class="small muted">{t("Comparar com:")}</span>{more}</div>' if more else "") + notes)


def _sunday(stamp: str) -> str:
    """GitHub may move the start of a week by a day. The projects have to share
    their dates, or no two of them have a number in the same place."""
    day = date.fromisoformat(stamp[:10])
    return (day - timedelta(days=(day.weekday() + 1) % 7 if day.weekday() != 5 else -1)).isoformat()


def _star_weeks(panel: Mapping[str, Any]) -> list[tuple[str, int, int]]:
    """Each closed week: when, the total and the new ones."""
    curve = panel.get("stars_curve") or {}
    if not curve.get("measured"):
        return []
    return [(_sunday(str(one["at"])), int(one["stars"]), int(one["added"])) for one in curve["points"]][:-1]


def _months(points: Sequence[tuple[str, int]], added: bool) -> list[tuple[str, int]]:
    """A long range by month: the sum of the new ones, or the last total."""
    out: dict[str, int] = {}
    for week, value in points:
        out[week[:7]] = out.get(week[:7], 0) + value if added else value
    return list(out.items())


def _stars(names: Sequence[str], panels: Sequence[Mapping[str, Any]]) -> str:
    several = [_star_weeks(panel) for panel in panels]
    longest = max(map(len, several), default=0)
    if longest < 3:
        return ""
    last = max(one[-1][0] for one in several if one)
    ranges = [(key, label, size) for key, label, size in (("1a", t("1 ano"), 52), ("3a", t("3 anos"), 156)) if longest > size * 1.15]
    ranges.append(("tudo", t("Desde o início"), longest))
    start, views = ranges[-1][0], []
    for key, label, size in ranges:
        since = (date.fromisoformat(last) - timedelta(weeks=size)).isoformat()
        cut = [[one for one in weeks if one[0] > since] for weeks in several]
        monthly = size > BY_MONTH
        total = [[(week, stars) for week, stars, _ in one] for one in cut]
        gained = [[(week, new) for week, _, new in one] for one in cut]
        if monthly:
            total, gained = ([_months(one, added) for one in lists] for lists, added in ((total, False), (gained, True)))
            # The last month is still open, and a piece of it looks like a fall.
            gained = [one[:-1] for one in gained]
        period = "month" if monthly else "week"
        gained_title = t("Estrelas novas por mês") if monthly else t("Estrelas por semana")

        def draw(lists: Sequence[Sequence[Any]], title: str, zero: bool) -> str:
            return f"<section><h4>{title}</h4>" + charts.time_chart(
                [{"name": name, "points": points} for name, points in zip(names, lists)],
                label=f"{title}, {label}", period=period, from_zero=zero) + "</section>"

        views.append(
            f'<div data-view="{key}"{"" if key == start else " data-off"}><div class="pair">'
            f'{draw(total, t("Total de estrelas"), True)}{draw(gained, gained_title, True)}</div></div>')
    buttons = "".join(
        f'<button type="button" data-range="{key}" aria-pressed="{"true" if key == start else "false"}">{_escape(label)}</button>'
        for key, label, _ in ranges)
    switch = f'<div class="ranges" role="group" aria-label="{t("Período")}">{buttons}</div>' if len(ranges) > 1 else ""
    without = [name for name, one in zip(names, several) if not one]
    note = t("Sem histórico de estrelas: {names}.", names=", ".join(without)) if without else ""
    return _tile("estrelas", t("Curva de estrelas"), note, f'<div data-ranges>{switch}{"".join(views)}</div>',
                 _details_note(str((panels[0].get("stars_curve") or {}).get("note") or "")), wide=True)


def tiles(names: Sequence[str], panels: Sequence[Mapping[str, Any]]) -> str:
    """The charts of the page of a project, with a line for each one."""

    def lines(chart: str, title: str, says: str, lists: Sequence[Sequence[Any]], **how: Any) -> str:
        if sum(any(value is not None for _, value in one) for one in lists) < 2:
            return ""
        return _tile(chart, title, says, charts.time_chart(
            [{"name": name, "points": points} for name, points in zip(names, lists)], label=title, **how))

    def weeks(panel: Mapping[str, Any]) -> list[Any]:
        activity = panel.get("activity") or {}
        return list(zip(activity.get("starts") or (), activity.get("weeks") or ()))[:-1]

    def months(panel: Mapping[str, Any], key: str) -> list[Any]:
        return [(str(one["month"]), one.get(key)) for one in reversed(panel.get("merged") or []) if not one.get("partial")]

    medians = [months(panel, "median") for panel in panels]
    in_days = max((float(value or 0) for one in medians for _, value in one), default=0) >= 72
    scale, suffix = (24.0, " d") if in_days else (1.0, " h")
    medians = [[(month, None if value is None else float(value) / scale) for month, value in one] for one in medians]
    out = _stars(names, panels)
    out += lines("ritmo", t("Commits por semana"), t("Quem está sendo escrito agora."), [weeks(panel) for panel in panels])
    out += lines("prs", t("Pull requests mesclados por mês"), t("Quanto entra no projeto a cada mês."),
                 [months(panel, "count") for panel in panels], period="month")
    out += lines("merge", t("Tempo até o merge"), t("A linha mais baixa responde mais rápido a quem contribui."), medians,
                 period="month", unit=lambda value: f"{_decimal(value)}{suffix}", axis_unit=suffix)
    people = "".join(
        f'<div><div class="split"><span>{_escape(name)}</span><span><b>{_escape(one["share_label"])}%</b> {_escape(one["top_contributor"])}</span></div>'
        f'{charts.meter(float(one["share"]))}</div>'
        for name, one in ((name, panel.get("concentration") or {}) for name, panel in zip(names, panels)) if one)
    if people:
        out += _tile("pessoas", t("Quem segura o projeto"), t("Quanto dos commits vem de uma pessoa só."), f'<div class="stack">{people}</div>')
    return f'<div class="tiles">{out}</div>'


def table(repos: Sequence[Mapping[str, Any]], rows: Sequence[Mapping[str, Any]]) -> str:
    """Number by number, with who leads each line."""
    heads = "".join(
        f'<th scope="col">{_escape(str(repo["full_name"]).partition("/")[2])}<div class="small muted">{_escape(str(repo["full_name"]).partition("/")[0])}</div></th>'
        for repo in repos)
    body = "".join(
        f'<tr><th scope="row">{_escape(row["label"])}</th>' + "".join(
            f'<td class="{"lead" if at in row["leaders"] else ""}">{_escape(cell)}</td>' for at, cell in enumerate(row["cells"])) + "</tr>"
        for row in rows)
    return (
        f'<h3 class="by-number">{t("Número a número")}</h3><div class="table-wrap"><table class="compare-table compare-many">'
        f'<thead><tr><th scope="col">{t("Métrica")}</th>{heads}</tr></thead>'
        f"<tbody>{_license_cells(repos)}</tr>{_language_cells(repos)}</tr>{_hardware_cells(repos)}{body}</tbody></table></div>")
