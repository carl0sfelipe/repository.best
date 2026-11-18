"""The HTML of the pages of repository.best.

Every function returns a complete page as a string. The visible text is in
Portuguese and the code is in English. Everything that comes from outside the
codebase (the query, the repository fields, the wall entries) is escaped with
`html.escape` before it reaches the page.

The numbers of the bestmodel widget are not computed here: they are copied
from the API response, and a field the API did not send is not shown.
"""

from __future__ import annotations

import html
from typing import TYPE_CHECKING, Any, Mapping, Sequence

if TYPE_CHECKING:  # pragma: no cover - imported for the type checkers only.
    from .verdict import SearchResult

STYLE = """
:root {
  color-scheme: light dark;
  --ink: #16181d;
  --muted: #5c6370;
  --line: #d9dde4;
  --accent: #2b5fd9;
  --surface: #ffffff;
  --bg: #f6f7f9;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--ink);
  font: 16px/1.55 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
}
header, main, footer { max-width: 60rem; margin: 0 auto; padding: 0 1.25rem; }
header {
  display: flex;
  flex-wrap: wrap;
  gap: 1rem;
  align-items: baseline;
  justify-content: space-between;
  padding-top: 1.5rem;
  padding-bottom: 1rem;
}
.brand { font-weight: 700; font-size: 1.15rem; text-decoration: none; color: var(--ink); }
nav a { margin-left: 1rem; color: var(--accent); text-decoration: none; }
nav a:hover { text-decoration: underline; }
main { padding-bottom: 3rem; }
h1 { font-size: 1.7rem; margin: 1rem 0 0.5rem; }
h2 { font-size: 1.2rem; margin: 2rem 0 0.5rem; }
.lead { color: var(--muted); }
.search { display: flex; gap: 0.5rem; margin: 1.25rem 0 0.5rem; }
.search input {
  flex: 1;
  padding: 0.7rem 0.9rem;
  font-size: 1rem;
  border: 1px solid var(--line);
  border-radius: 0.5rem;
  background: var(--surface);
  color: var(--ink);
}
.search button {
  padding: 0.7rem 1.2rem;
  font-size: 1rem;
  border: 0;
  border-radius: 0.5rem;
  background: var(--accent);
  color: #fff;
  cursor: pointer;
}
.verdict { font-size: 1.05rem; padding: 0.9rem 1rem; border-radius: 0.5rem; background: var(--surface); border: 1px solid var(--line); }
.verdict-match { border-left: 4px solid #2f9e44; }
.verdict-fusion { border-left: 4px solid #e8a33d; }
.verdict-gap { border-left: 4px solid #d64545; }
ul.plain { list-style: none; padding: 0; }
ul.plain li { padding: 0.4rem 0; border-bottom: 1px solid var(--line); }
.count { color: var(--muted); font-size: 0.9rem; }
table { width: 100%; border-collapse: collapse; background: var(--surface); border: 1px solid var(--line); border-radius: 0.5rem; }
th, td { text-align: left; padding: 0.55rem 0.7rem; border-bottom: 1px solid var(--line); vertical-align: top; }
th { font-size: 0.85rem; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); }
dl.meta { display: grid; grid-template-columns: 12rem 1fr; gap: 0.3rem 1rem; background: var(--surface); border: 1px solid var(--line); border-radius: 0.5rem; padding: 1rem; }
dl.meta dt { color: var(--muted); }
dl.meta dd { margin: 0; }
.no-data { padding: 0.9rem 1rem; border-radius: 0.5rem; background: var(--surface); border: 1px dashed var(--line); }
.badge { display: inline-block; padding: 0.1rem 0.5rem; border-radius: 999px; border: 1px solid var(--line); font-size: 0.8rem; color: var(--muted); }
footer { color: var(--muted); font-size: 0.85rem; padding-bottom: 2rem; }
"""


def _escape(value: object) -> str:
    """Any value as safe HTML text."""
    return html.escape(str(value if value is not None else ""), quote=True)


def _repo_path(full_name: str) -> str:
    """The site path of a repository, from its full name."""
    return "/repos/" + "/".join(_escape(part) for part in str(full_name).split("/"))


