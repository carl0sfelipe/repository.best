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
from .templates import _escape, _layout, _repo_path, hire_note, og_image_url

# Resolved from this file, so that the working directory does not matter.
FUSIONS_PATH = Path(__file__).resolve().parents[2] / "data" / "contrib" / "fusions"

CONTRIBUTING_URL = (
    "https://github.com/carl0sfelipe/repository.best/blob/master/CONTRIBUTING.md"
)

STATUS_NAMES = {"idea": "ideia", "working": "funcionando"}


def load_fusions(path: Path = FUSIONS_PATH) -> list[dict[str, Any]]:
    """Every fusion, the working ones first, each with its slug."""
    fusions = [
        {"slug": file.stem, **json.loads(file.read_text(encoding="utf-8"))}
        for file in sorted(Path(path).glob("*.json"))
    ]
    return sorted(fusions, key=lambda fusion: fusion["status"] != "working")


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
<p class="small muted">{t("Uma ideia ainda não foi testada: ela foi escrita com base na documentação dos dois projetos. Funcionando quer dizer que há uma prova.")}</p>
</section>
<section>{listing}</section>
<section>
<h2>{t("Conhece outra?")}</h2>
<p><a class="btn" href="{CONTRIBUTING_URL}">{t("Proponha uma fusão")}</a></p>
{hire_note()}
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
        status = STATUS_NAMES.get(str(fusion["status"]), t("ideia"))
        cards.append(
            f'<div class="card"><h3>{_escape(words(fusion, "intent"))}</h3>'
            + (f'<p>{_escape(words(fusion, "makes"))}</p>' if fusion.get("makes") else "")
            + f'<p>{pair}</p><p class="meta"><span class="badge{" badge--ok" if fusion["status"] == "working" else ""}">{_escape(t(status))}</span>{link}</p><details class="brief"><summary>{t("Como juntar")}</summary><p>{_escape(words(fusion, "how"))}</p></details></div>'
        )
    return f'<div class="grid-2">{"".join(cards)}</div>' if cards else ""
