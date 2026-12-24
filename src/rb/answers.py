"""The page that answers a request: what exists, what is missing, and how the
person who asked can start right there.

The page is whole without the model and without scripts. When the model is
on, the script of the page asks `/api/assist` and swaps the region
`#answer` for the one drawn here with the better answer.
"""

import json
from typing import TYPE_CHECKING, Any, Mapping, Sequence
from urllib.parse import quote

from . import kit
from .i18n import t
from .templates import (
    ICON_FUSION,
    ICON_GAP,
    ICON_MATCH,
    _about,
    _repo_row,
    _escape,
    _layout,
    _repo_path,
    _search_form,
    _share_links,
    _thousands,
    hire_note,
    og_image_url,
)

if TYPE_CHECKING:
    from .assist import Advice
    from .intent import Part
    from .verdict import SearchResult


def _link(full_name: str) -> str:
    return f'<a href="{_repo_path(full_name)}">{_escape(full_name)}</a>'


def _headline(result: "SearchResult", advice: "Advice | None") -> tuple[str, str, str, str]:
    """The tone, the icon, the title and the sentence of the verdict."""
    if advice is not None and advice.size == "none":
        return "gap", ICON_GAP, t("Isso não é um pedido de software"), _escape(advice.why)
    if result.verdict == "MATCH" and result.primary is not None:
        return "match", ICON_MATCH, t("Existe"), f'{_link(result.primary.full_name)} {t("responde à busca.")} {_escape(_about(result.primary))}'
    if result.verdict == "FUSION" and result.fusion:
        missing = [part for part in result.parts if not part.repos]
        if missing:
            return "fusion", ICON_FUSION, t("Fusão"), t(
                "Os projetos abaixo fazem quase tudo. Ainda falta um projeto verificado para: {parts}.",
                parts=_escape(", ".join(kit.need_of(part) for part in missing)))
        if result.parts:
            return "fusion", ICON_FUSION, t("Fusão"), t("Cada parte já tem um projeto aberto. Falta só ligar uma na outra.")
        first, second = result.fusion[0], result.fusion[1]
        return "fusion", ICON_FUSION, t("Fusão"), (
            f'{t("Nenhum repositório sozinho cobre a busca, mas")} {_link(first.full_name)} '
            f'{t("e")} {_link(second.full_name)} {t("juntos cobrem.")}'
        )
    if len(result.parts) == 1 and result.parts[0].repos:
        return "fusion", ICON_FUSION, t("Não existe pronto"), t("Mas a peça principal existe. Falta construir o produto em volta dela.")
    if any(part.repos for part in result.parts):
        return "fusion", ICON_FUSION, t("Não existe pronto"), t("Uma parte já existe e outra falta. Dá para começar daqui.")
    return "gap", ICON_GAP, t("Não existe no catálogo"), t(
        "Nenhum projeto do catálogo faz isso. Veja o que há no GitHub ou comece você mesmo, aqui embaixo.")


def _github_slot(part: "Part") -> str:
    """Where the projects found on GitHub go, with a plain link until then.

    The search runs by itself only with words of ours. Words that came from
    the visitor leave for GitHub when the visitor asks.
    """
    words = part.github or kit.need_of(part)
    url = "https://github.com/search?type=repositories&q=" + quote(words, safe="")
    return (
        f'<div class="finds" data-github="{_escape(words)}"{" data-auto" if part.known else ""} '
        f'data-add="{_escape(kit.suggest_url())}">'
        f'<a class="btn btn--ghost btn--sm" data-find href="{_escape(url)}" target="_blank" rel="noopener">'
        f'{t("Procurar no GitHub")}</a></div>'
    )


