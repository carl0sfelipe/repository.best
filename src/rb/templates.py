"""The HTML of the pages of repository.best.

Every function returns a complete page as a string. The visible text is in
Portuguese and the code is in English. Everything that comes from outside the
codebase (the query, the repository fields, the wall entries) is escaped with
`html.escape` before it reaches the page.

The numbers of the bestmodel widget are not computed here: they are copied
from the API response, and a field the API did not send is not shown.

The pages carry the parts that spread the directory: the share bar of every
search, the shareable demand of a GAP, the embeddable wall and the RSS of
the wall. They are all links and forms that work without a backend beyond
the one the directory already has.
"""

from __future__ import annotations

import html
from typing import TYPE_CHECKING, Any, Mapping, Sequence
from urllib.parse import quote

if TYPE_CHECKING:  # pragma: no cover - imported for the type checkers only.
    from .verdict import SearchResult

# The design system of the pages. One token set, two themes: the light one
# is the default and the dark one follows the system of the visitor.
STYLE = """
:root {
  color-scheme: light dark;
  --bg: #f3f4f6;
  --surface: #ffffff;
  --surface-2: #fafbfc;
  --ink: #10131a;
  --muted: #5b6472;
  --faint: #8b94a3;
  --line: #e4e7ec;
  --accent: #4c6ef5;
  --accent-ink: #ffffff;
  --accent-soft: #eef1ff;
  --ok: #0ca678;
  --ok-soft: #e6fcf5;
  --warn: #e8890c;
  --warn-soft: #fff4e6;
  --danger: #e03131;
  --danger-soft: #fff5f5;
  --radius: 16px;
  --radius-sm: 10px;
  --shadow: 0 1px 2px rgba(16, 19, 26, .04), 0 10px 30px rgba(16, 19, 26, .06);
  --shadow-sm: 0 1px 2px rgba(16, 19, 26, .05);
  --maxw: 66rem;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --bg: #0d0f14;
    --surface: #151922;
    --surface-2: #1b2029;
    --ink: #eef1f6;
    --muted: #9aa4b2;
    --faint: #6d7684;
    --line: #262c37;
    --accent: #748ffc;
    --accent-ink: #0d0f14;
    --accent-soft: #1c2333;
    --ok: #38d9a9;
    --ok-soft: #10241e;
    --warn: #ffc078;
    --warn-soft: #2a2113;
    --danger: #ff8787;
    --danger-soft: #2c1717;
    --shadow: 0 1px 2px rgba(0, 0, 0, .3), 0 12px 32px rgba(0, 0, 0, .35);
    --shadow-sm: 0 1px 2px rgba(0, 0, 0, .3);
  }
}
:root[data-theme="dark"] {
  --bg: #0d0f14;
  --surface: #151922;
  --surface-2: #1b2029;
  --ink: #eef1f6;
  --muted: #9aa4b2;
  --faint: #6d7684;
  --line: #262c37;
  --accent: #748ffc;
  --accent-ink: #0d0f14;
  --accent-soft: #1c2333;
  --ok: #38d9a9;
  --ok-soft: #10241e;
  --warn: #ffc078;
  --warn-soft: #2a2113;
  --danger: #ff8787;
  --danger-soft: #2c1717;
  --shadow: 0 1px 2px rgba(0, 0, 0, .3), 0 12px 32px rgba(0, 0, 0, .35);
  --shadow-sm: 0 1px 2px rgba(0, 0, 0, .3);
}
* { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--ink);
  font: 16px/1.6 system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", sans-serif;
  -webkit-font-smoothing: antialiased;
}
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
h1, h2, h3 { line-height: 1.25; letter-spacing: -0.015em; }
h1 { font-size: clamp(1.7rem, 1.2rem + 2vw, 2.5rem); margin: 0 0 .4rem; }
h2 { font-size: 1.25rem; margin: 0 0 .25rem; }
h3 { font-size: 1.02rem; margin: 0 0 .2rem; }
p { margin: 0 0 1rem; }
.shell { max-width: var(--maxw); margin: 0 auto; padding: 0 1.25rem; }
.skip {
  position: absolute; left: -9999px; top: 0; background: var(--surface);
  padding: .6rem 1rem; border-radius: 0 0 var(--radius-sm) 0; z-index: 20;
}
.skip:focus { left: 0; }
:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
  border-radius: 6px;
}

/* ── header ─────────────────────────────────────────────────────────────── */
header.top {
  position: sticky; top: 0; z-index: 10;
  background: color-mix(in srgb, var(--bg) 82%, transparent);
  backdrop-filter: saturate(180%) blur(12px);
  border-bottom: 1px solid var(--line);
}
.top .shell {
  display: flex; align-items: center; gap: 1rem;
  min-height: 3.75rem; padding-top: .4rem; padding-bottom: .4rem;
}
.brand { display: inline-flex; align-items: center; gap: .55rem; font-weight: 700; color: var(--ink); }
.brand:hover { text-decoration: none; }
.brand .dot {
  width: 1.6rem; height: 1.6rem; border-radius: 9px;
  background: linear-gradient(140deg, var(--accent), #7048e8);
  box-shadow: var(--shadow-sm);
}
.brand span { font-size: 1.02rem; letter-spacing: -0.01em; }
nav.top-nav { margin-left: auto; display: flex; align-items: center; gap: .35rem; flex-wrap: wrap; }
nav.top-nav a {
  color: var(--muted); font-size: .92rem; font-weight: 500;
  padding: .38rem .7rem; border-radius: 999px;
}
nav.top-nav a:hover { color: var(--ink); background: var(--surface); text-decoration: none; }

/* ── blocks ─────────────────────────────────────────────────────────────── */
main { padding: 2.5rem 0 4rem; }
section { margin: 0 0 2.75rem; }
.lead { color: var(--muted); font-size: 1.03rem; max-width: 46rem; }
.muted { color: var(--muted); }
.small { font-size: .88rem; }
.card {
  background: var(--surface); border: 1px solid var(--line);
  border-radius: var(--radius); padding: 1.15rem 1.25rem;
  box-shadow: var(--shadow-sm);
}
.card + .card { margin-top: .75rem; }
.grid { display: grid; gap: .85rem; grid-template-columns: repeat(auto-fill, minmax(15rem, 1fr)); }
.grid-2 { display: grid; gap: .85rem; grid-template-columns: repeat(auto-fit, minmax(18rem, 1fr)); }
.grid-3 { display: grid; gap: .85rem; grid-template-columns: repeat(auto-fit, minmax(13rem, 1fr)); }

/* ── hero + search ──────────────────────────────────────────────────────── */
.hero { padding: 1.5rem 0 0; }
.hero .lead { margin-bottom: 1.5rem; }
.search {
  display: flex; gap: .5rem; padding: .4rem;
  background: var(--surface); border: 1px solid var(--line);
  border-radius: calc(var(--radius) - 2px); box-shadow: var(--shadow);
  max-width: 44rem;
}
.search:focus-within { border-color: var(--accent); }
.search input {
  flex: 1; min-width: 0; padding: .8rem 1rem; font-size: 1rem;
  border: 0; background: transparent; color: var(--ink); font-family: inherit;
}
.search input:focus { outline: none; }
.search input::placeholder { color: var(--faint); }
.btn {
  display: inline-flex; align-items: center; justify-content: center; gap: .4rem;
  padding: .62rem 1.05rem; font-size: .95rem; font-weight: 600; font-family: inherit;
  border-radius: var(--radius-sm); border: 1px solid transparent; cursor: pointer;
  background: var(--accent); color: var(--accent-ink); text-decoration: none;
  transition: transform .08s ease, filter .12s ease;
}
.btn:hover { text-decoration: none; filter: brightness(1.06); }
.btn:active { transform: translateY(1px); }
.btn--ghost { background: var(--surface); color: var(--ink); border-color: var(--line); }
.btn--ghost:hover { background: var(--surface-2); }
.btn--sm { padding: .38rem .7rem; font-size: .84rem; }
.examples { display: flex; flex-wrap: wrap; gap: .4rem; margin-top: .85rem; }
.examples a {
  font-size: .86rem; color: var(--muted); background: var(--surface);
  border: 1px solid var(--line); border-radius: 999px; padding: .32rem .7rem;
}
.examples a:hover { color: var(--ink); text-decoration: none; border-color: var(--accent); }

/* ── verdict ────────────────────────────────────────────────────────────── */
.verdict {
  display: flex; gap: 1rem; align-items: flex-start;
  background: var(--surface); border: 1px solid var(--line);
  border-radius: var(--radius); padding: 1.25rem 1.35rem; box-shadow: var(--shadow);
}
.verdict .seal {
  flex: 0 0 auto; width: 2.6rem; height: 2.6rem; border-radius: 14px;
  display: grid; place-items: center; font-size: 1.15rem; font-weight: 800;
}
.verdict .seal svg { width: 1.4rem; height: 1.4rem; }
.verdict h2 { margin: 0 0 .25rem; }
.verdict p { margin: 0; color: var(--muted); }
.verdict--match { border-left: 4px solid var(--ok); }
.verdict--match .seal { background: var(--ok-soft); color: var(--ok); }
.verdict--fusion { border-left: 4px solid var(--warn); }
.verdict--fusion .seal { background: var(--warn-soft); color: var(--warn); }
.verdict--gap { border-left: 4px solid var(--danger); }
.verdict--gap .seal { background: var(--danger-soft); color: var(--danger); }

/* ── candidates ─────────────────────────────────────────────────────────── */
.cand-list { display: grid; gap: .6rem; }
.cand {
  display: flex; gap: 1.25rem; align-items: flex-start; justify-content: space-between;
  background: var(--surface); border: 1px solid var(--line);
  border-radius: var(--radius); padding: .95rem 1.1rem;
  transition: border-color .12s ease, transform .12s ease;
}
.cand:hover { border-color: var(--accent); transform: translateY(-1px); }
.cand > div:first-child { min-width: 0; }
.cand .name { font-weight: 650; color: var(--ink); }
.cand .meta { display: flex; flex-wrap: wrap; gap: .4rem; margin-top: .45rem; align-items: center; }
.score { flex: 0 0 8.5rem; display: flex; align-items: center; gap: .45rem; }
.score .bar { flex: 1; height: 6px; border-radius: 999px; background: var(--line); overflow: hidden; }
.score .bar i { display: block; height: 100%; background: var(--accent); border-radius: 999px; }
.score .num { font-variant-numeric: tabular-nums; font-size: .82rem; color: var(--muted); }
.badge {
  display: inline-block; padding: .12rem .55rem; border-radius: 999px;
  border: 1px solid var(--line); font-size: .76rem; font-weight: 600;
  color: var(--muted); background: var(--surface-2); white-space: nowrap;
}
.badge--cat { color: var(--accent); background: var(--accent-soft); border-color: transparent; }
.badge--ok { color: var(--ok); background: var(--ok-soft); border-color: transparent; }
.badge--warn { color: var(--warn); background: var(--warn-soft); border-color: transparent; }
.badge--danger { color: var(--danger); background: var(--danger-soft); border-color: transparent; }
.chips { display: flex; flex-wrap: wrap; gap: .3rem; margin-top: .5rem; }
.chip {
  font-size: .74rem; color: var(--muted); background: var(--surface-2);
  border: 1px dashed var(--line); border-radius: 7px; padding: .06rem .4rem;
}

/* ── share ──────────────────────────────────────────────────────────────── */
.share { display: flex; flex-wrap: wrap; gap: .45rem; align-items: center; }
.share .label { font-size: .85rem; color: var(--muted); font-weight: 600; margin-right: .15rem; }
.share a, .share button { font-family: inherit; }
.note {
  background: var(--surface-2); border: 1px dashed var(--line);
  border-radius: var(--radius); padding: 1rem 1.15rem; color: var(--muted);
}
.note strong { color: var(--ink); }

/* ── steps (the flywheel) ───────────────────────────────────────────────── */
.steps { counter-reset: step; display: grid; gap: .85rem; grid-template-columns: repeat(auto-fit, minmax(14rem, 1fr)); }
.step { position: relative; background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 1.1rem 1.15rem 1.15rem; }
.step::before {
  counter-increment: step; content: counter(step);
  display: grid; place-items: center; width: 1.7rem; height: 1.7rem;
  border-radius: 999px; background: var(--accent-soft); color: var(--accent);
  font-weight: 700; font-size: .85rem; margin-bottom: .6rem;
}
.step p { margin: .2rem 0 0; color: var(--muted); font-size: .93rem; }

/* ── wall ───────────────────────────────────────────────────────────────── */
.demand { display: flex; gap: 1rem; align-items: center; justify-content: space-between; }
.demand .q { font-weight: 600; color: var(--ink); }
.demand .when { color: var(--faint); font-size: .82rem; }
.count {
  font-variant-numeric: tabular-nums; font-weight: 700; color: var(--accent);
  background: var(--accent-soft); border-radius: 999px; padding: .1rem .6rem; font-size: .8rem;
}

/* ── table (the model widget) ───────────────────────────────────────────── */
.table-wrap { overflow-x: auto; border-radius: var(--radius); border: 1px solid var(--line); background: var(--surface); }
table { width: 100%; border-collapse: collapse; font-size: .92rem; }
th, td { text-align: left; padding: .7rem .85rem; border-bottom: 1px solid var(--line); vertical-align: top; }
th { font-size: .74rem; text-transform: uppercase; letter-spacing: .06em; color: var(--muted); background: var(--surface-2); }
tr:last-child td { border-bottom: 0; }

/* the repository page: the model table needs more room than the ficha */
.grid-repo { display: grid; gap: .85rem; grid-template-columns: minmax(16rem, 20rem) minmax(0, 1fr); align-items: start; }
@media (max-width: 64rem) { .grid-repo { grid-template-columns: 1fr; } }
.grid-repo .table-wrap table { font-size: .84rem; }
.grid-repo .table-wrap th, .grid-repo .table-wrap td { padding: .55rem .6rem; }
.repo-title { font-size: clamp(1.6rem, 1.1rem + 2vw, 2.4rem); margin: 0 0 .5rem; overflow-wrap: anywhere; }
.repo-title .owner { color: var(--muted); font-weight: 600; }
.repo-title .sep { color: var(--faint); margin: 0 .1rem; }
.embed-preview { border: 1px solid var(--line); border-radius: var(--radius); overflow: hidden; background: var(--surface); }
.embed-preview iframe { display: block; width: 100%; border: 0; }
dl.meta { display: grid; grid-template-columns: 9rem 1fr; gap: .35rem 1rem; margin: 0; }
dl.meta dt { color: var(--muted); font-size: .88rem; }
dl.meta dd { margin: 0; overflow-wrap: anywhere; }
.no-data {
  padding: 1rem 1.15rem; border-radius: var(--radius);
  background: var(--surface-2); border: 1px dashed var(--line); color: var(--muted);
}

/* ── footer + toast ─────────────────────────────────────────────────────── */
footer.bottom { border-top: 1px solid var(--line); margin-top: 2rem; }
footer.bottom .shell { padding-top: 1.5rem; padding-bottom: 2.5rem; display: flex; flex-wrap: wrap; gap: .6rem 1.5rem; align-items: center; }
footer.bottom p { margin: 0; color: var(--muted); font-size: .88rem; }
.toast {
  position: fixed; right: 1rem; bottom: 1rem; z-index: 30;
  background: var(--ink); color: var(--bg); padding: .6rem 1rem;
  border-radius: 999px; font-size: .88rem; font-weight: 600;
  box-shadow: var(--shadow); opacity: 0; transform: translateY(.5rem);
  transition: opacity .18s ease, transform .18s ease; pointer-events: none;
}
.toast.show { opacity: 1; transform: none; }

/* ── embed (the widget other sites copy) ───────────────────────────────── */
body.embed { background: transparent; }
body.embed .shell { padding: 0; max-width: none; }
.embed-card { border: 1px solid var(--line); border-radius: 14px; background: var(--surface); padding: .9rem 1rem; }
.embed-card h3 { font-size: .95rem; margin-bottom: .5rem; }
.embed-list { list-style: none; margin: 0; padding: 0; }
.embed-list li { padding: .38rem 0; border-bottom: 1px solid var(--line); font-size: .88rem; }
.embed-list li:last-child { border-bottom: 0; }
code, pre {
  font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace;
  font-size: .85em;
}
pre {
  background: var(--surface-2); border: 1px solid var(--line); border-radius: var(--radius-sm);
  padding: .85rem 1rem; overflow-x: auto; margin: 0 0 .75rem;
}

@media (max-width: 40rem) {
  .search { flex-direction: column; }
  .search .btn { width: 100%; }
  .score { min-width: 5rem; }
  dl.meta { grid-template-columns: 1fr; gap: .1rem; }
  dl.meta dt { margin-top: .5rem; }
  .cand { flex-direction: column; gap: .6rem; }
}
"""

