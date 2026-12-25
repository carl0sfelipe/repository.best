"""What a project needs to run, and which AI model fits the machine.

The needs come from `data/seed/hardware.json`: each number was said by the
author of the project, and carries the sentence and the page it is in. What
the author did not say is told as not said, and never estimated.

The models come from `data/model-picks.json`, a copy of what bestmodel.run
answers for common machines, so that a visit does not wait for its API.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping, Sequence

from . import numbers
from .bestmodel import CAPTURE_URL, HARDWARE_URL, SOURCE_SITE
from .i18n import t

DATA = Path(__file__).resolve().parents[2] / "data"
AMOUNTS = ("ram_min", "ram_rec", "vram_min", "vram_rec", "disk")


@lru_cache(maxsize=1)
def _needs() -> dict[str, Any]:
    path = DATA / "seed" / "hardware.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


@lru_cache(maxsize=1)
def _picks() -> dict[str, Any]:
    path = DATA / "model-picks.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def needs_of(name: str) -> dict[str, Any] | None:
    """What the author said, or None when the project was not read."""
    return (_needs().get("repos") or {}).get(str(name))


def picks_model(needs: Mapping[str, Any] | None) -> bool:
    """The person chooses the language model that this project uses."""
    ai = (needs or {}).get("ai") or {}
    return ai.get("model") == "choose" and "chat" in (ai.get("tasks") or [])


def size(gb: float) -> str:
    """4 GB, 1,5 GB or 512 MB, in the way of the reader."""
    if gb < 1:
        return f"{round(gb * 1024)} MB"
    return f"{numbers.number(int(gb)) if float(gb).is_integer() else numbers.decimal(gb, 1)} GB"


def _range(needs: Mapping[str, Any], kind: str) -> str:
    low, high = needs.get(f"{kind}_min"), needs.get(f"{kind}_rec")
    if low and high and high["gb"] > low["gb"]:
        return t("mínimo {low}, recomendado {high}", low=size(low["gb"]), high=size(high["gb"]))
    if low:
        return t("mínimo {low}", low=size(low["gb"]))
    return t("recomendado {high}", high=size(high["gb"])) if high else ""


def _card(needs: Mapping[str, Any]) -> str:
    gpu = needs.get("gpu")
    if gpu:
        return t("obrigatória") if gpu["need"] == "required" else t("opcional")
    if needs.get("no_gpu_word"):
        return t("a documentação não pede")
    return ""


def badges(name: str) -> list[str]:
    """The needs that decide a choice, in few words, for the lists."""
    needs = needs_of(name) or {}
    out = []
    if (needs.get("gpu") or {}).get("need") == "required":
        out.append(t("pede placa de vídeo"))
    elif needs.get("ram_min"):
        out.append(t("{size} de RAM", size=size(needs["ram_min"]["gb"])))
    if picks_model(needs):
        out.append(t("aceita IA local"))
    return out


def cells(names: Sequence[str]) -> list[tuple[str, list[str]]]:
    """The rows of the comparison. A row nobody has an answer for stays out."""
    every = [needs_of(name) or {} for name in names]
    rows = [(t("Memória (RAM)"), [_range(one, "ram") for one in every]),
            (t("Memória da placa (VRAM)"), [_range(one, "vram") for one in every]),
            (t("Placa de vídeo"), [_card(one) if one.get("gpu") else "" for one in every])]
    return [(label, [one or numbers.missing() for one in row]) for label, row in rows if any(row)]


def facts(name: str) -> dict[str, Any] | None:
    """The same, for an agent. A null was not said by the author."""
    needs = needs_of(name)
    if needs is None:
        return None
    ai = needs.get("ai") or {}
    said = [needs[key] for key in (*AMOUNTS, "gpu", "ai") if needs.get(key)]
    return {
        **{f"{key}_gb": (needs.get(key) or {}).get("gb") for key in AMOUNTS},
        "gpu": (needs.get("gpu") or {}).get("need"),
        "local_ai": {"model": ai["model"], "need": ai["need"], "tasks": ai["tasks"]} if ai else None,
        "sources": sorted({one["url"] for one in said}), "read_at": _needs().get("read_at"),
    }


def _words(quote: str) -> str:
    """A line of markdown, as a person reads it."""
    from .templates import plain_text

    quote = re.sub(r"!?\[([^\]]*)\]\([^)]*\)?", r"\1", quote)
    return plain_text(re.sub(r"<[^>]*>|[*`]+|^#+\s*|(?<=\s)__|__(?=\s)", "", quote)).strip(" |:-") or quote


def _models() -> str:
    """The model for each common machine, as bestmodel.run lists it."""
    from .model_widget import rig_label
    from .templates import _date, _escape

    book = _picks()
    if not book.get("machines"):
        return ""
    rows = "".join(
        f'<tr><th scope="row">{_escape(rig_label(one["gpu"]))}<br><span class="small muted">{_escape(size(one["vram_gib"]))}</span></th>'
        f'<td><a href="{_escape(SOURCE_SITE + one["path"])}" rel="noopener">{_escape(one["model"].split("/")[-1])}</a>'
        f'<br><span class="small muted">{t("1 bit") if one["bits"] == 1 else t("{bits} bits", bits=one["bits"])}</span></td>'
        f'<td>{_escape(numbers.decimal(one["vram_peak_gib"], 1))} GB'
        f'<br><span class="small muted">{_escape(numbers.number(round(one["tok_s"])))} tokens/s</span></td></tr>'
        for one in book["machines"])
    return (
        f'<h3>{t("Qual modelo de IA cabe na sua máquina")}</h3>'
        f'<p class="small muted">{t("Aqui o modelo é você quem escolhe. Ele usa memória além da que o projeto pede.")}</p>'
        f'<div class="table-wrap"><table class="compare-table compare-many"><thead><tr><th scope="col">{t("Máquina")}</th><th scope="col">{t("Modelo")}</th>'
        f'<th scope="col">{t("Memória e velocidade")}</th></tr></thead><tbody>{rows}</tbody></table></div>'
        f'<p class="small muted">{t("O primeiro da lista do bestmodel.run para texto em cada máquina, com medições da comunidade até {day}.", day=_escape(_date(book["snapshot_at"])))} '
        f'<a href="#modelo-local">{t("Ver para outra máquina")}</a></p>')


def section(name: str, piece: bool = False, needs: Mapping[str, Any] | None = None) -> str:
    """What it needs to run, on the page of the project."""
    from .templates import _date, _escape

    needs = needs_of(name) if needs is None else needs
    if needs is None:
        return ""
    said = [(key, needs[key]) for key in (*AMOUNTS, "gpu", "ai") if needs.get(key)]
    if not said and piece:
        return ""  # a library runs inside something else
    ai = needs.get("ai") or {}
    rows = [(t("Memória (RAM)"), _range(needs, "ram") or t("o autor não informa")),
            (t("Placa de vídeo"), _card(needs) or t("citada na documentação, sem dizer se é obrigatória")),
            (t("Memória da placa (VRAM)"), _range(needs, "vram")),
            (t("Espaço em disco"), size(needs["disk"]["gb"]) if needs.get("disk") else "")]
    if ai:
        must = ai["need"] == "required"
        rows.append((t("IA no seu computador"), (
            (t("precisa de um modelo, à sua escolha") if must else t("opcional, com o modelo que você escolher")) if ai["model"] == "choose"
            else (t("traz o próprio modelo") if must else t("opcional, com modelo próprio")))))
    quotes = ""
    if said:
        lines, seen = [], set()
        for _key, one in said:
            if one["quote"] not in seen:
                seen.add(one["quote"])
                lines.append(f'<li>“{_escape(_words(one["quote"]))}” <a href="{_escape(one["url"])}" rel="noopener nofollow">{t("fonte")}</a></li>')
        quotes = f'<details style="margin:.8rem 0"><summary class="small">{t("As frases do autor")}</summary><ul class="small">{"".join(lines)}</ul></details>'
    more = ""
    if picks_model(needs):
        more = _models()
    elif ai or needs.get("vram_min") or needs.get("vram_rec"):
        more = (f'<p class="small muted">{t("Já rodou na sua máquina?")} <a href="{_escape(CAPTURE_URL)}" rel="noopener">{t("Conte a velocidade no bestmodel.run")}</a>. '
                f'<a href="{_escape(HARDWARE_URL)}" rel="noopener">{t("Ver as máquinas já medidas")}</a>.</p>')
    return (
        f'<section id="requisitos"><h2>{t("O que precisa para rodar")}</h2><div class="card" style="margin-top:.8rem"><dl class="meta">'
        + "".join(f"<dt>{label}</dt><dd>{_escape(value)}</dd>" for label, value in rows if value)
        + f'</dl>{quotes}<p class="small muted" style="margin:.8rem 0">{t("Lido no README e nas páginas de instalação em {day}. O que o autor não escreveu não é estimado aqui.", day=_escape(_date(str(_needs().get("read_at") or ""))))}</p>'
        + f"{more}</div></section>")