def _parts(parts: Sequence["Part"], stars: Mapping[str, int]) -> str:
    """The request, part by part: who does it, or that it is missing."""
    rows = []
    for number, part in enumerate(parts, 1):
        if part.repos:
            body = "".join(
                f'<span class="who">{_link(name)} <span class="small muted">'
                f'{t("{stars} estrelas", stars=_escape(_thousands(stars.get(name, 0))))}</span></span>'
                for name in part.repos)
        else:
            body = f'<span class="badge badge--warn">{t("falta")}</span>{_github_slot(part)}'
        rows.append(
            f'<li class="part"><span class="step-n">{number}</span><div>'
            f"<strong>{_escape(kit.need_of(part))}</strong>"
            f'<div class="part-body">{body}</div></div></li>')
    return f'<h2>{t("O que o seu pedido precisa")}</h2><ol class="parts">{"".join(rows)}</ol>'


def _talk(advice: "Advice | None") -> str:
    """The question of the model, and the box to correct or add something."""
    question, options = "", ""
    if advice is not None and advice.question:
        question = f'<p class="ask-q">{_escape(advice.question)}</p>'
        options = '<div class="examples">' + "".join(
            f'<button type="button" class="chip-btn" data-say="{_escape(option)}">{_escape(option)}</button>'
            for option in advice.options) + "</div>"
    label = t("Responda, corrija ou conte mais")
    return (
        f'<div class="talk">{question}{options}'
        f'<form class="search" data-talk><input type="text" maxlength="300" required '
        f'placeholder="{_escape(label)}" aria-label="{_escape(label)}">'
        f'<button class="btn" type="submit">{t("Enviar")}</button></form>'
        f'<p class="small muted">{t("Quem responde é a IA do llms.surf, que usa um provedor externo. Não escreva senhas nem dados pessoais.")}</p></div>'
    )


def _prompt(text: str, label: str) -> str:
    return (
        f'<button class="btn" type="button" data-copy="{_escape(text)}" data-toast="{_escape(t("Texto copiado"))}">{_escape(label)}</button>'
        f'<details class="brief"><summary>{t("Ver o texto antes")}</summary><pre>{_escape(text)}</pre></details>'
    )


def _start(
    query: str, result: "SearchResult", advice: "Advice | None",
    repos: Mapping[str, Mapping[str, Any]], builds: Sequence[Mapping[str, Any]], sponsored: bool,
) -> str:
    """How to start now: for yourself, or as a project for everybody."""
    parts = result.parts
    steps, done, size = ((advice.steps, advice.done, advice.size) if advice else ((), (), ""))
    where = t("Cole no Claude Code, no Codex, no Cursor ou em outro agente de código.")

    if result.verdict == "MATCH" and result.primary is not None:
        from .intent import Part

        shown = parts or (Part(query, query, (result.primary.full_name,)),)
        text = kit.brief("use", query, shown, repos, steps, done)
        return (
            f'<section id="start"><h2>{t("Quer usar agora?")}</h2><div class="card"><p>'
            f'{t("Este texto pede para um agente de código instalar o projeto e fazer o primeiro teste com você.")} {where}</p>'
            f'{_prompt(text, t("Copiar o pedido"))}</div></section>'
        )

    best = size if size in ("hack", "project") else ("hack" if result.verdict == "FUSION" else "")
    tag = f' <span class="badge badge--ok">{t("sugerido")}</span>'
    why = f'<p class="small">{_escape(advice.why)}</p>' if advice and advice.why else ""
    hack = (
        f'<div class="card path"><h3>{t("Só para mim")}{tag if best == "hack" else ""}</h3>'
        f'{why if best == "hack" else ""}'
        f'<p>{t("Uma gambiarra boa: junta o que já existe no seu computador, sem criar projeto nem repositório.")} {where}</p>'
        f'{_prompt(kit.brief("hack", query, parts, repos, steps if best != "project" else (), done, [one.full_name for one in result.pieces]), t("Copiar o plano"))}</div>'
    )
    started = "".join(
        f'<p class="note">{t("Alguém já começou:")} <a href="https://github.com/{_escape(build["repo"])}" '
        f'rel="noopener nofollow ugc">{_escape(build["repo"])}</a>. {t("Veja se dá para ajudar antes de criar outro.")}</p>'
        for build in builds)
    project = (
        f'<div class="card path"><h3>{t("Um projeto para todo mundo")}{tag if best == "project" else ""}</h3>'
        f'{why if best == "project" else ""}'
        f'<p>{t("Se mais gente precisa disso, comece o projeto que falta. São três passos:")}</p>{started}'
        f'<ol class="do"><li>{_prompt(kit.brief("project", query, parts, repos, steps if best == "project" else (), done, [one.full_name for one in result.pieces]), t("Copiar o plano do projeto"))}</li>'
        f'<li><a class="btn btn--ghost" href="{_escape(kit.new_repository_url(query))}" target="_blank" rel="noopener">{t("Criar o repositório no GitHub")}</a></li>'
        f'<li><a class="btn btn--ghost" href="{_escape(kit.announce_url(query))}" target="_blank" rel="noopener">{t("Avisar no mural que é você")}</a></li></ol></div>'
    )
    offer = ""
    if sponsored:
        from .sponsor_pages import offer_card

        offer = offer_card(query)
    cards = project + hack if best == "project" else hack + project
    return f'<section id="start"><h2>{t("Comece agora")}</h2>{offer}<div class="paths">{cards}</div></section>'