# The little script of the pages: copy to clipboard, with a toast that says
# it worked, and the "/" key focusing the search box.
SCRIPT = """
(function () {
  function toast(text) {
    var el = document.querySelector('.toast');
    if (!el) { return; }
    el.textContent = text;
    el.classList.add('show');
    window.clearTimeout(el._t);
    el._t = window.setTimeout(function () { el.classList.remove('show'); }, 1800);
  }
  document.addEventListener('click', function (event) {
    var button = event.target.closest('[data-copy]');
    if (!button) { return; }
    var value = button.getAttribute('data-copy');
    var done = function () { toast(button.getAttribute('data-toast') || 'Copiado'); };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(value).then(done, function () {});
      return;
    }
    var area = document.createElement('textarea');
    area.value = value;
    document.body.appendChild(area);
    area.select();
    try { document.execCommand('copy'); done(); } catch (err) {}
    document.body.removeChild(area);
  });
  document.addEventListener('keydown', function (event) {
    if (event.key !== '/' || event.metaKey || event.ctrlKey || event.altKey) { return; }
    var input = document.querySelector('.search input');
    if (input && document.activeElement !== input) {
      event.preventDefault();
      input.focus();
    }
  });
})();
"""

# The icons of the three verdicts. Inline SVG: no font, no request.
ICON_MATCH = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M20 6 9 17l-5-5"/></svg>'
)
ICON_FUSION = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<circle cx="8" cy="12" r="4"/><circle cx="16" cy="12" r="4"/></svg>'
)
ICON_GAP = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<circle cx="12" cy="12" r="9"/><path d="M12 8v5M12 16.5v.01"/></svg>'
)

