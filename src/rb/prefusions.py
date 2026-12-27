"""The pre-fusions: the study made before anybody writes code.

A fusion says how two projects connect. A pre-fusion comes earlier and answers
a harder question: is there anything to build at all? It puts two to four
projects side by side, with what is good and what is bad about each one, a link
for each statement, and one of four answers: use one as it is, use one and add
what is missing, join them, or start from zero.

Each one is a file of `data/contrib/prefusions`, checked by `bin/contrib.py
validate`. The research is made by the agent of a person, so the directory pays
for no model. The numbers are not in the file: they come from the catalog.
"""

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping, Sequence
from urllib.parse import urlsplit

from . import numbers
from .i18n import is_english, t
from .kit import prefusion_brief
from .search import tokenize
from .templates import _escape, _layout, _repo_path, og_image_url

PREFUSIONS_PATH = Path(__file__).resolve().parents[2] / "data" / "contrib" / "prefusions"

# How each answer is called, and the color it has on the pages.
VERDICTS = {
    "adopt": ("Use pronto", "match"),
    "extend": ("Use e complete", "match"),
    "fuse": ("Vale juntar", "fusion"),
    "build": ("Vale criar do zero", "gap"),
}
FACTS = ("license", "stars", "contributors", "top_contributor_share_pct", "commits_last_4_weeks", "last_release_at")


@lru_cache(maxsize=4)
def _read(path: Path, stamp: tuple[tuple[str, int], ...]) -> tuple[dict[str, Any], ...]:
    found = [{"slug": Path(name).stem, **json.loads((path / name).read_text(encoding="utf-8"))} for name, _ in stamp]
    return tuple(sorted(found, key=lambda one: one["checked"], reverse=True))


def load_prefusions(path: Path = PREFUSIONS_PATH) -> list[dict[str, Any]]:
    """Every pre-fusion, the newest study first, each with its slug."""
    path = Path(path)
    return list(_read(path, tuple((file.name, file.stat().st_mtime_ns) for file in sorted(path.glob("*.json")))))


def said(one: Mapping[str, Any], field: str) -> str:
    """A text in the language of the reader, when it has one."""
    return str((not is_english() and one.get(f"{field}_pt")) or one[field])


