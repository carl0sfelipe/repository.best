"""The number and date formats of the pages, in the two languages.

In Portuguese a number reads `66.200` and a date reads `17/11/2026`; in
English they read `66,200` and `Nov 17, 2026`. The exact value stays available in the `title`
of the element, for whoever wants the raw figure.
"""

from .i18n import is_english, t

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
MONTHS_PT = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")


def br_number(value: object) -> str:
    """A number the Brazilian way: 66200 becomes 66.200."""
    try:
        number = int(str(value))
    except (TypeError, ValueError):
        return ""
    return f"{number:,}".replace(",", ".")


def br_decimal(value: float, places: int = 1) -> str:
    """A decimal the Brazilian way: 1.25 becomes 1,3 and 14771.3 becomes 14.771,3."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ""
    whole, _, fraction = f"{number:.{places}f}".partition(".")
    whole = f"{int(whole):,}".replace(",", ".")
    return f"{whole},{fraction}"


def br_date(value: object) -> str:
    """An ISO instant as a Brazilian date: 2026-11-17T21:33:06Z becomes 17/11/2026."""
    text = str(value or "")
    if len(text) >= 10 and text[4:5] == "-" and text[7:8] == "-":
        return f"{text[8:10]}/{text[5:7]}/{text[0:4]}"
    return text


def br_date_time(value: object) -> str:
    """An ISO instant as a Brazilian date and time: 17/11/2026 21:33."""
    text = str(value or "")
    if len(text) >= 16 and text[4:5] == "-" and text[7:8] == "-" and text[10:11] in ("T", " "):
        return f"{br_date(text)} {text[11:16]}"
    return br_date(text)


def br_month(value: object) -> str:
    """A month as `MM/AAAA`: 2026-10 becomes 10/2026."""
    text = str(value or "")
    if len(text) >= 7 and text[4:5] == "-":
        return f"{text[5:7]}/{text[0:4]}"
    return text


def en_number(value: object) -> str:
    """A number the English way: 66200 becomes 66,200."""
    try:
        return f"{int(str(value)):,}"
    except (TypeError, ValueError):
        return ""


def en_decimal(value: object, places: int = 1) -> str:
    """A decimal the English way: 14771.3 becomes 14,771.3."""
    try:
        return f"{float(value):,.{places}f}"
    except (TypeError, ValueError):
        return ""


def _month_name(text: str) -> str:
    """The short name of the month of an ISO date, or nothing."""
    digits = text[5:7]
    return MONTHS[int(digits) - 1] if digits.isdigit() and 1 <= int(digits) <= 12 else ""


def en_date(value: object) -> str:
    """An ISO instant as an English date: Nov 17, 2026."""
    text = str(value or "")
    if len(text) >= 10 and text[4] == "-" and text[7] == "-" and text[8:10].isdigit() and _month_name(text):
        return f"{_month_name(text)} {int(text[8:10])}, {text[:4]}"
    return text


def en_date_time(value: object) -> str:
    """An ISO instant as an English date and time: Nov 17, 2026 21:33."""
    text = str(value or "")
    if len(text) >= 16 and text[10] in "T ":
        return f"{en_date(text)} {text[11:16]}"
    return en_date(text)


def en_month(value: object) -> str:
    """A month in English: 2026-10 becomes Oct 2026."""
    text = str(value or "")
    if len(text) >= 7 and text[4] == "-" and _month_name(text):
        return f"{_month_name(text)} {text[:4]}"
    return text


def number(value: object) -> str:
    """A number in the language of the reader."""
    return en_number(value) if is_english() else br_number(value)


def decimal(value: object, places: int = 1) -> str:
    """A decimal in the language of the reader."""
    return en_decimal(value, places) if is_english() else br_decimal(value, places)


def date(value: object) -> str:
    """A date in the language of the reader."""
    return en_date(value) if is_english() else br_date(value)


def date_time(value: object) -> str:
    """A date and a time in the language of the reader."""
    return en_date_time(value) if is_english() else br_date_time(value)


def month(value: object) -> str:
    """A month in the language of the reader."""
    return en_month(value) if is_english() else br_month(value)


def month_name(value: object) -> str:
    """The short name of the month of an ISO date, in the language of the reader."""
    english = _month_name(str(value or ""))
    if is_english() or not english:
        return english
    return MONTHS_PT[MONTHS.index(english)]


def missing() -> str:
    """What a table says when there is no number: never a zero."""
    return t("n/d")