def _layout(title: str, body: str) -> str:
    """The page frame: the title, the navigation and the body."""
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_escape(title)}</title>
<style>{STYLE}</style>
</head>
<body>
<header>
<a class="brand" href="/">repository.best</a>
<nav>
<a href="/">Início</a>
<a href="/unanswered">Mural de buscas sem resposta</a>
<a href="/llms.txt">llms.txt</a>
</nav>
</header>
<main>
{body}
</main>
<footer>
repository.best - diretório de alternativas open source, com veredito de três modos.
</footer>
</body>
</html>
"""


def _wall_items(entries: Sequence[Mapping[str, Any]]) -> str:
    """The wall entries as a list, with the demand of each one."""
    if not entries:
        return '<p class="count">Nenhuma busca sem resposta ainda.</p>'
    items = []
    for entry in entries:
        items.append(
            "<li>"
            f'<a href="/search?q={_escape(entry.get("query") or "")}">'
            f'{_escape(entry.get("query") or "")}</a> '
            f'<span class="count">{_escape(entry.get("occurrences") or 0)} '
            "vezes</span></li>"
        )
    return '<ul class="plain">' + "".join(items) + "</ul>"


def render_home(
    categories: Sequence[tuple[str, int]],
    wall_preview: Sequence[Mapping[str, Any]],
) -> str:
    """The home page: the search box, the categories and the wall preview."""
    category_items = []
    for name, count in categories:
        category_items.append(
            "<li>"
            f'<a href="/search?q={_escape(name)}">{_escape(name)}</a> '
            f'<span class="count">{_escape(count)} repositórios</span></li>'
        )

    body = f"""
<h1>repository.best</h1>
<p class="lead">
Diretório de alternativas open source a produtos SaaS. A busca devolve um
veredito de três modos: existe, fusão ou não existe.
</p>
<form class="search" action="/search" method="get">
<input type="search" name="q" placeholder="ex.: alternativa ao Datadog para logs" required>
<button type="submit">Buscar</button>
</form>

<h2>Categorias</h2>
<ul class="plain">{"".join(category_items)}</ul>

<h2>Mural de buscas sem resposta</h2>
<p class="count">
As buscas que o catálogo não cobre. Cada linha é uma demanda registrada.
</p>
{_wall_items(wall_preview)}
<p><a href="/unanswered">Ver o mural inteiro</a></p>
"""
    return _layout("repository.best - alternativas open source a produtos SaaS", body)


def _candidate_item(candidate: Any) -> str:
    """One ranked candidate as a list item."""
    license_spdx = getattr(candidate, "license_spdx", None)
    license_text = license_spdx if license_spdx else "sem licença declarada"
    matched = getattr(candidate, "matched_terms", ()) or ()
    matched_text = (
        f'<span class="count">termos: {_escape(", ".join(matched))}</span>'
        if matched
        else ""
    )
    return (
        "<li>"
        f'<a href="{_repo_path(getattr(candidate, "full_name", ""))}">'
        f'{_escape(getattr(candidate, "full_name", ""))}</a> '
        f'<span class="count">{_escape(getattr(candidate, "stars", 0))} estrelas</span> '
        f'<span class="badge">{_escape(getattr(candidate, "category", ""))}</span> '
        f'<span class="badge">{_escape(license_text)}</span> '
        f"{matched_text}</li>"
    )


def render_search(query: str, result: "SearchResult") -> str:
    """The search page: the three-mode verdict and the ranked candidates."""
    verdict = getattr(result, "verdict", "GAP")
    primary = getattr(result, "primary", None)
    fusion = getattr(result, "fusion", None)
    candidates = getattr(result, "candidates", ()) or ()

    if verdict == "MATCH" and primary is not None:
        verdict_text = (
            "Existe: "
            f'<a href="{_repo_path(getattr(primary, "full_name", ""))}">'
            f'{_escape(getattr(primary, "full_name", ""))}</a> '
            "responde à busca."
        )
        verdict_class = "verdict-match"
    elif verdict == "FUSION" and fusion:
        first, second = fusion[0], fusion[1]
        verdict_text = (
            "Fusão: nenhum repositório sozinho cobre a busca, mas "
            f'<a href="{_repo_path(getattr(first, "full_name", ""))}">'
            f'{_escape(getattr(first, "full_name", ""))}</a> e '
            f'<a href="{_repo_path(getattr(second, "full_name", ""))}">'
            f'{_escape(getattr(second, "full_name", ""))}</a> '
            "juntos cobrem."
        )
        verdict_class = "verdict-fusion"
    else:
        verdict_text = (
            "Não existe: o catálogo não cobre essa busca. "
            "A demanda foi registrada no mural, e a lacuna está aberta "
            "para quem quiser construir a alternativa que falta."
        )
        verdict_class = "verdict-gap"

    items = "".join(_candidate_item(candidate) for candidate in candidates)
    if items and verdict == "GAP":
        candidates_html = (
            '<p class="count">Nenhum deles cobre a busca inteira. Estes são os '
            "mais próximos, e nenhum chega perto o bastante:</p>"
            f'<ul class="plain">{items}</ul>'
        )
    elif items:
        candidates_html = f'<ul class="plain">{items}</ul>'
    elif verdict == "GAP":
        candidates_html = (
            '<p class="no-data">Nenhum repositório do catálogo coincide com '
            "essa busca. A lista de candidatos está vazia de propósito: um "
            "repositório que não casa com nenhum termo da pergunta não é um "
            "candidato.</p>"
        )
    else:
        candidates_html = '<p class="count">Nenhum candidato ranqueado.</p>'

    threshold = getattr(result, "threshold_used", None)
    body = f"""
