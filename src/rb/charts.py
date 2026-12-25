"""The time charts of the site, drawn on the server.

The marks stretch with the page, the text does not: the axes are HTML, so a
label has the same size on a phone and on a wide screen. Every chart has the
dates on one axis and the values on the other, a readout for the pointer and
the arrow keys, and the same numbers in a table. Time always runs from left
to right.
"""

from __future__ import annotations

import json
import math
from datetime import date, timedelta
from html import escape
from typing import Any, Callable, Mapping, Sequence

from . import numbers
from .i18n import is_english, t

# A point: the instant (ISO date or month), and the value or None.
Point = tuple[str, "float | None"]


def nice_ticks(low: float, high: float, count: int = 4) -> list[float]:
    """Round values that cover a range: 0, 20, 40, 60 and never 0, 17, 34."""
    span = high - low
    if span <= 0:
        return [low, low + 1]
    raw = span / count
    power = 10 ** math.floor(math.log10(raw))
    step = next(power * m for m in (1, 2, 2.5, 5, 10) if power * m >= raw * 0.999)
    start = math.floor(low / step + 1e-9) * step
    ticks = [start]
    while ticks[-1] < high - step * 1e-6:
        ticks.append(round(ticks[-1] + step, 10))
    return ticks


def tick_label(value: float, top: float, unit: str = "") -> str:
    """The number of an axis: short when the axis is in the thousands."""
    if top >= 1_000_000:
        short = value / 1_000_000
        suffix = "M" if is_english() else " mi"
    elif top >= 10_000:
        short = value / 1000
        suffix = "K" if is_english() else " mil"
    else:
        short, suffix = value, unit
    if not value:
        return f"0{unit}"
    whole = abs(short - round(short)) < 1e-6
    return (numbers.number(round(short)) if whole else numbers.decimal(short, 1)) + suffix


def _day(text: str) -> date:
    """The day of a point. A month or a year is its first day."""
    return date.fromisoformat((text + "-01-01"[len(text) - 4 :])[:10] if len(text) < 10 else text[:10])


def _time_ticks(days: Sequence[date]) -> list[tuple[date, str, bool]]:
    """The dates written under a chart: the day, the text, and whether it is
    one a small screen can skip."""
    first, last = days[0], days[-1]
    months = (last.year - first.year) * 12 + last.month - first.month
    if months < 2 and len(days) < 13:
        wanted = [days[0], days[-1]] if len(days) > 1 else [days[0]]
        return [(day, numbers.date(day.isoformat()), False) for day in wanted]
    if months > 40:
        every = max(1, math.ceil((last.year - first.year) / 8))
        years = [y for y in range(first.year, last.year + 1) if date(y, 1, 1) >= first]
        return [
            (date(y, 1, 1), str(y), bool(i % 2))
            for i, y in enumerate(years[::-1][::every][::-1])
        ]
    every = 1 if months <= 13 else 3 if months <= 24 else 6
    ticks = []
    year, month = first.year, first.month
    while (year, month) <= (last.year, last.month):
        day = date(year, month, 1)
        if day >= first.replace(day=1 if len(days) <= 13 else first.day) and (month - 1) % every == 0:
            ticks.append(day)
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    out = []
    for index, day in enumerate(ticks):
        name = numbers.month_name(day.isoformat())
        # The year is written under the month where it starts, and under the
        # first date.
        text = f"{name}\n{day.year}" if index == 0 or day.month == 1 else name
        out.append((day, text, bool((day.month - 1) % (3 * every))))
    return out