# The examples of the home page: real queries, from the labeled set.
EXAMPLE_QUERIES = (
    "alternativa ao Datadog para logs",
    "survey que manda o resultado para a minha mailing list",
    "self hosted paas para times pequenos",
    "loom alternative for screen recording",
    "alternativa ao Notion para documentação de time",
)


def _escape(value: object) -> str:
    """Any value as safe HTML text."""
    return html.escape(str(value if value is not None else ""), quote=True)


def _thousands(value: object) -> str:
    """A number in the Brazilian way: 66200 becomes 66.200."""
    try:
        number = int(str(value))
    except (TypeError, ValueError):
        return ""
    return f"{number:,}".replace(",", ".")


def _date_br(value: object) -> str:
    """An ISO instant as a Brazilian date: 2026-11-17T21:33:06Z becomes 17/11/2026."""
    text = str(value or "")
    if len(text) >= 10 and text[4:5] == "-" and text[7:8] == "-":
        return f"{text[8:10]}/{text[5:7]}/{text[0:4]}"
    return text


def _repo_path(full_name: str) -> str:
    """The site path of a repository, from its full name."""
    return "/repos/" + "/".join(_escape(part) for part in str(full_name).split("/"))


def _share_links(url: str, text: str) -> str:
    """The share buttons of one page.

    The links are plain links to the network's own share endpoint: no
    script of a third party, no tracker. The button of "copiar" is the only
    one that runs the small script of the page.
    """
    if not url:
        return ""
    quoted_url = quote(url, safe="")
    quoted_text = quote(text, safe="")
    subject = quote(text, safe="")
    body = quote(f"{text}\n{url}", safe="")
    return (
        '<div class="share">'
        '<span class="label">Compartilhar</span>'
        f'<button class="btn btn--ghost btn--sm" type="button" data-copy="{_escape(url)}" '
        'data-toast="Link copiado">Copiar link</button>'
        f'<a class="btn btn--ghost btn--sm" target="_blank" rel="noopener" '
        f'href="https://x.com/intent/post?text={quoted_text}&amp;url={quoted_url}">X</a>'
        f'<a class="btn btn--ghost btn--sm" target="_blank" rel="noopener" '
        f'href="https://www.linkedin.com/sharing/share-offsite/?url={quoted_url}">LinkedIn</a>'
        f'<a class="btn btn--ghost btn--sm" target="_blank" rel="noopener" '
        f'href="https://wa.me/?text={quoted_text}%20{quoted_url}">WhatsApp</a>'
        f'<a class="btn btn--ghost btn--sm" href="mailto:?subject={subject}&amp;body={body}">E-mail</a>'
        "</div>"
    )


