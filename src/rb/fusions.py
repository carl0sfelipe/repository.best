"""The fusions the community proposed: two repositories that cover one intent.

The engine computes a FUSION verdict from the words of the catalog. The
fusions of this module are different: a person or an agent wrote down how the
two projects connect. Each one is a file of `data/contrib/fusions`, checked by
`bin/contrib.py validate` before it is merged.
"""

import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from .templates import _escape, _layout, _repo_path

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


def render_fusions(fusions: Sequence[Mapping[str, Any]], base_url: str = "") -> str:
    """The page of the fusions."""
    cards = []
    for fusion in fusions:
        pair = " + ".join(
            f'<a href="{_escape(_repo_path(repo))}">{_escape(repo)}</a>' for repo in fusion["repos"]
        )
        proof = str(fusion.get("proof") or "")
        link = (
            f' · <a href="{_escape(proof)}" rel="nofollow noopener ugc">ver a prova</a>'
            if proof.startswith("https://")
            else ""
        )
        status = STATUS_NAMES.get(str(fusion["status"]), "ideia")
        cards.append(
            f'<div class="card"><h2>{_escape(fusion["intent"])}</h2>'
            f"<p>{pair}</p><p>{_escape(fusion['how'])}</p>"
            f'<p class="small muted">{_escape(status)}{link}</p></div>'
        )
    listing = "".join(cards) or '<p class="muted">Nenhuma fusão proposta ainda.</p>'
    body = f"""
<section>
<h1>Fusões da comunidade</h1>
<p class="lead">Dois projetos abertos que, juntos, resolvem o que nenhum dos dois resolve sozinho.</p>
<div class="grid" style="gap:.6rem">{listing}</div>
</section>
<section>
<h2>Conhece outra?</h2>
<p><a class="btn" href="{CONTRIBUTING_URL}">Proponha uma fusão</a></p>
</section>
"""
    return _layout(
        "Fusões da comunidade - repository.best",
        body,
        description="Pares de projetos open source que funcionam juntos.",
        og_url=(base_url + "/fusions") if base_url else "",
        og_image=(base_url.rstrip("/") + "/og.png") if base_url else "",
    )