def time_chart(
    series: Sequence[Mapping[str, Any]],
    *,
    label: str,
    kind: str = "line",
    period: str = "week",
    unit: Callable[[float], str] | None = None,
    axis_unit: str = "",
    from_zero: bool = True,
    highlight: int = 0,
    running: bool = False,
    notes: Mapping[str, str] | None = None,
) -> str:
    """One chart of values over time.

    `series` is a list of `{"name", "points"}`, the points being `(instant,
    value)`. All the series share the dates and the scale. `highlight` is how
    many of the last closed bars are in the accent color; `running` says the
    last one is a period that has not finished.
    """
    stamps = sorted({stamp for one in series for stamp, _ in one["points"]}, key=_day)
    values = [v for one in series for _, v in one["points"] if v is not None]
    if not stamps or not values:
        return ""
    unit = unit or (lambda value: numbers.number(round(value)))
    low = 0.0 if from_zero else min(values)
    ticks = nice_ticks(low, max(max(values), low + 1e-9))
    bottom, top = ticks[0], ticks[-1]
    days = [_day(stamp) for stamp in stamps]
    count = len(stamps)

    def height_of(value: float) -> float:
        return (value - bottom) / (top - bottom) * 100

    spread = (days[-1] - days[0]).days or 1

    def left_of(day: date) -> float:
        """Where a date sits, in percent of the width."""
        if kind == "bar":
            # A bar sits in the middle of its slot, and so does its date.
            before = [i for i, one in enumerate(days) if one <= day]
            index = before[-1] if before else 0
            if period == "week" and before and index + 1 < count:
                index += (day - days[index]).days / 7
            return (index + 0.5) / count * 100
        return (day - days[0]).days / spread * 100

    grid = "".join(
        f'<i class="tc-grid" style="bottom:{height_of(tick):.2f}%">'
        f"<b>{escape(tick_label(tick, top, axis_unit))}</b></i>"
        for tick in ticks
    )
    by_series = [dict(one["points"]) for one in series]
    marks = []
    if kind == "bar":
        bars = []
        last_closed = count - 1 if running else count
        for index, stamp in enumerate(stamps):
            value = by_series[0].get(stamp) or 0
            state = (
                "running" if running and index == count - 1
                else "on" if not highlight or last_closed - highlight <= index < last_closed
                else "off"
            )
            bars.append(
                f'<s class="{state}"><u style="height:{height_of(value):.2f}%"></u></s>'
            )
        marks.append(f'<div class="tc-bars{" tc-bars--dense" if count > 80 else ""}">{"".join(bars)}</div>')
        peak = max(range(count), key=lambda i: by_series[0].get(stamps[i]) or 0)
        peak_value = by_series[0][stamps[peak]] or 0
        marks.append(
            f'<span class="tc-mark" style="left:{(peak + 0.5) / count * 100:.2f}%;'
            f'bottom:{height_of(peak_value):.2f}%"{_edge((peak + 0.5) / count * 100)}>'
            f"{escape(unit(peak_value))}</span>"
        )
    else:
        shapes = []
        for number, points in enumerate(by_series, 1):
            runs: list[list[tuple[float, float]]] = [[]]
            for stamp, day in zip(stamps, days):
                value = points.get(stamp)
                if value is None:
                    runs.append([])
                else:
                    runs[-1].append((left_of(day), 100 - height_of(value)))
            for run in filter(None, runs):
                path = "L".join(f"{x:.2f} {y:.2f}" for x, y in run)
                if len(series) == 1 and from_zero and len(run) > 1:
                    shapes.append(
                        f'<path class="area" d="M{path}L{run[-1][0]:.2f} 100L{run[0][0]:.2f} 100Z"/>'
                    )
                shapes.append(f'<path class="line s{number}" d="M{path}"/>')
            known = [(left_of(_day(s)), height_of(v)) for s, v in points.items() if v is not None]
            dots = known if len(known) <= 14 else known[-1:]
            marks += [
                f'<em class="tc-dot s{number}" style="left:{x:.2f}%;bottom:{y:.2f}%"></em>'
                for x, y in dots
            ]
        marks.insert(
            0,
            '<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">'
            f'{"".join(shapes)}</svg>',
        )

    when = {"week": _week_text, "month": numbers.month, "day": numbers.date_time, "year": str}[period]
    rows = []
    for index, stamp in enumerate(stamps):
        note = (notes or {}).get(stamp, "")
        if running and index == count - 1:
            note = t("em andamento")
        cells = [
            numbers.missing() if points.get(stamp) is None else unit(float(points[stamp]))
            for points in by_series
        ]
        x = (index + 0.5) / count * 100 if kind == "bar" else left_of(days[index])
        rows.append([round(x, 2), when(stamp), cells, note])

    names = [str(one.get("name") or "") for one in series]
    legend = ""
    if len(series) > 1:
        legend = '<p class="tc-legend">' + "".join(
            f'<span><i class="s{number}"></i>{escape(name)}</span>'
            for number, name in enumerate(names, 1)
        ) + "</p>"
    axis = "".join(
        f'<span{_edge(x) if len(text) > 9 else ""}{" data-minor" if minor else ""} style="left:{x:.2f}%">'
        f'{"<br>".join(map(escape, text.splitlines()))}</span>'
        for x, text, minor in ((left_of(day), text, minor) for day, text, minor in _time_ticks(days))
        if -0.5 <= x <= 100.5
    )
    head = "".join(f'<th scope="col">{escape(name)}</th>' for name in names)
    body = "".join(
        f'<tr><th scope="row">{escape(text)}{f" <small>{escape(note)}</small>" if note else ""}</th>'
        + "".join(f"<td>{escape(cell)}</td>" for cell in cells)
        + "</tr>"
        for _, text, cells, note in reversed(rows)
    )
    data = escape(json.dumps({"names": names, "rows": rows}, ensure_ascii=False), quote=True)
    return (
        f'{legend}<div class="tc" data-tc="{data}">'
        f'<div class="tc-plot" tabindex="0" role="group" aria-label="{escape(label, quote=True)}">'
        f'{grid}{"".join(marks)}<i class="tc-cross" hidden></i>'
        '<div class="tc-tip" role="status" hidden></div></div>'
        f'<div class="tc-x" aria-hidden="true">{axis}</div></div>'
        f'<details class="tc-table"><summary>{t("Ver os números em tabela")}</summary>'
        f'<div><table><thead><tr><th scope="col">{t("Período")}</th>{head}</tr></thead>'
        f"<tbody>{body}</tbody></table></div></details>"
    )