def prefusions_with(full_name: str, every: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """The pre-fusions that studied one project."""
    return [one for one in every if full_name in one["repos"]]


def matching(every: Sequence[Mapping[str, Any]], query: str = "", limit: int = 5) -> list[dict[str, Any]]:
    """The studies about a request, the closest first, with every point and its source."""
    asked = set(tokenize(query or ""))

    def common(one: Mapping[str, Any]) -> int:
        text = f'{one["question"]} {one.get("question_pt") or ""} {" ".join(one["repos"])}'
        return len(asked & set(tokenize(text.replace("/", " "))))

    ranked = [(common(one), one) for one in every]
    if asked:
        ranked = sorted((pair for pair in ranked if pair[0]), key=lambda pair: -pair[0])
    return [{key: value for key, value in _without_portuguese(one).items()} for _, one in ranked[:max(1, limit)]]


def _without_portuguese(value: Any) -> Any:
    """The study for an agent: one language is enough."""
    if isinstance(value, Mapping):
        return {key: _without_portuguese(inner) for key, inner in value.items() if not str(key).endswith("_pt")}
    return [_without_portuguese(inner) for inner in value] if isinstance(value, list) else value


def _seal(one: Mapping[str, Any]) -> str:
    name, color = VERDICTS[one["verdict"]]
    badge = {"match": " badge--ok", "fusion": "", "gap": " badge--cat"}[color]
    return f'<span class="badge{badge}">{_escape(t(name))}</span>'


def _link(repo: str) -> str:
    return f'<a href="{_escape(_repo_path(repo))}">{_escape(repo)}</a>'


def prefusion_cards(every: Sequence[Mapping[str, Any]]) -> str:
    """Pre-fusions as cards: the question, the answer, and the projects."""
    cards = "".join(
        f'<div class="card"><h3><a href="/pre-fusions/{_escape(one["slug"])}">{_escape(said(one, "question"))}</a></h3>'
        f'<p class="meta">{_seal(one)} <span class="small muted">{t("Estudado em {date}", date=numbers.date(one["checked"]))}</span></p>'
        f'<p>{" × ".join(_link(repo) for repo in one["repos"])}</p></div>'
        for one in every)
    return f'<div class="grid-2">{cards}</div>' if cards else ""


def _ask(question: str = "", repos: Sequence[str] = ("", "")) -> str:
    """The form that writes the request for an agent."""
    names = "".join(
        f'<label class="small">{t("Projeto {n}", n=n)}<input name="repo" value="{_escape(repo)}" placeholder="owner/name" autocapitalize="off" autocorrect="off" spellcheck="false"></label>'
        for n, repo in enumerate((list(repos) + ["", ""])[:max(2, len(repos))], 1))
    return (
        '<form class="card prefusion-form" action="/pre-fusions/new" method="get">'
        f'<label class="small">{t("O que você quer ter")}<input name="question" required minlength="10" maxlength="160" value="{_escape(question)}"></label>'
        f'{names}<button class="btn" type="submit">{t("Escrever o pedido")}</button></form>')


def render_prefusions(every: Sequence[Mapping[str, Any]], base_url: str = "") -> str:
    """The page of the pre-fusions."""
    listing = prefusion_cards(every) or f'<p class="muted">{t("Nenhuma pré-fusão ainda.")}</p>'
    body = f"""
<section>
<h1>{t("Pré-fusões")}</h1>
<p class="lead">{t("Antes de escrever código: vale usar um projeto pronto, completar um, juntar dois ou começar do zero?")}</p>
<p class="small muted">{t("Cada estudo lista o que é bom e o que é ruim em cada projeto, com o link de onde foi lido. Os números vêm do catálogo.")}</p>
</section>
<section>{listing}</section>
<section>
<h2>{t("Estude o seu caso")}</h2>
<p class="muted">{t("O site escreve o pedido com os números que já tem. O seu agente faz só a pesquisa que falta.")}</p>
{_ask()}
</section>
"""
    return _layout(
        t("Pré-fusões: estudar antes de construir - repository.best"), body,
        description=t("Estudos que dizem se vale usar um projeto pronto, completar, juntar ou começar do zero."),
        og_url=(base_url + "/pre-fusions") if base_url else "", og_image=og_image_url(base_url))


def _facts(health: Sequence[Mapping[str, Any]]) -> str:
    """What the catalog measured of each project, one row for each number."""
    names = {
        "license": t("Licença"), "stars": t("Estrelas"), "contributors": t("Contribuidores"),
        "top_contributor_share_pct": t("Parte de quem mais contribui"),
        "commits_last_4_weeks": t("Commits em 4 semanas"), "last_release_at": t("Última versão"),
    }

    def cell(key: str, value: Any) -> str:
        if value is None:
            return numbers.missing()
        if key == "license":
            return str(value)
        if key == "last_release_at":
            return numbers.date(value)
        return f"{numbers.decimal(value)}%" if key.endswith("pct") else numbers.number(value)

    heads = "".join(f'<th scope="col">{_link(one["repo"])}</th>' for one in health)
    rows = "".join(
        f'<tr><th scope="row">{_escape(names[key])}</th>' + "".join(f"<td>{_escape(cell(key, one.get(key)))}</td>" for one in health) + "</tr>"
        for key in FACTS)
    return f'<div class="table-wrap"><table class="compare-table compare-many study-table"><thead><tr><th></th>{heads}</tr></thead><tbody>{rows}</tbody></table></div>'


def _points(title: str, points: Sequence[Mapping[str, Any]]) -> str:
    lines = []
    for point in points:
        source = str(point["source"])
        link = (f' <a class="small" href="{_escape(source)}" rel="nofollow noopener ugc">{_escape(urlsplit(source).hostname or "")}</a>'
                if source.startswith("https://") else "")
        lines.append(f"<li>{_escape(said(point, 'text'))}{link}</li>")
    return f'<h4>{title}</h4><ul>{"".join(lines)}</ul>'


def render_prefusion(one: Mapping[str, Any], health: Sequence[Mapping[str, Any]], base_url: str = "") -> str:
    """One study: the answer first, then what it rests on."""
    name, color = VERDICTS[one["verdict"]]
    choice = f' {_link(one["choice"])}' if one.get("choice") else ""
    projects = "".join(
        f'<div class="card study"><h3>{_link(repo)}</h3>'
        f'{_points(t("A favor"), one["projects"][repo]["pros"])}{_points(t("Contra"), one["projects"][repo]["cons"])}</div>'
        for repo in one["repos"])
    question = said(one, "question")
    body = f"""
<section>
<p class="small"><a href="/pre-fusions">{t("Pré-fusões")}</a></p>
<h1>{_escape(question)}</h1>
<div class="verdict verdict--{color}"><div>
<h2>{_escape(t(name))}{":" if choice else ""}{choice}</h2>
<p>{_escape(said(one, "why"))}</p>
<p class="small">{t("Estudado em {date}. Projetos mudam: confira o que decide antes de começar.", date=numbers.date(one["checked"]))}</p>
</div></div>
</section>
<section><h2>{t("Os números")}</h2>{_facts(health)}</section>
<section><h2>{t("A favor e contra")}</h2><div class="grid-2">{projects}</div></section>
<section><h2>{t("Licenças")}</h2><p>{_escape(said(one, "licences"))}</p></section>
<section><h2>{t("O teste mais barato")}</h2><p>{_escape(said(one, "test"))}</p></section>
<section><h2>{t("Refazer este estudo")}</h2>{_copy(prefusion_brief(question, one["repos"], health))}</section>
"""
    return _layout(
        f"{question} - repository.best", body, description=said(one, "why")[:200],
        og_url=f'{base_url}/pre-fusions/{one["slug"]}' if base_url else "", og_image=og_image_url(base_url))


def _copy(text: str) -> str:
    return (
        f'<button class="btn" type="button" data-copy="{_escape(text)}" data-toast="{_escape(t("Texto copiado"))}">{t("Copiar o pedido para o agente")}</button>'
        f'<details class="brief"><summary>{t("Ver o texto antes")}</summary><pre>{_escape(text)}</pre></details>')


def render_new_prefusion(question: str, repos: Sequence[str], health: Sequence[Mapping[str, Any]],
                         unknown: Sequence[str] = (), base_url: str = "") -> str:
    """The request for the agent, with what the catalog already knows inside."""
    warning = "".join(
        f'<p class="note" role="alert">{t("O catálogo não tem {name}.", name=_escape(name))} <a href="/suggest">{t("Sugerir um projeto")}</a></p>'
        for name in unknown)
    ready = len(question) >= 10 and len(repos) >= 2 and not unknown
    body = f"""
<section>
<p class="small"><a href="/pre-fusions">{t("Pré-fusões")}</a></p>
<h1>{t("Estude o seu caso")}</h1>
{warning}
{_copy(prefusion_brief(question, repos, health)) if ready else f'<p class="muted">{t("Escreva o que você quer e dois projetos do catálogo.")}</p>'}
</section>
<section>{_ask(question, [*repos, *unknown])}</section>
"""
    return _layout(t("Estude o seu caso - repository.best"), body,
                   description=t("Estudos que dizem se vale usar um projeto pronto, completar, juntar ou começar do zero."),
                   og_url=(base_url + "/pre-fusions/new") if base_url else "", og_image=og_image_url(base_url))