def _layout(
    title: str,
    body: str,
    description: str = "",
    og_url: str = "",
    og_image: str = "",
) -> str:
    """The page frame: the title, the navigation and the body."""
    social = ""
    if og_url:
        social = (
            f'<meta property="og:title" content="{_escape(title)}" />'
            f'<meta property="og:description" content="{_escape(description)}" />'
            f'<meta property="og:type" content="website" />'
            f'<meta property="og:url" content="{_escape(og_url)}" />'
            f'<meta name="twitter:card" content="summary_large_image" />'
        )
        if og_image:
            social += f'<meta property="og:image" content="{_escape(og_image)}" />'
    description_html = (
        f'<meta name="description" content="{_escape(description)}" />' if description else ""
    )
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_escape(title)}</title>
{description_html}
{social}
<link rel="alternate" type="application/rss+xml" title="Mural de buscas sem resposta" href="/unanswered.xml">
<style>{STYLE}</style>
</head>
<body>
<a class="skip" href="#conteudo">Pular para o conteúdo</a>
<header class="top">
<div class="shell">
<a class="brand" href="/"><span class="dot"></span><span>repository.best</span></a>
<nav class="top-nav">
<a href="/">Início</a>
<a href="/unanswered">Mural</a>
<a href="/embed">Widget</a>
<a href="/llms.txt">llms.txt</a>
</nav>
</div>
</header>
<main id="conteudo">
<div class="shell">
{body}
</div>
</main>
<footer class="bottom">
<div class="shell">
<p>repository.best — diretório de alternativas open source, com veredito de três modos.</p>
<a class="btn btn--ghost btn--sm" href="/unanswered.xml">RSS do mural</a>
<a class="btn btn--ghost btn--sm" href="/embed">Widget para o seu site</a>
</div>
</footer>
<div class="toast" role="status" aria-live="polite"></div>
<script>{SCRIPT}</script>
</body>
</html>
"""


def _search_form(placeholder: str = "ex.: alternativa ao Datadog para logs") -> str:
    """The search box of the pages."""
    return (
        '<form class="search" action="/search" method="get" role="search">'
        f'<input type="search" name="q" placeholder="{_escape(placeholder)}" '
        'aria-label="O que você procura" required>'
        '<button class="btn" type="submit">Buscar</button>'
        "</form>"
    )


def _wall_items(entries: Sequence[Mapping[str, Any]]) -> str:
    """The wall entries as a list, with the demand of each one."""
    if not entries:
        return '<p class="muted">Nenhuma busca sem resposta ainda.</p>'
    items = []
    for entry in entries:
        query = entry.get("query") or ""
        items.append(
            "<li>"
            f'<a href="/search?q={_escape(query)}">{_escape(query)}</a> '
            f'<span class="count">{_escape(entry.get("occurrences") or 0)}×</span></li>'
        )
    return '<ul class="plain" style="list-style:none;padding:0;margin:0">' + "".join(items) + "</ul>"


def render_home(
    categories: Sequence[tuple[str, int]],
    wall_preview: Sequence[Mapping[str, Any]],
    base_url: str = "",
) -> str:
    """The home page: the search box, the categories and the wall preview."""
    category_cards = []
    for name, count in categories:
        category_cards.append(
            '<a class="card" style="display:block" href="/search?q=%s">'
            '<h3 style="margin:0 0 .15rem">%s</h3>'
            '<p class="muted small" style="margin:0">%s repositórios</p>'
            "</a>"
            % (_escape(name), _escape(name), _escape(count))
        )

    examples = "".join(
        f'<a href="/search?q={_escape(query)}">{_escape(query)}</a>'
        for query in EXAMPLE_QUERIES
    )

    body = f"""