def _edge(left: float) -> str:
    """A label near the edge is pushed inside, so nothing is cut."""
    return ' data-edge="start"' if left < 5 else ' data-edge="end"' if left > 95 else ""


def _week_text(stamp: str) -> str:
    """A week, named by the day it starts."""
    return t("semana de {date}", date=numbers.date(stamp))


def sparkline(values: Sequence[float]) -> str:
    """A shape without numbers, beside a number that has them."""
    values = [float(value) for value in values]
    if len(values) < 3 or max(values) <= 0:
        return ""
    top = max(values)
    path = "L".join(
        f"{index / (len(values) - 1) * 100:.1f} {30 - value / top * 28:.1f}"
        for index, value in enumerate(values)
    )
    return (
        '<svg class="spark" viewBox="0 0 100 31" preserveAspectRatio="none" aria-hidden="true">'
        f'<path class="line s1" d="M{path}"/></svg>'
    )


def meter(share: float, tone: str = "accent") -> str:
    """A share of a whole, from 0 to 100."""
    return (
        f'<span class="meter" data-tone="{tone}" aria-hidden="true">'
        f'<i style="width:{max(0.0, min(100.0, share)):.1f}%"></i></span>'
    )


def week_starts(last: str, count: int) -> list[str]:
    """The Sundays of the last `count` weeks, the last one holding `last`."""
    day = _day(last)
    sunday = day - timedelta(days=(day.weekday() + 1) % 7)
    return [(sunday - timedelta(weeks=count - 1 - i)).isoformat() for i in range(count)]


def added_up(weeks: Sequence[tuple[str, int]], period: str) -> list[Point]:
    """The weeks added up in the month or the year each one starts in."""
    size = {"month": 7, "year": 4}[period]
    totals: dict[str, float] = {}
    for week, value in weeks:
        totals[str(week)[:size]] = totals.get(str(week)[:size], 0) + int(value)
    return sorted(totals.items())
