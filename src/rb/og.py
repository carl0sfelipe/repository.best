"""The picture of a shared link: one project, or some of them side by side.

Everything drawn here is read from the catalog and from the collection of the
numbers. What was not measured is drawn as missing, never as zero.
"""

import io
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping, Sequence

from PIL import Image, ImageDraw, ImageFont

from . import numbers
from .i18n import is_english, t
from .templates import _about, _license_text

WIDTH, HEIGHT, EDGE = 1200, 630, 72
FONTS = Path(__file__).resolve().parents[2] / "static" / "fonts"
PAPER, INK, SOFT, LINE, ACCENT, TILE = "#0f1014", "#f4f5f8", "#a2a6b3", "#2a2d38", "#8197ff", "#191b22"

# (owner/name, stars, license, commits per year), already in words.
Row = tuple[str, str, str, str]


@lru_cache(maxsize=64)
def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / f"LiberationSans-{'Bold' if bold else 'Regular'}.ttf"), size)


def _fit(text: str, width: int, size: int, least: int, bold: bool = True) -> tuple[str, ImageFont.FreeTypeFont]:
    """The text in the largest size that fits, cut only at the smallest one."""
    while size > least and _font(size, bold).getlength(text) > width:
        size -= 2
    font = _font(size, bold)
    if font.getlength(text) > width:
        while text and font.getlength(text + "…") > width:
            text = text[:-1]
        text += "…"
    return text, font


def _lines(text: str, font: ImageFont.FreeTypeFont, width: int, most: int) -> list[str]:
    """The text in at most `most` lines, cut between words."""
    lines, line = [], ""
    for word in text.split():
        longer = f"{line} {word}".strip()
        if font.getlength(longer) <= width:
            line = longer
            continue
        lines.append(line)
        line = word
        if len(lines) == most:
            lines[-1] = lines[-1].rstrip(" ,.;:") + "…"
            return lines
    return [*lines, line] if line else lines


def _paper() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    """The empty card, with the mark of the directory."""
    card = Image.new("RGB", (WIDTH, HEIGHT), PAPER)
    draw = ImageDraw.Draw(card)
    draw.rectangle((0, 0, WIDTH, 10), fill="#4c6ef5")
    draw.rounded_rectangle((EDGE, 58, EDGE + 52, 110), 14, fill="#5d6bf0")
    for x in (EDGE + 20, EDGE + 32):
        draw.ellipse((x - 10, 74, x + 10, 94), outline="white", width=4)
    draw.text((EDGE + 70, 84), "repository.best", font=_font(32, True), fill=INK, anchor="lm")
    return card, draw


def _png(card: Image.Image) -> bytes:
    out = io.BytesIO()
    card.convert("P", palette=Image.Palette.ADAPTIVE, colors=128).save(out, "PNG", optimize=True)
    return out.getvalue()


@lru_cache(maxsize=256)
def _repo_card(row: Row, about: str, words: tuple[str, str, str], language: str) -> bytes:
    card, draw = _paper()
    owner, _, name = row[0].partition("/")
    inside = WIDTH - 2 * EDGE
    draw.text((EDGE, 176), _fit(f"{owner}/", inside, 36, 24, False)[0], font=_font(36), fill=SOFT, anchor="lm")
    title, font = _fit(name, inside, 92, 44)
    draw.text((EDGE, 242), title, font=font, fill=INK, anchor="lm")
    for number, line in enumerate(_lines(about, _font(32), inside, 2)):
        draw.text((EDGE, 330 + 44 * number), line, font=_font(32), fill=SOFT, anchor="lm")
    wide = (inside - 40) // 3
    for number, (label, value) in enumerate(zip(words, row[1:])):
        x = EDGE + number * (wide + 20)
        draw.rounded_rectangle((x, 424, x + wide, 562), 20, fill=TILE, outline=LINE, width=2)
        shown, font = _fit(value, wide - 52, 50, 24)
        draw.text((x + 26, 472), shown, font=font, fill=INK, anchor="lm")
        draw.text((x + 26, 526), label, font=_font(26), fill=SOFT, anchor="lm")
    return _png(card)


@lru_cache(maxsize=256)
def _compare_card(rows: tuple[Row, ...], title: str, words: tuple[str, str, str], language: str) -> bytes:
    card, draw = _paper()
    draw.text((WIDTH - EDGE, 84), title, font=_font(32), fill=SOFT, anchor="rm")
    # The right edge of each column of numbers.
    columns = (690, 910, WIDTH - EDGE)
    for x, label in zip(columns, words):
        draw.text((x, 176), label, font=_font(24), fill=SOFT, anchor="rm")
    high = min(180, 390 // len(rows))
    for number, (name, *values) in enumerate(rows):
        top = 200 + high * number
        middle = top + high // 2
        draw.line((EDGE, top, WIDTH - EDGE, top), fill=LINE, width=2)
        owner, _, short = name.partition("/")
        size = 54 if len(rows) == 2 else 42 if len(rows) == 3 else 32
        shown, font = _fit(short, 410, size, 22)
        draw.text((EDGE, middle - (12 if high > 90 else 10)), shown, font=font, fill=ACCENT, anchor="lm")
        draw.text((EDGE, middle + (34 if high > 120 else 24 if high > 90 else 20)), _fit(owner, 410, 24, 20, False)[0],
                  font=_font(24 if high > 90 else 20), fill=SOFT, anchor="lm")
        for x, value, room in zip(columns, values, (190, 200, 190)):
            text, font = _fit(value, room, 38 if len(rows) < 4 else 30, 18)
            draw.text((x, middle), text, font=font, fill=INK, anchor="rm")
    return _png(card)


def _row(repo: Mapping[str, Any], pace: str) -> Row:
    return (str(repo["full_name"]), numbers.number(repo.get("stars") or 0), t("própria") if repo.get("license_spdx") == "NOASSERTION" else _license_text(repo.get("license_spdx")),
            pace or numbers.missing())


def _words() -> tuple[str, str, str]:
    return t("Estrelas"), t("Licença"), t("Commits por ano")


def repo_card(repo: Mapping[str, Any], pace: str) -> bytes:
    """One project. `pace` is its commits in a year, as text, or nothing."""
    return _repo_card(_row(repo, pace), _about(repo, 200), _words(), "en" if is_english() else "pt")


def compare_card(repos: Sequence[Mapping[str, Any]], paces: Sequence[str]) -> bytes:
    """Two to five projects, one on each line."""
    return _compare_card(tuple(map(_row, repos, paces)), t("Lado a lado"), _words(), "en" if is_english() else "pt")