<section class="hero">
<h1>O open source que substitui o seu SaaS.</h1>
<p class="lead">
O diretório responde por <strong>intenção</strong>, não por nome de produto:
você diz o que quer fazer, e ele diz se já existe uma alternativa open source,
se existem duas que juntas dão conta, ou se não existe — e nesse caso registra
a demanda.
</p>
{_search_form()}
<div class="examples">{examples}</div>
</section>

<section>
<h2>Como o diretório fecha o ciclo</h2>
<p class="lead">
A demanda que não tem resposta não morre na busca: ela vira página pública,
e é isso que traz gente de volta.
</p>
<div class="steps">
<div class="step">
<h3>Você procura</h3>
<p>Uma busca por intenção, em português ou inglês, com o veredito de três modos.</p>
</div>
<div class="step">
<h3>A lacuna vira parede</h3>
<p>Se o catálogo não cobre, a demanda entra no Mural de Buscas sem Resposta, com data e contagem.</p>
</div>
<div class="step">
<h3>Alguém vê a demanda</h3>
<p>Você compartilha, embute o mural no seu site ou assina o RSS. A demanda viaja.</p>
</div>
<div class="step">
<h3>Alguém constrói</h3>
<p>Com a demanda na frente, a alternativa missing passa a ter dono — e entra no catálogo.</p>
</div>
</div>
</section>

<section>
<h2>Categorias</h2>
<p class="lead muted">O que o catálogo já cobre, e quanto de cada coisa.</p>
<div class="grid">{"".join(category_cards)}</div>
</section>

