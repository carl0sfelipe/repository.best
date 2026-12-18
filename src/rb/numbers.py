"""The number and date formats of the pages, in the Brazilian way.

The directory is written in Portuguese, so a number reads `66.200` and a
date reads `17/11/2026`. The exact value stays available in the `title`
of the element, for whoever wants the raw figure.
"""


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