def _ranked(result: "SearchResult", summaries: Mapping[str, Mapping[str, Any]] | None) -> str:
    """The candidates, to look at closely and to compare."""
    gap = result.verdict == "GAP"
    if not result.candidates:
        if result.parts:
            return ""
        return (
            f'<section><h2>{t("Nenhum candidato para esta busca")}</h2><p class="no-data">'
            f'{t("Nenhum repositório do catálogo coincide com essa busca. A lista de candidatos está vazia de propósito: um repositório que não casa com nenhum termo da pergunta não é um candidato.")}'
            "</p></section>")
    cards = "".join(
        _repo_row(candidate, (summaries or {}).get(candidate.full_name), len(result.candidates) > 1) for candidate in result.candidates)
    lead = ""
    if gap and not result.parts:
        lead = f'<p class="count">{t("Nenhum deles cobre a busca inteira. Estes são os mais próximos, e nenhum chega perto o bastante:")}</p>'
    content = (
        f'{lead}<div class="cand-list">{cards}</div>' + (
            f'<div class="compare-bar"><span class="small muted">'
            f'{t("Marque dois candidatos para comparar a maturidade deles lado a lado.")}</span>'
            f'<button type="button" class="btn btn--ghost" data-compare-go disabled>{t("Comparar os marcados")}</button></div>'
            if len(result.candidates) > 1 else ""))
    if gap and not result.parts:
        # Neighbours that do not answer stay one click away, not in the way.
        return f'<section><details class="brief"><summary>{t("Ver os projetos mais próximos")}</summary>{content}</details></section>'
    return f'<section><h2>{t("Candidatos ranqueados")}</h2>{content}</section>'


def _pieces(result: "SearchResult") -> str:
    """What the answer can be built with, or made better with."""
    if not result.pieces:
        return ""
    lead = (t("Ninguém entrega isso pronto, mas estas peças maduras fazem partes do trabalho.") if result.verdict == "GAP"
            else t("Quer criar a sua versão ou uma extensão? Estas peças maduras fazem partes do trabalho."))
    rows = "".join(_repo_row(piece, None, False) for piece in result.pieces)
    return f'<section><h2>{t("Peças para construir")}</h2><p class="lead">{lead}</p><div class="cand-list">{rows}</div></section>'