<section>
<h2>Mural de buscas sem resposta</h2>
<p class="lead muted">
As buscas que o catálogo não cobriu. Cada linha é uma demanda registrada —
e a forma mais rápida de criar um produto novo.
</p>
<div class="card">{_wall_items(wall_preview)}</div>
<p style="margin-top:1rem">
{_share_links(base_url + "/unanswered", "repository.best — o Mural de Buscas sem Resposta", ) if base_url else ""}
</p>
<p>
<a class="btn" href="/unanswered">Ver o mural inteiro</a>
<a class="btn btn--ghost" href="/embed">Embutir o mural no meu site</a>
</p>
</section>
"""
    return _layout(
        "repository.best — alternativas open source a produtos SaaS",
        body,
        description=(
            "Diretório de alternativas open source a produtos SaaS, com busca por "
            "intenção e veredito de três modos: existe, fusão ou não existe."
        ),
        og_url=base_url or "",
        og_image=(base_url.rstrip("/") + "/og.png") if base_url else "",
    )


def _candidate_card(candidate: Any) -> str:
    """One ranked candidate as a card."""
    license_spdx = getattr(candidate, "license_spdx", None)
    license_text = license_spdx if license_spdx else "sem licença declarada"
    matched = getattr(candidate, "matched_terms", ()) or ()
    score = float(getattr(candidate, "score", 0.0) or 0.0)
    percent = max(0.0, min(100.0, round(score * 100)))
    chips = "".join(f'<span class="chip">{_escape(term)}</span>' for term in matched)
    return (
        '<div class="cand">'
        "<div>"
        f'<a class="name" href="{_repo_path(getattr(candidate, "full_name", ""))}">'
        f'{_escape(getattr(candidate, "full_name", ""))}</a>'
        '<div class="meta">'
        f'<span class="badge badge--cat">{_escape(getattr(candidate, "category", ""))}</span>'
        f'<span class="badge">{_escape(license_text)}</span>'
        f'<span class="badge">{_escape(_thousands(getattr(candidate, "stars", 0)))} estrelas</span>'
        "</div>"
        + (f'<div class="chips">{chips}</div>' if chips else "")
        + "</div>"
        f'<div class="score" title="score {_escape(round(score, 3))}">'
        f'<span class="bar"><i style="width:{percent}%"></i></span>'
        f'<span class="num">{_escape(round(score, 3))}</span>'
        "</div>"
        "</div>"
    )


def render_search(query: str, result: "SearchResult", base_url: str = "") -> str:
    """The search page: the three-mode verdict and the ranked candidates."""
    verdict = getattr(result, "verdict", "GAP")
    primary = getattr(result, "primary", None)
    fusion = getattr(result, "fusion", None)
    candidates = getattr(result, "candidates", ()) or ()

    if verdict == "MATCH" and primary is not None:
        title = "Existe"
        icon = ICON_MATCH
        detail = (
            f'<a href="{_repo_path(getattr(primary, "full_name", ""))}">'
            f'{_escape(getattr(primary, "full_name", ""))}</a> responde à busca.'
        )
        tone = "match"
    elif verdict == "FUSION" and fusion:
        first, second = fusion[0], fusion[1]
        title = "Fusão"
        icon = ICON_FUSION
        detail = (
            "Nenhum repositório sozinho cobre a busca, mas "
            f'<a href="{_repo_path(getattr(first, "full_name", ""))}">'
            f'{_escape(getattr(first, "full_name", ""))}</a> e '
            f'<a href="{_repo_path(getattr(second, "full_name", ""))}">'
            f'{_escape(getattr(second, "full_name", ""))}</a> '
            "juntos cobrem."
        )
        tone = "fusion"
    else:
        title = "Não existe"
        icon = ICON_GAP
        detail = (
            "O catálogo não cobre essa busca. A demanda foi registrada no mural, "
            "e a lacuna está aberta para quem quiser construir a alternativa que falta."
        )
        tone = "gap"

    verdict_html = (
        f'<div class="verdict verdict--{tone}">'
        f'<div class="seal">{icon}</div>'
        "<div>"
        f"<h2>{_escape(title)}</h2>"
        f"<p>{detail}</p>"
        "</div></div>"
    )

    if candidates:
        cards = "".join(_candidate_card(candidate) for candidate in candidates)
        candidates_html = f'<div class="cand-list">{cards}</div>'
    elif verdict == "GAP":
        candidates_html = (
            '<p class="no-data">Nenhum repositório do catálogo coincide com essa '
            "busca. A lista de candidatos está vazia de propósito: um repositório "
            "que não casa com nenhum termo da pergunta não é um candidato.</p>"
        )
    else:
        candidates_html = '<p class="muted">Nenhum candidato ranqueado.</p>'

    share_url = base_url + "/search?q=" + quote(query, safe="") if base_url else ""
    if verdict == "GAP":
        share_text = (
            f"Procurei “{query}” no repository.best e o catálogo open source "
            "não cobre essa busca — a demanda está aberta."
        )
    else:
        share_text = f"No repository.best: “{query}” — {title.lower()}."

    flywheel = ""
    if verdict == "GAP":
        flywheel = f"""
<section>
<h2>Esta lacuna pode virar produto</h2>
<div class="note">
<p style="margin:0 0 .75rem">
A demanda que você acabou de registrar é pública. <strong>Compartilhe com quem
pode construir</strong> — quem vê a demanda, monta a alternativa. O mural é
ordenado por repetição: quanto mais gente procura, mais visível fica.
</p>
{_share_links(share_url, share_text)}
<p style="margin:.85rem 0 0" class="small">
<a href="/unanswered">Ver o mural completo</a> ·
<a href="/embed">Embutir o mural no seu site</a> ·
<a href="/unanswered.xml">Assinar por RSS</a>
</p>
</div>
</section>
"""
    elif share_url:
        flywheel = f"""
<section>
<h2>Leve esta busca com você</h2>
<div class="note">
<p style="margin:0 0 .75rem">
O veredito é público e o link é o mesmo para qualquer pessoa. Compartilhar
a busca traz mais gente para o catálogo — e mais buscas.
</p>
{_share_links(share_url, share_text)}
</div>
</section>
"""

    threshold = getattr(result, "threshold_used", None)
    body = f"""
<section style="margin-bottom:1.5rem">
{_search_form(f"buscar de novo: {query}")}
</section>

<section>
{verdict_html}
</section>

<section>
<h2>Candidatos ranqueados</h2>
{candidates_html}
<p class="small muted" style="margin-top:1rem">Limiar usado: {_escape(threshold)}.</p>
</section>