<h1>Busca: {_escape(query)}</h1>
<p class="verdict {verdict_class}">{verdict_text}</p>

<h2>Candidatos ranqueados</h2>
{candidates_html}

<p class="count">
Limiar usado: {_escape(threshold)}.
</p>
"""
    return _layout(f"Busca: {query} - repository.best", body)


def _pick_row(pick: Any) -> str:
    """One model of the widget as a table row."""
    vram = getattr(pick, "vram_peak_gib", None)
    vram_text = f"{vram} GiB" if vram is not None else "sem dado"
    metric = getattr(pick, "perf_metric", None)
    value = getattr(pick, "perf_value", None)
    if metric is None or value is None:
        perf_text = "sem dado"
    else:
        perf_text = f"{value} {metric}"
    n_runs = getattr(pick, "n_runs", None)
    runs_text = f"{n_runs} execuções" if n_runs is not None else "sem dado"
    source = getattr(pick, "source", None)
    source_text = _escape(source) if source else "sem dado"
    confidence = getattr(pick, "confidence", "") or "sem dado"
    return (
        "<tr>"
        f"<td><strong>{_escape(getattr(pick, 'model_id', ''))}</strong><br>"
        f'<span class="count">{_escape(getattr(pick, "hf_repo", ""))}</span></td>'
        f"<td>{_escape(getattr(pick, 'runtime', ''))}</td>"
        f"<td>{_escape(vram_text)}</td>"
        f"<td>{_escape(perf_text)}</td>"
        f'<td><span class="badge">{_escape(confidence)}</span></td>'
        f"<td>{_escape(runs_text)}<br>"
        f'<span class="count">{source_text}</span></td>'
        "</tr>"
    )


def render_repo(repo: Mapping[str, Any], picks: Any) -> str:
    """The repository page, with the bestmodel widget."""
    full_name = str(repo.get("full_name") or "")
    topics = repo.get("topics") or ()
    topics_text = ", ".join(str(topic) for topic in topics)
    license_spdx = repo.get("license_spdx")
    license_text = license_spdx if license_spdx else "sem licença declarada"
    html_url = repo.get("html_url") or ""
    source_link = (
        f'<a href="{_escape(html_url)}">{_escape(html_url)}</a>'
        if html_url
        else "sem dado"
    )

    intent = getattr(picks, "intent", "") or ""
    gpu = getattr(picks, "gpu", "") or ""
    vram_gib = getattr(picks, "vram_gib", None)
    snapshot_at = getattr(picks, "snapshot_at", None)
    floor = getattr(picks, "confidence_floor", None)
    model_picks = getattr(picks, "picks", ()) or ()

    if model_picks:
        rows = "".join(_pick_row(pick) for pick in model_picks)
        widget_table = (
            "<table><thead><tr>"
            "<th>Modelo</th><th>Runtime</th><th>VRAM de pico</th>"
            "<th>Desempenho</th><th>Confiança declarada</th><th>Evidência</th>"
            "</tr></thead><tbody>" + rows + "</tbody></table>"
        )
    else:
        widget_table = (
            '<p class="no-data">A API do bestmodel não tem medição para esta '
            "máquina: sem dado, e nenhum número é inventado aqui.</p>"
        )

    floor_html = (
        '<p class="count">Nível de confiança declarado do conjunto: '
        f"<code>{_escape(floor)}</code>.</p>"
        if floor
        else ""
    )
    snapshot_html = (
        f'<p class="count">Instantâneo da fonte: {_escape(snapshot_at)}.</p>'
        if snapshot_at
        else ""
    )

    body = f"""
