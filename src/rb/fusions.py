"""The fusions the community proposed: two repositories that cover one intent.

The engine computes a FUSION verdict from the words of the catalog. The
fusions of this module are different: a person or an agent wrote down how the
two projects connect. Each one is a file of `data/contrib/fusions`, checked by
`bin/contrib.py validate` before it is merged.
"""

import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from .i18n import is_english, t
from .kit import fusion_brief
from .templates import _escape, _layout, _repo_path, hire_note, og_image_url

# Resolved from this file, so that the working directory does not matter.
FUSIONS_PATH = Path(__file__).resolve().parents[2] / "data" / "contrib" / "fusions"

CONTRIBUTING_URL = (
    "https://github.com/carl0sfelipe/repository.best/blob/master/CONTRIBUTING.md"
)

STATUS_NAMES = {"idea": "ideia", "working": "validada", "starter-kit": "starter kit"}
ORDER = ("starter-kit", "working", "idea")


def load_fusions(path: Path = FUSIONS_PATH) -> list[dict[str, Any]]:
    """Every fusion, the ones ready to use first, each with its slug."""
    fusions = [
        {"slug": file.stem, **json.loads(file.read_text(encoding="utf-8"))}
        for file in sorted(Path(path).glob("*.json"))
    ]
    return sorted(fusions, key=lambda fusion: ORDER.index(fusion["status"]))


def words(fusion: Mapping[str, Any], field: str) -> str:
    """A text of a fusion in the language of the reader, when it has one."""
    return str((not is_english() and fusion.get(f"{field}_pt")) or fusion[field])


def render_fusions(fusions: Sequence[Mapping[str, Any]], base_url: str = "") -> str:
    """The page of the fusions."""
    listing = fusion_cards(fusions) or f'<p class="muted">{t("Nenhuma fusão proposta ainda.")}</p>'
    body = f"""
<section>
<h1>{t("Fusões")}</h1>
<p class="lead">{t("Dois projetos abertos que, juntos, viram algo que nenhum dos dois é sozinho.")}</p>
<p class="small muted">{t("Ideia: escrita com base na documentação dos dois projetos, ainda sem teste. Validada: há uma prova pública de que funciona. Starter kit: além da prova, há um modelo pronto para copiar.")}</p>
</section>
<section>{listing}</section>
<section>
<h2>{t("Conhece outra?")}</h2>
<p><a class="btn" href="{CONTRIBUTING_URL}">{t("Proponha uma fusão")}</a></p>
</section>
"""
    return _layout(
        t("Fusões de projetos open source - repository.best"),
        body,
        description=t("Pares de projetos open source que juntos viram produtos novos."),
        og_url=(base_url + "/fusions") if base_url else "",
        og_image=og_image_url(base_url),
    )


def fusions_with(full_name: str, fusions: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """The fusions one project is part of."""
    return [fusion for fusion in fusions if full_name in fusion["repos"]]


def _recipe(fusion: Mapping[str, Any]) -> str:
    """How to run the fusion: the request for a coding agent, or somebody to do it."""
    text = fusion_brief(words(fusion, "intent"), fusion["repos"], words(fusion, "how"), str(fusion["status"]), str(fusion.get("kit") or ""))
    return (
        f'<div class="recipe"><h4>{t("Como executar")}</h4>'
        f'<button class="btn btn--sm" type="button" data-copy="{_escape(text)}" data-toast="{_escape(t("Texto copiado"))}">{t("Copiar o pedido para o agente")}</button>'
        f'<details class="brief"><summary>{t("Ver o texto antes")}</summary><pre>{_escape(text)}</pre></details>'
        f'{hire_note(t("Prefere receber pronto?"))}</div>')


def fusion_cards(fusions: Sequence[Mapping[str, Any]]) -> str:
    """Fusions as cards: what comes out, of which two, and how."""
    cards = []
    for fusion in fusions:
        pair = " + ".join(
            f'<a href="{_escape(_repo_path(repo))}">{_escape(repo)}</a>' for repo in fusion["repos"]
        )
        proof = str(fusion.get("proof") or "")
        link = (
            f' <a class="small" href="{_escape(proof)}" rel="nofollow noopener ugc">{t("ver a prova")}</a>'
            if proof.startswith("https://")
            else ""
        )
        template = str(fusion.get("kit") or "")
        if template.startswith("https://"):
            link += f' <a class="small" href="{_escape(template)}" rel="nofollow noopener ugc">{t("abrir o starter kit")}</a>'
        status = STATUS_NAMES.get(str(fusion["status"]), t("ideia"))
        cards.append(
            f'<div class="card"><h3>{_escape(words(fusion, "intent"))}</h3>'
            + (f'<p>{_escape(words(fusion, "makes"))}</p>' if fusion.get("makes") else "")
            + f'<p>{pair}</p><p class="meta"><span class="badge{"" if fusion["status"] == "idea" else " badge--ok"}">{_escape(t(status))}</span>{link}</p><details class="brief"><summary>{t("Como juntar")}</summary><p>{_escape(words(fusion, "how"))}</p></details>{_recipe(fusion)}</div>'
        )
    return f'<div class="grid-2">{"".join(cards)}</div>' if cards else ""


def fusion_lines(fusions: Sequence[Mapping[str, Any]]) -> str:
    """Fusions in few words, for the home: the page of the fusions has the rest."""
    return '<div class="grid-3">' + "".join(
        f'<a class="card pick-card" href="/fusions"><strong>{_escape(words(one, "makes" if one.get("makes") else "intent"))}</strong>'
        f'<span class="small muted">{" + ".join(_escape(repo.partition("/")[2]) for repo in one["repos"])}</span></a>'
        for one in fusions) + "</div>" if fusions else ""