def render_answer(
    query: str, result: "SearchResult", base_url: str = "",
    summaries: Mapping[str, Mapping[str, Any]] | None = None, advice: "Advice | None" = None,
    talk: bool = False, repos: Mapping[str, Mapping[str, Any]] | None = None,
    builds: Sequence[Mapping[str, Any]] = (), sponsored: bool = False,
) -> str:
    """The region `#answer`: everything the request changes."""
    repos = repos or {}
    tone, icon, title, detail = _headline(result, advice)
    understood = f'<p class="understood">{t("Entendi assim:")} {_escape(advice.understood)}</p>' if advice and advice.understood else ""
    sections = [
        f'<section>{understood}<div class="verdict verdict--{tone}" data-answer="{result.verdict.lower()}"><div class="seal">{icon}</div>'
        f"<div><h2>{_escape(title)}</h2><p>{detail}</p></div></div>"
        f"{_talk(advice) if talk else ''}</section>"
    ]
    if advice is not None and advice.size == "none":
        return "".join(sections)
    parts = result.parts
    if not parts and result.verdict == "GAP":
        from .intent import Part
        from .search import tokenize

        parts = (Part(query, query, (), " ".join(tokenize(query))[:80]),)
    if len(parts) > 1 or (parts and result.verdict == "GAP"):
        stars = {name: int(repo.get("stars") or 0) for name, repo in repos.items()}
        checking = (
            f'<p class="note" style="margin-top:.9rem">{t("Ainda não temos um projeto verificado para tudo o que você pediu. O pedido entrou na nossa fila: antes de recomendar um projeto, conferimos a licença e se alguém ainda cuida dele.")}</p>'
            if any(not part.repos for part in parts) else "")
        sections.append(f"<section>{_parts(parts, stars)}{checking}{hire_note()}</section>")
    start = _start(query, result, advice, repos, builds, sponsored)
    ranked = _ranked(result, summaries)
    pieces = _pieces(result)
    sections += [ranked, start, pieces] if result.verdict == "MATCH" else [pieces, start, ranked]

    share_url = base_url + "/search?q=" + quote(query, safe="") if base_url else ""
    if share_url:
        if result.verdict == "GAP":
            text = t("Procurei “{query}” no repository.best e o catálogo open source não cobre essa busca — a demanda está aberta.", query=query)
            links = (
                f'<p class="small"><a href="/unanswered">{t("Ver o mural completo")}</a> · '
                f'<a href="/embed">{t("Embutir o mural no seu site")}</a> · '
                f'<a href="/unanswered.xml">{t("Assinar por RSS")}</a></p>')
            lead = t("Os pedidos sem resposta ficam no mural público. Quem vê pode construir.")
        else:
            text = t("No repository.best: “{query}” — {lower}.", query=query, lower=title.lower())
            links, lead = "", t("O link mostra a mesma resposta para qualquer pessoa.")
        sections.append(
            f'<section><h2>{t("Leve esta busca com você")}</h2><div class="note"><p>{lead}</p>'
            f"{_share_links(share_url, text)}{links}</div></section>")
    return "".join(sections)


def render_search(
    query: str, result: "SearchResult", base_url: str = "",
    summaries: Mapping[str, Mapping[str, Any]] | None = None, advice: "Advice | None" = None,
    talk: bool = False, repos: Mapping[str, Mapping[str, Any]] | None = None,
    builds: Sequence[Mapping[str, Any]] = (), pending: bool = False, sponsored: bool = False,
) -> str:
    """The whole page. `talk` says that the model is on; `pending`, that
    the search is not sure and the script of the page should ask it."""
    title = _headline(result, advice)[2]
    live = f" data-said='{_escape(json.dumps([query], ensure_ascii=False))}'" if talk else ""
    status = (
        f'<p class="thinking" role="status" aria-live="polite" data-thinking hidden '
        f'data-failed="{_escape(t("Não consegui pensar melhor agora. A resposta abaixo continua valendo."))}">'
        f'{t("Lendo o seu pedido com mais calma…")}</p>' if talk else "")
    body = (
        f'<section style="margin-bottom:1.25rem">{_search_form(value=query)}{status}</section>'
        f'<div id="answer"{live}{" data-pending" if pending else ""}>'
        f"{render_answer(query, result, base_url, summaries, advice, talk, repos, builds, sponsored)}</div>"
    )
    return _layout(
        t("Busca: {query} - repository.best", query=query),
        body,
        description=t("Veredito do catálogo para “{query}”: {lower}.", query=query, lower=title.lower()),
        og_url=base_url + "/search?q=" + quote(query, safe="") if base_url else "",
        og_image=og_image_url(base_url),
    )