{flywheel}
"""
    return _layout(
        f"Busca: {query} - repository.best",
        body,
        description=f"Veredito do catálogo para “{query}”: {title.lower()}.",
        og_url=share_url,
        og_image=(base_url.rstrip("/") + "/og.png") if base_url else "",
    )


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
        f'<td><strong>{_escape(getattr(pick, "model_id", ""))}</strong><br>'
        f'<span class="small muted">{_escape(getattr(pick, "hf_repo", ""))}</span></td>'
        f"<td>{_escape(getattr(pick, 'runtime', ''))}</td>"
        f"<td>{_escape(vram_text)}</td>"
        f"<td>{_escape(perf_text)}</td>"
        f'<td><span class="badge">{_escape(confidence)}</span></td>'
        f"<td>{_escape(runs_text)}<br>"
        f'<span class="small muted">{source_text}</span></td>'
        "</tr>"
    )


def render_repo(repo: Mapping[str, Any], picks: Any, base_url: str = "") -> str:
    """The repository page, with the bestmodel widget."""
    full_name = str(repo.get("full_name") or "")
    topics = repo.get("topics") or ()
    topics_text = ", ".join(str(topic) for topic in topics)
    license_spdx = repo.get("license_spdx")
    license_text = license_spdx if license_spdx else "sem licença declarada"
    html_url = repo.get("html_url") or ""
    source_link = (
        f'<a href="{_escape(html_url)}">{_escape(html_url)}</a>' if html_url else "sem dado"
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
            '<div class="table-wrap"><table><thead><tr>'
            "<th>Modelo</th><th>Runtime</th><th>VRAM pico</th>"
            "<th>Desempenho</th><th>Confiança</th><th>Evidência</th>"
            "</tr></thead><tbody>" + rows + "</tbody></table></div>"
        )
    else:
        widget_table = (
            '<p class="no-data">A API do bestmodel não tem medição para esta '
            "máquina: sem dado, e nenhum número é inventado aqui.</p>"
        )

    floor_html = (
        '<p class="small muted" style="margin-top:.75rem">Nível de confiança '
        f"declarado do conjunto: <code>{_escape(floor)}</code>.</p>"
        if floor
        else ""
    )
    snapshot_html = (
        '<p class="small muted" style="margin-top:.35rem">Instantâneo da fonte: '
        f'<span title="{_escape(snapshot_at)}">{_escape(_date_br(snapshot_at))}</span>.</p>'
        if snapshot_at
        else ""
    )

    share_url = base_url + _repo_path(full_name) if base_url else ""
    owner, _, name = full_name.partition("/")
    title_html = (
        f'<h1 class="repo-title"><span class="owner">{_escape(owner)}</span>'
        f'<span class="sep">/</span>{_escape(name)}</h1>'
        if name
        else f"<h1 class=\"repo-title\">{_escape(full_name)}</h1>"
    )
    stars_text = _thousands(repo.get("stars") or 0)
    pushed_raw = str(repo.get("pushed_at") or "")
    pushed_text = _date_br(pushed_raw)
    body = f"""
<section style="margin-bottom:1.5rem">
{title_html}
<p class="lead">{_escape(repo.get("description") or "")}</p>
<div class="meta" style="display:flex;gap:.4rem;flex-wrap:wrap;margin-top:.75rem">
<span class="badge badge--cat">{_escape(repo.get("category") or "")}</span>
<span class="badge">substitui {_escape(repo.get("saas_replaced") or "")}</span>
<span class="badge">{_escape(stars_text)} estrelas</span>
<span class="badge">{_escape(license_text)}</span>
</div>
</section>

<section>
<div class="grid-repo">
<div class="card">
<h3>Ficha do repositório</h3>
<dl class="meta">
<dt>Categoria</dt><dd>{_escape(repo.get("category") or "")}</dd>
<dt>Substitui</dt><dd>{_escape(repo.get("saas_replaced") or "")}</dd>
<dt>Estrelas</dt><dd>{_escape(stars_text)}</dd>
<dt>Licença</dt><dd>{_escape(license_text)}</dd>
<dt>Último push</dt><dd><span title="{_escape(pushed_raw)}">{_escape(pushed_text)}</span></dd>
<dt>Tópicos</dt><dd>{_escape(topics_text) if topics_text else "sem dado"}</dd>
<dt>Código</dt><dd>{source_link}</dd>
</dl>
</div>
<div class="card">
<h3>Modelo que roda na máquina de referência</h3>
<p class="small muted" style="margin:.35rem 0 .5rem">
Intenção: {_escape(intent)} · Máquina: {_escape(gpu)} ·
VRAM: {_escape(vram_gib) if vram_gib is not None else "sem dado"} GiB
</p>
<p class="small muted" style="margin:0 0 .85rem">
Fonte: API pública do bestmodel, contrato <code>model-pick-v1</code>. Todo
número abaixo vem da resposta da fonte, com o nível de confiança que ela
declarou.
</p>
{widget_table}
{floor_html}
{snapshot_html}
</div>
</div>
</section>

<section>
<div class="note">
{_share_links(share_url, f"{full_name} no repository.best — a alternativa open source que responde a esta busca.") if share_url else ""}
</div>
</section>
"""
    return _layout(
        f"{full_name} - repository.best",
        body,
        description=str(repo.get("description") or ""),
        og_url=share_url,
        og_image=(base_url.rstrip("/") + "/og.png") if base_url else "",
    )


def render_error(title: str, message: str, base_url: str = "") -> str:
    """An error page, with the title and the reason of the failure."""
    body = f"""
<section>
<div class="card" style="text-align:center;padding:2.5rem 1.25rem">
<h1 style="margin-bottom:.5rem">{_escape(title)}</h1>
<p class="lead" style="margin:0 auto 1.5rem">{_escape(message)}</p>
{_search_form()}
<p style="margin:0"><a href="/">Voltar para a página inicial</a></p>
</div>
</section>
"""
    return _layout(f"{title} - repository.best", body, description=message)


def render_wall(entries: Sequence[Mapping[str, Any]], base_url: str = "") -> str:
    """The public wall of searches the catalog did not cover."""
    if entries:
        cards = []
        for entry in entries:
            query = str(entry.get("query") or "")
            link = base_url + "/search?q=" + quote(query, safe="") if base_url else ""
            cards.append(
                '<div class="card demand">'
                "<div>"
                f'<a class="q" href="/search?q={_escape(query)}">{_escape(query)}</a>'
                f'<div class="when">primeira vez {_date_br(entry.get("first_seen"))}'
                f' · última vez {_date_br(entry.get("last_seen"))}</div>'
                "</div>"
                f'<span class="count">{_escape(entry.get("occurrences") or 0)}× pedido</span>'
                "</div>"
            )
        table = "".join(cards)
    else:
        table = '<p class="muted">Nenhuma busca sem resposta ainda.</p>'

    body = f"""
<section>
<h1>Mural de buscas sem resposta</h1>
<p class="lead">
O que o catálogo ainda não cobre. A demanda mais repetida fica no topo: é ela
que diz o que o diretório ainda não tem — e o que dá para construir.
</p>
<div class="grid" style="gap:.6rem">{table}</div>
</section>