<h1>{_escape(full_name)}</h1>
<p class="lead">{_escape(repo.get("description") or "")}</p>

<dl class="meta">
<dt>Categoria</dt><dd>{_escape(repo.get("category") or "")}</dd>
<dt>Substitui</dt><dd>{_escape(repo.get("saas_replaced") or "")}</dd>
<dt>Estrelas</dt><dd>{_escape(repo.get("stars") or 0)}</dd>
<dt>Licença</dt><dd>{_escape(license_text)}</dd>
<dt>Último push</dt><dd>{_escape(repo.get("pushed_at") or "")}</dd>
<dt>Tópicos</dt><dd>{_escape(topics_text) if topics_text else "sem dado"}</dd>
<dt>Código</dt><dd>{source_link}</dd>
</dl>

<h2>Modelo que roda na máquina de referência</h2>
<p class="count">
Intenção: {_escape(intent)} &middot; Máquina: {_escape(gpu)} &middot;
VRAM: {_escape(vram_gib) if vram_gib is not None else "sem dado"} GiB
</p>
<p class="count">
Fonte: API pública do bestmodel, contrato <code>model-pick-v1</code>. Todo
número abaixo vem da resposta da fonte, com o nível de confiança que ela
declarou.
</p>
{widget_table}
{floor_html}
{snapshot_html}
"""
    return _layout(f"{full_name} - repository.best", body)


def render_error(title: str, message: str) -> str:
    """An error page, with the title and the reason of the failure."""
    body = f"""
<h1>{_escape(title)}</h1>
<p class="lead">{_escape(message)}</p>
<p><a href="/">Voltar para a página inicial</a></p>
"""
    return _layout(f"{title} - repository.best", body)


def render_wall(entries: Sequence[Mapping[str, Any]]) -> str:
    """The public wall of searches the catalog did not cover."""
    if entries:
        rows = []
        for entry in entries:
            first_seen = str(entry.get("first_seen") or "")
            last_seen = str(entry.get("last_seen") or "")
            rows.append(
                "<tr>"
                f'<td><a href="/search?q={_escape(entry.get("query") or "")}">'
                f'{_escape(entry.get("query") or "")}</a></td>'
                f"<td>{_escape(entry.get("occurrences") or 0)}</td>"
                f"<td>{_escape(first_seen[:10])}</td>"
                f"<td>{_escape(last_seen[:10])}</td>"
                "</tr>"
            )
        table = (
            "<table><thead><tr><th>Busca</th><th>Ocorrências</th>"
            "<th>Primeira vez</th><th>Última vez</th></tr></thead><tbody>"
            + "".join(rows)
            + "</tbody></table>"
        )
    else:
        table = '<p class="count">Nenhuma busca sem resposta ainda.</p>'

    body = f"""
<h1>Mural de buscas sem resposta</h1>
<p class="lead">
As buscas que o catálogo não cobriu. A demanda mais repetida fica no topo:
é ela que diz o que o diretório ainda não tem.
</p>
{table}
"""
    return _layout("Mural de buscas sem resposta - repository.best", body)