<section>
<h2>Espalhe o mural</h2>
<div class="note">
<p style="margin:0 0 .75rem">
O mural é público e cresce com o uso. Três caminhos para levar a demanda
para mais gente:
</p>
{_share_links(base_url + "/unanswered", "repository.best — o Mural de Buscas sem Resposta") if base_url else ""}
<p style="margin:.85rem 0 0" class="small">
<a href="/embed">Embutir o mural no seu site</a> ·
<a href="/unanswered.xml">Assinar o RSS</a>
</p>
</div>
</section>
"""
    return _layout(
        "Mural de buscas sem resposta - repository.best",
        body,
        description=(
            "As buscas que o catálogo do repository.best não cobre: cada uma é "
            "uma demanda registrada, aberta para quem quiser construir a "
            "alternativa open source que falta."
        ),
        og_url=(base_url + "/unanswered") if base_url else "",
        og_image=(base_url.rstrip("/") + "/og.png") if base_url else "",
    )


def render_embed_page(base_url: str = "") -> str:
    """The page that explains how to embed the wall on another site."""
    origin = base_url.rstrip("/")
    snippet = (
        f'<iframe src="{origin}/embed/mural" width="100%" height="320" '
        'style="border:0;border-radius:14px" title="Mural de buscas sem resposta"></iframe>'
    )
    body = f"""
<section>
<h1>Widget do mural</h1>
<p class="lead">
Um iframe e nada mais. Quem embute o mural traz gente para o diretório, e o
mural mostra a demanda que essa pessoa não achou — o começo do ciclo.
</p>
<div class="grid-2">
<div class="card">
<h3>O código</h3>
<pre><code>{_escape(snippet)}</code></pre>
<div class="share">
<span class="label">Copiar</span>
<button class="btn btn--ghost btn--sm" type="button" data-copy="{_escape(snippet)}" data-toast="Código copiado">Código do widget</button>
</div>
<p class="small muted" style="margin-top:.75rem">
A altura é livre: ajuste pelo atributo <code>height</code>.
</p>
</div>
<div class="card">
<h3>Como ele se paga</h3>
<p class="muted small" style="margin:.35rem 0 0">
Cada visitante do widget vê a demanda mais pedida. Ao clicar, ele chega na
busca — que, se o catálogo não cobrir, registra uma demanda nova. O mural
cresce, a demanda mais repetida sobe, e o diretório ganha o que falta.
</p>
</div>
</div>
</section>

<section>
<h2>Prévia real</h2>
<p class="muted small" style="margin:.25rem 0 .85rem">
O widget é servido pelo próprio diretório. O que está abaixo é ele rodando,
sem mockup.
</p>
<div class="embed-preview">{snippet}</div>
</section>
"""
    return _layout(
        "Widget do mural - repository.best",
        body,
        description="O widget para embutir o Mural de Buscas sem Resposta em outro site.",
        og_url=(base_url + "/embed") if base_url else "",
        og_image=(base_url.rstrip("/") + "/og.png") if base_url else "",
    )


def render_embed_widget(
    entries: Sequence[Mapping[str, Any]], base_url: str = ""
) -> str:
    """The wall as a standalone widget, to be embedded in another site.

    It brings its own small stylesheet: the widget has to look right inside
    a page that is not this one.
    """
    origin = base_url.rstrip("/")
    if entries:
        items = "".join(
            f'<li><a href="{origin}/search?q={quote(str(entry.get("query") or ""), safe="")}">'
            f'{_escape(entry.get("query") or "")}</a> '
            f'<span class="n">{_escape(entry.get("occurrences") or 0)}×</span></li>'
            for entry in entries
        )
        listing = f'<ul class="embed-list">{items}</ul>'
    else:
        listing = '<p class="empty">Nenhuma busca sem resposta ainda.</p>'

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mural de buscas sem resposta - repository.best</title>
<style>
body.embed {{
  margin: 0; background: transparent;
  font: 14px/1.5 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  color: #10131a;
}}
body.embed .embed-card {{
  border: 1px solid #e4e7ec; border-radius: 14px; background: #fff; padding: .9rem 1rem;
}}
body.embed h3 {{ font-size: .95rem; margin: 0 0 .55rem; display: flex; gap: .5rem; align-items: baseline; }}
body.embed h3 a {{ color: #5b6472; font-weight: 500; font-size: .8rem; }}
body.embed .embed-list {{ list-style: none; margin: 0; padding: 0; }}
body.embed .embed-list li {{
  padding: .4rem 0; border-bottom: 1px solid #eef0f3; font-size: .88rem;
  display: flex; justify-content: space-between; gap: .75rem;
}}
body.embed .embed-list li:last-child {{ border-bottom: 0; }}
body.embed .embed-list a {{ color: #10131a; text-decoration: none; font-weight: 600; }}
body.embed .embed-list a:hover {{ text-decoration: underline; }}
body.embed .n {{ color: #4c6ef5; font-weight: 700; font-size: .8rem; }}
body.embed .empty {{ color: #5b6472; margin: 0; font-size: .88rem; }}
@media (prefers-color-scheme: dark) {{
  body.embed {{ color: #eef1f6; }}
  body.embed .embed-card {{ border-color: #262c37; background: #151922; }}
  body.embed .embed-list li {{ border-color: #232832; }}
  body.embed .embed-list a {{ color: #eef1f6; }}
  body.embed h3 a, body.embed .empty {{ color: #9aa4b2; }}
}}
</style>
</head>
<body class="embed">
<div class="embed-card">
<h3>Mural de buscas sem resposta <a href="{origin}/unanswered">no repository.best →</a></h3>
{listing}
</div>
</body>
</html>
"""
