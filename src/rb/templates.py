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

from . import bestmodel, model_widget, numbers
from .i18n import category_label, is_english, language_urls, t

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
  --series-2: #e8590c;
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
    --series-2: #ffa94d;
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
.badge--state { color: var(--ok); background: var(--ok-soft); border-color: transparent; }
.badge--state[data-state="abandonado"], .badge--state[data-state="inativo"] {
  color: var(--danger); background: var(--danger-soft);
}
.badge--state[data-state="movimento baixo"], .badge--state[data-state="sem release recente"],
.badge--state[data-state="arquivado"] {
  color: var(--warn); background: var(--warn-soft);
}
.badge--origin { color: var(--muted); background: transparent; font-weight: 650; }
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
/* The grid item can shrink below the width of its content: without this
   the model table would push the page wider than the screen. */
.grid-repo > * { min-width: 0; }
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
/* A lacuna do pool: a parte que diz como a lacuna fecha. */
.measure-cta {
  margin-top: .9rem; padding: 1.1rem 1.2rem 1.2rem;
  border: 1px solid var(--line); border-left: 3px solid var(--accent);
  border-radius: var(--radius); background: var(--surface);
}
.measure-cta-title { margin: 0 0 .4rem; font-weight: 700; color: var(--ink); }
.measure-cta-body { margin: 0 0 .8rem; color: var(--muted); font-size: .92rem; }
.measure-cta-doors { margin: 0 0 .8rem; padding-left: 1.1rem; }
.measure-cta-doors li { margin-bottom: .5rem; color: var(--muted); font-size: .9rem; }
.measure-cta-doors strong { color: var(--ink); }
.measure-cta-note { margin: 0; color: var(--faint); font-size: .82rem; }
.measure-cta-cmd {
  display: inline-block; margin: .2rem 0;
  padding: .18rem .45rem; border: 1px solid var(--line); border-radius: 4px;
  background: var(--bg); color: var(--ink);
  font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace;
  font-size: .82rem;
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

/* ── maturity panel ─────────────────────────────────────────────────────── */
.panel {
  background: var(--surface); border: 1px solid var(--line);
  border-radius: var(--radius); padding: 1.25rem 1.35rem;
}
.panel-head { display: flex; align-items: center; gap: .7rem; flex-wrap: wrap; margin-bottom: .35rem; }
.panel-head h2 { margin: 0; }
.state-pill {
  display: inline-flex; align-items: center; gap: .35rem;
  font-size: .78rem; font-weight: 700; text-transform: uppercase; letter-spacing: .05em;
  padding: .22rem .65rem; border-radius: 999px;
  background: var(--ok-soft); color: var(--ok);
  border: 1px solid color-mix(in srgb, var(--ok) 28%, transparent);
}
.state-pill[data-state="abandonado"], .state-pill[data-state="inativo"] {
  background: var(--danger-soft); color: var(--danger);
  border-color: color-mix(in srgb, var(--danger) 28%, transparent);
}
.state-pill[data-state="movimento baixo"], .state-pill[data-state="sem release recente"] {
  background: var(--warn-soft); color: var(--warn);
  border-color: color-mix(in srgb, var(--warn) 28%, transparent);
}
.facts {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(7.2rem, 1fr));
  gap: .55rem; margin: .9rem 0 1.35rem;
}
.fact {
  background: var(--surface-2); border: 1px solid var(--line);
  border-radius: var(--radius-sm); padding: .55rem .7rem;
}
.fact .k {
  display: block; font-size: .72rem; text-transform: uppercase;
  letter-spacing: .06em; color: var(--faint);
}
.fact .v { display: block; font-size: 1.12rem; font-weight: 700; letter-spacing: -.02em; }
.signals {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(13.5rem, 1fr));
  gap: .6rem; margin-top: .7rem;
}
.signal {
  background: var(--surface-2); border: 1px solid var(--line);
  border-radius: var(--radius-sm); padding: .65rem .8rem;
}
.signal .k { display: block; font-size: .78rem; color: var(--muted); }
.signal .v {
  display: flex; align-items: baseline; gap: .35rem;
  font-size: 1.28rem; font-weight: 700; letter-spacing: -.02em; line-height: 1.25;
}
.signal .v .trend { font-size: .9rem; }
.signal .v .trend.up { color: var(--ok); }
.signal .v .trend.down { color: var(--danger); }
.signal .v .trend.flat { color: var(--faint); }
.signal .d { display: block; font-size: .79rem; color: var(--muted); }
.signal .src { display: block; font-size: .72rem; color: var(--faint); margin-top: .2rem; }
.charts { display: grid; gap: 1.4rem; margin-top: 1.5rem; }
.chart h4 { margin: 0 0 .2rem; font-size: .95rem; }
.chart .cap { font-size: .8rem; color: var(--muted); margin: 0 0 .6rem; }
.chart .sample-note { font-size: .78rem; color: var(--faint); margin: .55rem 0 0; }
.chart .insight {
  margin: .7rem 0 0; padding: .55rem .75rem; font-size: .84rem; line-height: 1.45;
  color: var(--ink); background: var(--accent-soft);
  border: 1px solid color-mix(in srgb, var(--accent) 18%, transparent);
  border-radius: var(--radius-sm);
}
.chartset { margin-top: 1.6rem; }
.chartset .chips { display: flex; gap: .4rem; flex-wrap: wrap; margin: 0 0 1.1rem; }
.chartset .chip {
  font-family: inherit; font-size: .8rem; font-weight: 600; cursor: pointer;
  padding: .32rem .78rem; border-radius: 999px;
  border: 1px solid var(--line); background: var(--surface-2); color: var(--muted);
}
.chartset .chip:hover { border-color: var(--accent); color: var(--ink); }
.chartset .chip[aria-pressed="true"] {
  background: var(--accent); color: var(--accent-ink); border-color: transparent;
}
.chartset .chip:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.chartset .chart[hidden] { display: none; }
.checklist { list-style: none; margin: .3rem 0 0; padding: 0; display: grid; gap: .4rem; }
.checklist li { display: flex; align-items: baseline; gap: .6rem; font-size: .92rem; }
.checklist .mark { font-weight: 700; width: 1rem; text-align: center; }
.checklist li.yes .mark { color: var(--ok); }
.checklist li.no .mark { color: var(--faint); }
.checklist li.no .what { color: var(--faint); }
svg.chart-svg { width: 100%; height: auto; display: block; }
.legend { display: flex; gap: 1rem; flex-wrap: wrap; font-size: .76rem; color: var(--muted); margin-top: .45rem; }
.legend .sw { display: inline-block; width: .65rem; height: .65rem; border-radius: 3px; margin-right: .3rem; vertical-align: -1px; }
.panel-note { font-size: .78rem; color: var(--faint); margin: 1.1rem 0 0; }
.compare-check { display: flex; align-items: flex-start; padding-top: .15rem; }
.compare-check input { width: 1rem; height: 1rem; accent-color: var(--accent); cursor: pointer; }
.compare-bar { display: flex; gap: .8rem; align-items: center; flex-wrap: wrap; margin-top: .9rem; }
.compare-bar .btn[disabled] { opacity: .45; cursor: not-allowed; }
.compare-picker { display: flex; gap: .5rem; align-items: center; flex-wrap: wrap; margin-top: .9rem; }
.compare-picker label { font-size: .82rem; font-weight: 600; color: var(--muted); }
.compare-picker select, .compare-form select {
  font-family: inherit; font-size: .88rem; padding: .42rem .6rem;
  border: 1px solid var(--line); border-radius: var(--radius-sm);
  background: var(--surface); color: var(--ink); max-width: 100%;
}
.compare-form { display: grid; gap: .55rem; justify-items: start; max-width: 34rem; margin-top: 1.2rem; }
.compare-form label { font-size: .82rem; font-weight: 600; color: var(--muted); }
.compare-form select { width: 100%; }
.compare-head { display: grid; gap: 1rem; grid-template-columns: repeat(auto-fit, minmax(18rem, 1fr)); margin-top: 1.4rem; }
.compare-card h3 { margin: 0 0 .35rem; font-size: 1rem; word-break: break-word; }
.compare-card h3 a { text-decoration: none; }
.compare-actions { margin-top: .9rem; }
.compare-table th[scope="row"] { text-align: left; font-weight: 600; color: var(--ink); }
.compare-table td { text-align: right; font-variant-numeric: tabular-nums; }
.compare-table td.lead { color: var(--ok); font-weight: 700; }
.compare-table td.ratio { color: var(--faint); font-size: .82rem; }
.compare-table thead th { font-size: .74rem; text-transform: uppercase; letter-spacing: .04em; color: var(--faint); }
.widget-section { margin-top: 2.2rem; }
/* A parte de IA local é uma seção como outra: a pergunta é forte, mas a
   página não grita. O vermelho dizia "cuidado"; o que a seção diz é
   "esta é a última dependência do caminho". */
.widget-section.token-layer {
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--surface);
  padding: 1.1rem 1.15rem 1.25rem;
}
.widget-section.token-layer .widget-title { color: var(--ink); }
.widget-section.token-layer .card { border-color: var(--line); }
.widget-title { margin: 0 0 .8rem; font-size: 1.15rem; }
.local-q {
  font-size: 1.05rem; font-weight: 600; color: var(--ink); margin: .2rem 0 1rem;
}
.rig-form { margin: 0; }
.rig-q { margin: 0 0 .55rem; font-weight: 600; color: var(--ink); }
.rig-fields {
  display: grid; gap: .45rem .6rem; align-items: center;
  grid-template-columns: auto minmax(9rem, 14rem) auto minmax(5rem, 8rem) auto;
}
.rig-fields label { font-size: .82rem; color: var(--muted); }
.rig-fields select, .rig-fields input {
  padding: .55rem .6rem; font-size: .95rem; font-family: inherit;
  border: 1px solid var(--line); border-radius: var(--radius-sm);
  background: var(--surface); color: var(--ink); min-width: 0;
}
.rig-fields select:focus, .rig-fields input:focus { outline: 2px solid var(--accent); outline-offset: 1px; }
.rig-fields .btn { white-space: nowrap; }
@media (max-width: 40rem) {
  .rig-fields { grid-template-columns: 1fr; }
  .rig-fields label { margin-top: .35rem; }
  .rig-fields .btn { width: 100%; }
}
.widget-why {
  background: var(--accent-soft); border: 1px solid color-mix(in srgb, var(--accent) 22%, transparent);
  border-radius: var(--radius-sm); padding: .8rem .95rem; margin: 0 0 1rem;
}
.widget-why p { margin: 0; font-size: .9rem; color: var(--ink); }
.picks { display: grid; gap: .8rem; grid-template-columns: repeat(auto-fit, minmax(16rem, 1fr)); }
.pick {
  border: 1px solid var(--line); border-radius: var(--radius);
  background: var(--surface-2); padding: .85rem .95rem .95rem;
}
.pick-head { display: flex; align-items: center; justify-content: space-between; gap: .5rem; }
.pick-head strong { font-size: .92rem; line-height: 1.3; word-break: break-word; }
.pick-sub { margin: .25rem 0 0; font-size: .76rem; color: var(--faint); word-break: break-all; }
.pick-numbers { display: grid; grid-template-columns: 1fr 1fr; gap: .5rem .75rem; margin: .7rem 0 0; }
.pick-numbers dt { font-size: .68rem; text-transform: uppercase; letter-spacing: .04em; color: var(--faint); }
.pick-numbers dd { margin: .1rem 0 0; font-size: .88rem; font-weight: 600; color: var(--ink); }
.pick-source { margin: .7rem 0 0; font-size: .72rem; color: var(--faint); word-break: break-all; }
.intent-switch { display: flex; gap: .35rem; flex-wrap: wrap; margin: .6rem 0 .9rem; }
.intent-switch a {
  font-size: .82rem; font-weight: 600; padding: .25rem .7rem; border-radius: 999px;
  border: 1px solid var(--line); color: var(--muted); background: var(--surface-2);
}
.intent-switch a[aria-current="true"] {
  background: var(--accent); color: var(--accent-ink); border-color: transparent;
}
.intent-switch a:hover { text-decoration: none; border-color: var(--accent); }

@media (max-width: 40rem) {
  .search { flex-direction: column; }
  .search .btn { width: 100%; }
  .score { min-width: 5rem; }
  dl.meta { grid-template-columns: 1fr; gap: .1rem; }
  dl.meta dt { margin-top: .5rem; }
  .cand { flex-direction: column; gap: .6rem; }
  .facts { grid-template-columns: repeat(auto-fit, minmax(6rem, 1fr)); }
}
"""

# The little script of the pages: copy to clipboard, with a toast that says
# it worked, and the "/" key focusing the search box.
SCRIPT = """
(function () {
  var english = document.documentElement.lang === 'en';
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

  // The comparison: two marked candidates go to the comparison page.
  var compareBoxes = document.querySelectorAll('[data-compare]');
  var compareGo = document.querySelector('[data-compare-go]');
  if (compareBoxes.length && compareGo) {
    var refresh = function () {
      var marked = [];
      compareBoxes.forEach(function (box) {
        if (box.checked) { marked.push(box.getAttribute('data-compare')); }
      });
      compareGo.disabled = marked.length !== 2;
      compareGo.textContent = marked.length === 2
        ? (english ? 'Compare ' : 'Comparar ') + marked[0] + (english ? ' with ' : ' com ') + marked[1]
        : (english ? 'Compare the marked ones' : 'Comparar os marcados');
    };
    compareBoxes.forEach(function (box) {
      box.addEventListener('change', refresh);
    });
    compareGo.addEventListener('click', function () {
      var marked = [];
      compareBoxes.forEach(function (box) {
        if (box.checked) { marked.push(box.getAttribute('data-compare')); }
      });
      if (marked.length === 2) {
        window.location.href = '/compare?a=' + encodeURIComponent(marked[0]) +
          '&b=' + encodeURIComponent(marked[1]);
      }
    });
  }

  // The chart switcher of the maturity panel: the reader chooses which
  // metric to look at. Without JavaScript every chart stays visible.
  document.querySelectorAll('[data-chartset]').forEach(function (set) {
    var chips = set.querySelectorAll('.chip[data-chart]');
    var panels = set.querySelectorAll('[data-chart-panel]');
    if (!chips.length || !panels.length) { return; }
    var apply = function (wanted, pressed) {
      chips.forEach(function (other) {
        other.setAttribute('aria-pressed', other === pressed ? 'true' : 'false');
      });
      panels.forEach(function (panel) {
        var name = panel.getAttribute('data-chart-panel');
        panel.hidden = wanted !== 'todos' && name !== wanted;
      });
    };
    chips.forEach(function (chip) {
      chip.addEventListener('click', function () {
        apply(chip.getAttribute('data-chart'), chip);
      });
    });
    // With JavaScript the panel opens on one metric: the one the URL
    // asks for (#ritmo, #prs, ...) or the first. Without JavaScript every
    // chart stays on the page, stacked.
    var wanted = (window.location.hash || '').replace('#', '');
    var start = chips[0];
    chips.forEach(function (chip) {
      if (chip.getAttribute('data-chart') === wanted) { start = chip; }
    });
    apply(start.getAttribute('data-chart'), start);
  });

  // The form of the machine: choosing a rig writes its memory in the
  // field, so the reader only has to correct it when their card is not
  // the full one.
  document.querySelectorAll('[data-rig-select]').forEach(function (select) {
    var field = select.form && select.form.querySelector('#vram');
    if (!field) { return; }
    var write = function () {
      var option = select.options[select.selectedIndex];
      var memory = option && option.getAttribute('data-vram');
      if (memory) { field.value = memory; }
    };
    select.addEventListener('change', write);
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
    """A number in the language of the reader: 66.200 or 66,200."""
    return numbers.number(value)


def _decimal(value: object, places: int = 1) -> str:
    """A decimal in the language of the reader: 21,5 or 21.5."""
    return numbers.decimal(value, places)


def _date(value: object) -> str:
    """An ISO instant as a date in the language of the reader."""
    return numbers.date(value)


_STATUS = {"ativo", "arquivado", "inativo"}


def _field(item: Any, key: str) -> str:
    """One optional field of a repository or of a scored candidate."""
    if isinstance(item, Mapping):
        return str(item.get(key) or "")
    return str(getattr(item, key, "") or "")


def _catalog_badges(item: Any) -> str:
    """The discreet provenance of a repository catalogued from a bookmark.

    Empty when the repository has none of these fields, so the cards of
    the original catalog stay as they were.
    """
    parts: list[str] = []
    if _field(item, "origem") == "bookmark-x":
        parts.append(
            f'<span class="badge badge--origin">{_escape(t("Bookmark X"))}</span>'
        )
    status = _field(item, "status_ativo")
    if status in _STATUS:
        parts.append(
            f'<span class="badge badge--state" data-state="{_escape(status)}">'
            f"{_escape(t(status))}</span>"
        )
    when = _field(item, "data_catalogacao")
    if when:
        parts.append(
            "<span class=\"badge\">"
            + _escape(t("Catalogado em {date}", date=_date(when)))
            + "</span>"
        )
    return "".join(parts)


def _category_badge(slug: str, *, only_labeled: bool = False) -> str:
    """The category chip. Unlabeled slugs can be omitted."""
    label = category_label(slug)
    if only_labeled and label == slug:
        return ""
    if not label:
        return ""
    return f'<span class="badge badge--cat">{_escape(label)}</span>'


def _html_lang() -> str:
    """The language the page declares."""
    return "en" if is_english() else "pt-BR"


def og_image_url(base_url: str) -> str:
    """The image of the social preview, in the language of the page."""
    if not base_url:
        return ""
    return base_url.rstrip("/") + "/og.png" + ("?lang=en" if is_english() else "")


def _language_links() -> tuple[str, str]:
    """The link of the other language, and the alternates of the head.

    Both are empty when the page is rendered outside a request.
    """
    links = language_urls()
    if not links:
        return "", ""
    other, label = ("pt", "Português") if is_english() else ("en", "English")
    code = "pt-BR" if other == "pt" else "en"
    alternates = "".join(
        f'<link rel="alternate" hreflang="{"pt-BR" if key == "pt" else key}" href="{_escape(url)}">'
        for key, url in links.items()
    )
    switch = f'<a href="{_escape(links[other])}" hreflang="{code}" lang="{code}">{label}</a>'
    return switch, alternates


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
        f'<div class="share"><span class="label">{t("Compartilhar")}'
        '</span><button class="btn btn--ghost btn--sm" type="button" data-copy="'
        f'{_escape(url)}" data-toast="Link copiado">{t("Copiar link")}'
        '</button><a class="btn btn--ghost btn--sm" target="_blank" rel="noopener" href="https://x.com/intent/post?text='
        f'{quoted_text}&amp;url={quoted_url}'
        '">X</a><a class="btn btn--ghost btn--sm" target="_blank" rel="noopener" href="https://www.linkedin.com/sharing/share-offsite/?url='
        f'{quoted_url}'
        '">LinkedIn</a><a class="btn btn--ghost btn--sm" target="_blank" rel="noopener" href="https://wa.me/?text='
        f'{quoted_text}%20{quoted_url}'
        f'">WhatsApp</a><a class="btn btn--ghost btn--sm" href="mailto:?subject={subject}'
        f'&amp;body={body}">{t("E-mail")}</a></div>'
    )


def _layout(
    title: str,
    body: str,
    description: str = "",
    og_url: str = "",
    og_image: str = "",
) -> str:
    """The page frame: the title, the navigation and the body."""
    switch, alternates = _language_links()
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
<html lang="{_html_lang()}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_escape(title)}</title>
{description_html}
{social}
{alternates}
<link rel="alternate" type="application/rss+xml" title="{t("Mural de buscas sem resposta")}" href="/unanswered.xml">
<style>{STYLE}</style>
</head>
<body>
<a class="skip" href="#conteudo">{t("Pular para o conteúdo")}</a>
<header class="top">
<div class="shell">
<a class="brand" href="/"><span class="dot"></span><span>repository.best</span></a>
<nav class="top-nav">
<a href="/">{t("Início")}</a>
<a href="/unanswered">{t("Mural")}</a>
<a href="/embed">Widget</a>
<a href="/fusions">{t("Fusões")}</a>
<a href="/llms.txt">llms.txt</a>
{switch}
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
<p>{t("repository.best — diretório de alternativas open source, com veredito de três modos.")}</p>
<a class="btn btn--ghost btn--sm" href="/unanswered.xml">{t("RSS do mural")}</a>
<a class="btn btn--ghost btn--sm" href="/embed">{t("Widget para o seu site")}</a>
</div>
</footer>
<div class="toast" role="status" aria-live="polite"></div>
<script>{SCRIPT}</script>
</body>
</html>
"""


def _search_form(placeholder: str = "") -> str:
    """The search box of the pages."""
    placeholder = placeholder or t("ex.: alternativa ao Datadog para logs")
    return (
        '<form class="search" action="/search" method="get" role="search"><input type="search" name="q" placeholder="'
        f'{_escape(placeholder)}" aria-label="{t("O que você procura")}'
        f'" required><button class="btn" type="submit">{t("Buscar")}</button></form>'
    )


def _wall_items(entries: Sequence[Mapping[str, Any]]) -> str:
    """The wall entries as a list, with the demand of each one."""
    if not entries:
        return f'<p class="muted">{t("Nenhuma busca sem resposta ainda.")}</p>'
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
            '<a class="card" style="display:block" href="/search?q=%s"><h3 style="margin:0 0 .15rem">%s</h3><p class="muted small" style="margin:0">'
            f'{t("%s repositórios")}</p></a>'
            % (_escape(name), _escape(category_label(name)), _escape(count))
        )

    examples = "".join(
        f'<a href="/search?q={_escape(query)}">{_escape(query)}</a>'
        for query in map(t, EXAMPLE_QUERIES)
    )

    body = f"""
<section class="hero">
<h1>{t("O open source que substitui o seu SaaS.")}</h1>
<p class="lead">
{t("O diretório responde por")} <strong>{t("intenção")}</strong>{t(", não por nome de produto: você diz o que quer fazer, e ele diz se já existe uma alternativa open source, se existem duas que juntas dão conta, ou se não existe — e nesse caso registra a demanda.")}
</p>
{_search_form()}
<div class="examples">{examples}</div>
</section>

<section>
<h2>{t("Como o diretório fecha o ciclo")}</h2>
<p class="lead">
{t("A demanda que não tem resposta não morre na busca: ela vira página pública, e é isso que traz gente de volta.")}
</p>
<div class="steps">
<div class="step">
<h3>{t("Você procura")}</h3>
<p>{t("Uma busca por intenção, em português ou inglês, com o veredito de três modos.")}</p>
</div>
<div class="step">
<h3>{t("A lacuna vira parede")}</h3>
<p>{t("Se o catálogo não cobre, a demanda entra no Mural de Buscas sem Resposta, com data e contagem.")}</p>
</div>
<div class="step">
<h3>{t("Alguém vê a demanda")}</h3>
<p>{t("Você compartilha, embute o mural no seu site ou assina o RSS. A demanda viaja.")}</p>
</div>
<div class="step">
<h3>{t("Alguém constrói")}</h3>
<p>{t("Com a demanda na frente, a alternativa que falta passa a ter dono — e entra no catálogo.")}</p>
</div>
</div>
</section>

<section>
<h2>{t("Categorias")}</h2>
<p class="lead muted">{t("O que o catálogo já cobre, e quanto de cada coisa.")}</p>
<div class="grid">{"".join(category_cards)}</div>
</section>

<section>
<h2>{t("Mural de buscas sem resposta")}</h2>
<p class="lead muted">
{t("As buscas que o catálogo não cobriu. Cada linha é uma demanda registrada — e a forma mais rápida de criar um produto novo.")}
</p>
<div class="card">{_wall_items(wall_preview)}</div>
<p style="margin-top:1rem">
{_share_links(base_url + "/unanswered", t("repository.best — o Mural de Buscas sem Resposta"), ) if base_url else ""}
</p>
<p>
<a class="btn" href="/unanswered">{t("Ver o mural inteiro")}</a>
<a class="btn btn--ghost" href="/embed">{t("Embutir o mural no meu site")}</a>
</p>
</section>
"""
    return _layout(
        t("repository.best — alternativas open source a produtos SaaS"),
        body,
        description=(
            t("Diretório de alternativas open source a produtos SaaS, com busca por intenção e veredito de três modos: existe, fusão ou não existe.")
        ),
        og_url=base_url or "",
        og_image=og_image_url(base_url),
    )


def _candidate_card(candidate: Any, summary: Mapping[str, Any] | None = None) -> str:
    """One ranked candidate as a card."""
    license_spdx = getattr(candidate, "license_spdx", None)
    license_text = license_spdx if license_spdx else t("sem licença declarada")
    matched = getattr(candidate, "matched_terms", ()) or ()
    score = float(getattr(candidate, "score", 0.0) or 0.0)
    percent = max(0.0, min(100.0, round(score * 100)))
    chips = "".join(f'<span class="chip">{_escape(term)}</span>' for term in matched)
    maturity_html = ""
    if summary:
        state = str(summary.get("state") or "")
        parts = []
        if state:
            parts.append(
                f'<span class="badge badge--state" data-state="{_escape(state)}">'
                f"{_escape(t(state))}</span>"
            )
        if summary.get("commits_per_year"):
            parts.append(
                '<span class="badge">'
                f'{t("{commits_per_year} commits/ano", commits_per_year=_escape(summary["commits_per_year"]))}'
                '</span>'
            )
        if summary.get("contributors"):
            parts.append(
                '<span class="badge">'
                f'{t("{contributors} contribuidores", contributors=_escape(summary["contributors"]))}'
                '</span>'
            )
        if parts:
            maturity_html = f'<div class="meta">{"".join(parts)}</div>'
    full_name = str(getattr(candidate, "full_name", ""))
    return (
        f'<div class="cand"><label class="compare-check" title="{t("marque para comparar")}'
        f'"><input type="checkbox" data-compare="{_escape(full_name)}'
        f'"></label><div><a class="name" href="{_repo_path(full_name)}">{_escape(full_name)}'
        '</a><div class="meta">'
        f'{_category_badge(str(getattr(candidate, "category", "") or ""))}'
        f'{_catalog_badges(candidate)}<span class="badge">{_escape(license_text)}'
        '</span><span class="badge">'
        f'{t("{stars} estrelas", stars=_escape(_thousands(getattr(candidate, "stars", 0))))}'
        '</span></div>'
        + (f'<div class="chips">{chips}</div>' if chips else "")
        + maturity_html
        + "</div>"
        f'<div class="score" title="score {_escape(round(score, 3))}">'
        f'<span class="bar"><i style="width:{percent}%"></i></span>'
        f'<span class="num">{_escape(round(score, 3))}</span>'
        "</div>"
        "</div>"
    )


def render_search(
    query: str,
    result: "SearchResult",
    base_url: str = "",
    summaries: Mapping[str, Mapping[str, Any]] | None = None,
) -> str:
    """The search page: the three-mode verdict and the ranked candidates.

    The summaries carry the short maturity of each candidate, so the
    page shows which of them is alive without another click.
    """
    verdict = getattr(result, "verdict", "GAP")
    primary = getattr(result, "primary", None)
    fusion = getattr(result, "fusion", None)
    candidates = getattr(result, "candidates", ()) or ()

    if verdict == "MATCH" and primary is not None:
        title = t("Existe")
        icon = ICON_MATCH
        detail = (
            f'<a href="{_repo_path(getattr(primary, "full_name", ""))}">'
            f'{_escape(getattr(primary, "full_name", ""))}</a> {t("responde à busca.")}'
        )
        tone = "match"
    elif verdict == "FUSION" and fusion:
        first, second = fusion[0], fusion[1]
        title = t("Fusão")
        icon = ICON_FUSION
        detail = (
            f'{t("Nenhum repositório sozinho cobre a busca, mas")} <a href="'
            f'{_repo_path(getattr(first, "full_name", ""))}">'
            f'{_escape(getattr(first, "full_name", ""))}</a> {t("e")} <a href="'
            f'{_repo_path(getattr(second, "full_name", ""))}">'
            f'{_escape(getattr(second, "full_name", ""))}</a> {t("juntos cobrem.")}'
        )
        tone = "fusion"
    else:
        title = t("Não existe")
        icon = ICON_GAP
        detail = (
            t("O catálogo não cobre essa busca. A demanda foi registrada no mural, e a lacuna está aberta para quem quiser construir a alternativa que falta.")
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
        cards = "".join(
            _candidate_card(
                candidate,
                (summaries or {}).get(str(getattr(candidate, "full_name", ""))),
            )
            for candidate in candidates
        )
        # No GAP, o catálogo não cobre a busca: a lista embaixo são os
        # vizinhos mais próximos, e a página diz que nenhum cobre. Sem
        # essa frase, o leitor lia "Não existe" e depois "Candidatos
        # ranqueados" como se fossem a resposta.
        lead = ""
        if verdict == "GAP":
            lead = (
                '<p class="count">'
                f'{t("Nenhum deles cobre a busca inteira. Estes são os mais próximos, e nenhum chega perto o bastante:")}'
                '</p>'
            )
        candidates_html = (
            f'{lead}<div class="cand-list">{cards}'
            '</div><div class="compare-bar"><span class="small muted">'
            f'{t("Marque dois candidatos para comparar a maturidade deles lado a lado.")}'
            '</span><button type="button" class="btn btn--ghost" data-compare-go disabled>'
            f'{t("Comparar os marcados")}</button></div>'
        )
    elif verdict == "GAP":
        candidates_html = (
            '<p class="no-data">'
            f'{t("Nenhum repositório do catálogo coincide com essa busca. A lista de candidatos está vazia de propósito: um repositório que não casa com nenhum termo da pergunta não é um candidato.")}'
            '</p>'
        )
    else:
        candidates_html = f'<p class="muted">{t("Nenhum candidato ranqueado.")}</p>'

    # O título acompanha o que a lista é: uma lista de candidatos ranqueados
    # ou a constatação de que ela está vazia de propósito.
    if candidates:
        candidates_title = t("Candidatos ranqueados")
    elif verdict == "GAP":
        candidates_title = t("Nenhum candidato para esta busca")
    else:
        candidates_title = t("Candidatos ranqueados")

    share_url = base_url + "/search?q=" + quote(query, safe="") if base_url else ""
    if verdict == "GAP":
        share_text = (
            t("Procurei “{query}” no repository.best e o catálogo open source não cobre essa busca — a demanda está aberta.", query=query)
        )
    else:
        share_text = t("No repository.best: “{query}” — {lower}.", query=query, lower=title.lower())

    flywheel = ""
    if verdict == "GAP":
        flywheel = f"""
<section>
<h2>{t("Esta lacuna pode virar produto")}</h2>
<div class="note">
<p style="margin:0 0 .75rem">
{t("A demanda que você acabou de registrar é pública.")} <strong>{t("Compartilhe com quem pode construir")}</strong> {t("— quem vê a demanda, monta a alternativa. O mural é ordenado por repetição: quanto mais gente procura, mais visível fica.")}
</p>
{_share_links(share_url, share_text)}
<p style="margin:.85rem 0 0" class="small">
<a href="/unanswered">{t("Ver o mural completo")}</a> ·
<a href="/embed">{t("Embutir o mural no seu site")}</a> ·
<a href="/unanswered.xml">{t("Assinar por RSS")}</a>
</p>
</div>
</section>
"""
    elif share_url:
        flywheel = f"""
<section>
<h2>{t("Leve esta busca com você")}</h2>
<div class="note">
<p style="margin:0 0 .75rem">
{t("O veredito é público e o link é o mesmo para qualquer pessoa. Compartilhar a busca traz mais gente para o catálogo — e mais buscas.")}
</p>
{_share_links(share_url, share_text)}
</div>
</section>
"""

    threshold = getattr(result, "threshold_used", None)
    body = f"""
<section style="margin-bottom:1.5rem">
{_search_form(t("buscar de novo: {query}", query=query))}
</section>

<section>
{verdict_html}
</section>

<section>
<h2>{_escape(candidates_title)}</h2>
{candidates_html}
<p class="small muted" style="margin-top:1rem">{t("Limiar usado: {threshold}.", threshold=_escape(threshold))}</p>
</section>

{flywheel}
"""
    return _layout(
        t("Busca: {query} - repository.best", query=query),
        body,
        description=t("Veredito do catálogo para “{query}”: {lower}.", query=query, lower=title.lower()),
        og_url=share_url,
        og_image=og_image_url(base_url),
    )


def _svg_activity(weeks: Sequence[int]) -> str:
    """The commits of each of the last weeks, as bars.

    The last four weeks are the accent color: they are the period the
    panel compares with the four weeks before them.
    """
    if not weeks:
        return ""
    width = 660.0
    height = 132.0
    top = 24.0
    bottom = 26.0
    plot = height - top - bottom
    count = len(weeks)
    gap = 2.0
    bar = (width - gap * (count - 1)) / count
    peak = max(weeks) or 1
    floor = height - bottom

    parts = [
        f'<svg class="chart-svg" viewBox="0 0 {width:.0f} {height:.0f}'
        '" role="img" aria-label="'
        f'{t("Commits por semana nas últimas {count} semanas", count=count)}">',
        f'<line x1="0" y1="{floor:.1f}" x2="{width:.1f}" y2="{floor:.1f}" '
        'stroke="var(--line)" stroke-width="1" />',
        '<text x="0" y="12" font-size="10" fill="var(--faint)">'
        f'{t("pico de {peak} commits numa semana", peak=peak)}</text>',
    ]
    for index, value in enumerate(weeks):
        x = index * (bar + gap)
        height_of_bar = (value / peak) * plot
        y = floor - height_of_bar
        recent = index >= count - 4
        color = "var(--accent)" if recent else "var(--muted)"
        opacity = 0.3 + 0.7 * (value / peak if peak else 0)
        parts.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar:.1f}" height="'
            f'{max(height_of_bar, 0.9):.1f}" rx="1.5" fill="{color}" opacity="{opacity:.2f}'
            f'"><title>{t("{value} commits", value=value)}</title></rect>'
        )
    parts.append(
        f'<text x="0" y="{height - 8}" font-size="10" fill="var(--faint)">{t("mais antigo")}'
        '</text>'
    )
    parts.append(
        f'<text x="{width:.0f}" y="{height - 8}'
        f'" font-size="10" fill="var(--faint)" text-anchor="end">{t("mais recente")}</text>'
    )
    parts.append("</svg>")
    return "".join(parts)


def _svg_merged(months: Sequence[Mapping[str, Any]]) -> str:
    """The pull requests merged in each month, as bars."""
    if not months:
        return ""
    width = 660.0
    height = 176.0
    top = 26.0
    bottom = 34.0
    plot = height - top - bottom
    count = len(months)
    gap = 14.0
    bar = (width - gap * (count - 1)) / count
    peak = max((int(item.get("count") or 0) for item in months), default=0) or 1
    floor = height - bottom

    parts = [
        f'<svg class="chart-svg" viewBox="0 0 {width:.0f} {height:.0f}'
        '" role="img" aria-label="'
        f'{t("Pull requests mesclados por mês nos últimos {count} meses", count=count)}">',
        f'<line x1="0" y1="{floor:.1f}" x2="{width:.1f}" y2="{floor:.1f}" '
        'stroke="var(--line)" stroke-width="1" />',
    ]
    for index, item in enumerate(months):
        value = int(item.get("count") or 0)
        x = index * (bar + gap)
        height_of_bar = (value / peak) * plot
        y = floor - height_of_bar
        partial = bool(item.get("partial"))
        color = "var(--warn)" if partial else "var(--accent)"
        month = str(item.get("month") or "")
        short = f"{month[5:7]}/{month[2:4]}" if len(month) >= 7 else month
        parts.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar:.1f}" height="'
            f'{max(height_of_bar, 0.9):.1f}" rx="2" fill="{color}" opacity="'
            f'{0.45 if partial else 0.9:.2f}"><title>'
            f'{t("{value} PRs mesclados em {month}", value=value, month=month)}</title></rect>'
        )
        parts.append(
            f'<text x="{x + bar / 2:.1f}" y="{max(y - 5, 11):.1f}" font-size="9.5" '
            f'fill="var(--muted)" text-anchor="middle">{value}</text>'
        )
        parts.append(
            f'<text x="{x + bar / 2:.1f}" y="{height - 12}" font-size="9.5" '
            f'fill="var(--faint)" text-anchor="middle">{_escape(short)}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def _svg_merge_time(months: Sequence[Mapping[str, Any]]) -> str:
    """The median time from the opening to the merge of a pull request.

    One point per month, in hours. The volume of PRs says how much
    code moved; this says how fast the project answers its own
    contributors, which is a different question.
    """
    points = [
        (
            str(item.get("month") or ""),
            float(item.get("median")),
            bool(item.get("sampled")),
            int(item.get("sample") or 0),
        )
        for item in months
        if item.get("median") is not None
        # The month in progress is left out: it holds only the pull
        # requests merged so far, which are the fast ones.
        and not item.get("partial")
    ]
    if len(points) < 2:
        return ""
    width = 660.0
    height = 150.0
    top = 26.0
    bottom = 30.0
    plot = height - top - bottom
    left = 30.0
    usable = width - 2 * left
    highest = max(hours for _, hours, _, _ in points) or 1.0
    sampled_here = [point for point in points if point[2]]
    sample_size = max((point[3] for point in sampled_here), default=0)

    coordinates: list[tuple[float, float]] = []
    for index, (_, hours, _, _) in enumerate(points):
        x = left + index * usable / (len(points) - 1)
        y = top + plot - (hours / highest) * (plot - 22)
        coordinates.append((x, y))

    parts = [
        f'<svg class="chart-svg" viewBox="0 0 {width:.0f} {height:.0f}'
        f'" role="img" aria-label="{t("Tempo mediano até o merge, por mês")}">',
        f'<line x1="{left:.1f}" y1="{top + plot:.1f}" x2="{width - left:.1f}" '
        f'y2="{top + plot:.1f}" stroke="var(--line)" stroke-width="1" />',
        f'<polyline fill="none" stroke="var(--accent)" stroke-width="2" '
        f'points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in coordinates)}" />',
    ]
    for index, ((x, y), (month, hours, sampled, _sample)) in enumerate(
        zip(coordinates, points)
    ):
        short = f"{month[5:7]}/{month[2:4]}" if len(month) >= 7 else month
        label = f"{_decimal(hours)} h"
        # A month with more merged pull requests than one search answer
        # holds is measured on a sample. The point is hollow, so the line
        # is not read as more precise than it is.
        paint = (
            'fill="none" stroke="var(--accent)" stroke-width="1.6"'
            if sampled
            else 'fill="var(--accent)"'
        )
        title = t("mediana de {label} em {month}", label=label, month=month)
        if sampled:
            title += f' {t("— medida numa amostra de {sample} PRs", sample=_thousands(_sample))}'
        parts.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" {paint}>'
            f"<title>{_escape(title)}</title></circle>"
        )
        if index in (0, len(points) - 1) or index % 3 == 0:
            parts.append(
                f'<text x="{x:.1f}" y="{max(y - 8, 11):.1f}" font-size="9.5" '
                f'fill="var(--muted)" text-anchor="middle">{label}</text>'
            )
        parts.append(
            f'<text x="{x:.1f}" y="{height - 10}" font-size="9.5" '
            f'fill="var(--faint)" text-anchor="middle">{_escape(short)}</text>'
        )
    parts.append(
        f'<text x="4" y="{top + 4:.1f}" font-size="9.5" fill="var(--faint)">'
        f"{_decimal(highest)} h</text>"
    )
    if sampled_here:
        legend = (
            f'<circle cx="{{cx:.1f}}" cy="{{cy:.1f}}" r="3.5" fill="none" stroke="var(--accent)" stroke-width="1.6" /><text x="{{tx:.1f}}" y="{{ty:.1f}}" font-size="9.5" fill="var(--faint)">'
            f'{t("medida numa amostra de {sample_size} PRs", sample_size=_thousands(sample_size))}'
            '</text>'
        ).format(
            cx=width - left - 178,
            cy=top - 8,
            tx=width - left - 168,
            ty=top - 5,
        )
        parts.append(legend)
    parts.append("</svg>")
    return "".join(parts)


def _svg_compare(series: Sequence[Mapping[str, Any]]) -> str:
    """Two series in one chart, on the same scale.

    The point of a comparison is the scale: two charts side by side,
    each with its own maximum, do not compare anything.
    """
    if len(series) < 2:
        return ""
    values_all: list[float] = []
    for entry in series:
        for value in entry.get("values") or []:
            if value is not None:
                values_all.append(float(value))
    if not values_all:
        return ""
    width = 660.0
    height = 200.0
    top = 28.0
    bottom = 36.0
    left = 46.0
    plot = height - top - bottom
    usable = width - left - 20.0
    highest = max(values_all) or 1.0

    parts = [
        f'<svg class="chart-svg" viewBox="0 0 {width:.0f} {height:.0f}'
        f'" role="img" aria-label="{t("Comparação de duas séries")}">',
    ]
    # The grid and the scale, shared by both series.
    for step in (0.0, 0.5, 1.0):
        y = top + plot - step * plot
        parts.append(
            f'<line x1="{left:.1f}" y1="{y:.1f}" x2="{width - 12:.1f}" '
            f'y2="{y:.1f}" stroke="var(--line)" stroke-width="1" />'
        )
        label = f"{highest * step:.0f}"
        parts.append(
            f'<text x="{left - 8:.1f}" y="{y + 3:.1f}" font-size="10" '
            f'fill="var(--faint)" text-anchor="end">{label}</text>'
        )

    for entry in series:
        values = [v for v in (entry.get("values") or []) if v is not None]
        if not values:
            continue
        color = str(entry.get("color") or "var(--accent)")
        points = []
        for index, value in enumerate(values):
            x = (
                left + index * usable / (len(values) - 1)
                if len(values) > 1
                else left + usable / 2
            )
            y = top + plot - (float(value) / highest) * plot
            points.append((x, y))
        parts.append(
            f'<polyline fill="none" stroke="{color}" stroke-width="2" '
            f'points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in points)}" />'
        )
        for (x, y), value in zip(points, values):
            parts.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{color}">'
                f"<title>{_escape(entry.get('label') or '')}: "
                f"{_escape(value)}</title></circle>"
            )

    # The labels of the x axis, taken from the first series.
    labels = [str(label) for label in (series[0].get("labels") or [])]
    if labels:
        step = max(1, len(labels) // 6)
        # The last label is always written, but only when it does not sit
        # on top of the one before it.
        last = len(labels) - 1
        drawn = [index for index in range(0, len(labels), step)]
        if last not in drawn:
            if last - drawn[-1] < step * 0.7:
                drawn.pop()
            drawn.append(last)
        for index in drawn:
            label = labels[index]
            if not label:
                continue
            x = (
                left + index * usable / (len(labels) - 1)
                if len(labels) > 1
                else left + usable / 2
            )
            parts.append(
                f'<text x="{x:.1f}" y="{height - 12:.1f}" font-size="10" '
                f'fill="var(--faint)" text-anchor="middle">{_escape(label)}</text>'
            )

    # The legend: which line is which.
    legend_x = left
    for entry in series:
        color = str(entry.get("color") or "var(--accent)")
        parts.append(
            f'<circle cx="{legend_x + 4:.1f}" cy="{top - 12:.1f}" r="4" '
            f'fill="{color}" />'
        )
        parts.append(
            f'<text x="{legend_x + 14:.1f}" y="{top - 8:.1f}" font-size="10.5" '
            f'fill="var(--muted)">{_escape(entry.get("label") or "")}</text>'
        )
        legend_x += 22 + len(str(entry.get("label") or "")) * 6
    parts.append("</svg>")
    return "".join(parts)


def _svg_concentration(concentration: Mapping[str, Any]) -> str:
    """How the work is spread between the biggest contributor and the rest.

    One bar, in two pieces. It answers the question a person asks before
    adopting a tool: if the person who wrote most of it leaves, does the
    project stop?
    """
    share = concentration.get("share")
    if share is None:
        return ""
    share = max(0.0, min(100.0, float(share)))
    width = 660.0
    height = 74.0
    left = 4.0
    usable = width - 2 * left
    bar_height = 26.0
    top = 8.0
    first = usable * share / 100.0
    second = usable - first
    who = str(concentration.get("top_contributor") or t("o maior contribuidor"))
    share_label = str(concentration.get("share_label") or "")
    others_label = str(concentration.get("others_label") or "")

    parts = [
        f'<svg class="chart-svg" viewBox="0 0 {width:.0f} {height:.0f}'
        '" role="img" aria-label="'
        f'{t("Concentração do trabalho: {share_label}% de {who}", share_label=share_label, who=who)}'
        '">',
        f'<rect x="{left:.1f}" y="{top:.1f}" width="{first:.1f}" height="{bar_height}" '
        'rx="6" fill="var(--accent)" />',
    ]
    if second > 0.5:
        parts.append(
            f'<rect x="{left + first:.1f}" y="{top:.1f}" width="{second:.1f}" '
            f'height="{bar_height}" rx="6" fill="var(--surface-2)" '
            'stroke="var(--line)" stroke-width="1" />'
        )
    parts.append(
        f'<text x="{left:.1f}" y="{top + bar_height + 18:.1f}" font-size="11" '
        f'fill="var(--ink)">{_escape(who)}: {_escape(share_label)}%</text>'
    )
    parts.append(
        f'<text x="{left + first:.1f}" y="{top + bar_height + 18:.1f}'
        '" font-size="11" fill="var(--muted)">'
        f'{t("os outros: {others_label}%", others_label=_escape(others_label))}</text>'
    )
    parts.append(
        f'<text x="{left:.1f}" y="{top + bar_height + 34:.1f}'
        f'" font-size="10" fill="var(--faint)">{t("participação no total de commits")}</text>'
    )
    parts.append("</svg>")
    return "".join(parts)


def _svg_backlog(backlog: Mapping[str, Any]) -> str:
    """The queue of pull requests against the rhythm of the merges.

    Two bars in the same unit. The one on the left is what waits for a
    review today; the one on the right is what the project closes in a
    month. The reader compares them.
    """
    open_count = backlog.get("open")
    per_month = backlog.get("per_month")
    if not open_count or not per_month:
        return ""
    width = 660.0
    height = 150.0
    top = 30.0
    bottom = 34.0
    plot = height - top - bottom
    baseline = top + plot
    highest = max(float(open_count), float(per_month)) or 1.0
    bars = [
        (
            t("abertos hoje"),
            float(open_count),
            str(backlog.get("open_label") or ""),
            "var(--warn)",
        ),
        (
            t("mesclados por mês"),
            float(per_month),
            str(backlog.get("per_month_label") or ""),
            "var(--accent)",
        ),
    ]
    gap = 90.0
    bar_width = (width - 2 * gap) / len(bars)

    parts = [
        f'<svg class="chart-svg" viewBox="0 0 {width:.0f} {height:.0f}'
        '" role="img" aria-label="'
        f'{t("Pull requests abertos hoje contra pull requests mesclados por mês")}">',
        f'<line x1="{gap / 2:.1f}" y1="{baseline:.1f}" x2="{width - gap / 2:.1f}" '
        f'y2="{baseline:.1f}" stroke="var(--line)" stroke-width="1" />',
    ]
    for index, (label, value, value_label, color) in enumerate(bars):
        bar_height = (value / highest) * (plot - 12)
        x = gap / 2 + index * (bar_width + gap)
        y = baseline - bar_height
        parts.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_width:.1f}" '
            f'height="{bar_height:.1f}" rx="6" fill="{color}">'
            f"<title>{_escape(label)}: {_escape(value_label)}</title></rect>"
        )
        parts.append(
            f'<text x="{x + bar_width / 2:.1f}" y="{max(y - 8, 12):.1f}" '
            f'font-size="13" fill="var(--ink)" text-anchor="middle">'
            f"{_escape(value_label)}</text>"
        )
        parts.append(
            f'<text x="{x + bar_width / 2:.1f}" y="{height - 12:.1f}" '
            f'font-size="10.5" fill="var(--faint)" text-anchor="middle">'
            f"{_escape(label)}</text>"
        )
    parts.append("</svg>")
    return "".join(parts)


def _community_list(files: Sequence[Mapping[str, Any]]) -> str:
    """The files the project keeps, as a checklist.

    This is the community profile of the GitHub: the README, the guide
    for those who want to contribute, the code of conduct, the licence,
    and the templates. A project that has them is a project that expects
    to receive people.
    """
    items = []
    for item in files:
        present = bool(item.get("present"))
        items.append(
            f'<li class="{"yes" if present else "no"}">'
            f'<span class="mark">{"✓" if present else "—"}</span>'
            f'<span class="what">{_escape(item.get("label"))}</span></li>'
        )
    return f'<ul class="checklist">{"".join(items)}</ul>'


def _svg_scorecard(checks: Sequence[Mapping[str, Any]]) -> str:
    """The checks of the OpenSSF Scorecard, as horizontal bars.

    Each check is a number from 0 to 10 that the OpenSSF gave. A check
    that could not run comes back as -1 and is drawn as a dash: it is
    the absence of an answer, not a zero.
    """
    if not checks:
        return ""
    row = 19.0
    width = 660.0
    top = 10.0
    bottom = 22.0
    height = top + len(checks) * row + bottom
    label_width = 150.0
    value_width = 34.0
    usable = width - label_width - value_width - 16

    parts = [
        f'<svg class="chart-svg" viewBox="0 0 {width:.0f} {height:.0f}'
        f'" role="img" aria-label="{t("Verificações do OpenSSF Scorecard")}">'
    ]
    for index, check in enumerate(checks):
        y = top + index * row
        name = str(check.get("name") or "")
        reason = str(check.get("reason") or "")
        score = check.get("score")
        try:
            value = int(score)
        except (TypeError, ValueError):
            value = -1
        if value < 0:
            parts.append(
                f'<text x="0" y="{y + 12:.1f}" font-size="10.5" fill="var(--faint)">'
                f"{_escape(name)}</text>"
            )
            parts.append(
                f'<text x="{label_width + usable + 16:.1f}" y="{y + 12:.1f}" '
                f'font-size="10.5" fill="var(--faint)">—</text>'
            )
            parts.append(
                '<title>'
                f'{t("{name}: o OpenSSF não conseguiu avaliar esta verificação", name=_escape(name))}'
                '</title>'
            )
            continue
        bar = max(2.0, (value / 10.0) * usable)
        color = (
            "var(--ok)" if value >= 7
            else "var(--warn)" if value >= 4
            else "var(--danger)"
        )
        parts.append(
            f'<text x="0" y="{y + 12:.1f}" font-size="10.5" fill="var(--muted)">'
            f"{_escape(name)}</text>"
        )
        parts.append(
            f'<rect x="{label_width:.1f}" y="{y + 3:.1f}" width="{usable:.1f}" '
            f'height="9" rx="2" fill="var(--line)" />'
        )
        parts.append(
            f'<rect x="{label_width:.1f}" y="{y + 3:.1f}" width="{bar:.1f}'
            f'" height="9" rx="2" fill="{color}"><title>'
            f'{t("{name}: {value} de 10 — {reason}", name=_escape(name), value=value, reason=_escape(reason))}'
            '</title></rect>'
        )
        parts.append(
            f'<text x="{label_width + usable + 10:.1f}" y="{y + 12:.1f}" '
            f'font-size="10.5" fill="var(--ink)">{value}</text>'
        )
    parts.append(
        f'<text x="0" y="{height - 6:.1f}" font-size="9.5" fill="var(--faint)">'
        f'{t("0 = a prática não existe · 10 = a prática existe e é verificada")}</text>'
    )
    parts.append("</svg>")
    return "".join(parts)


def _svg_stars(points: Sequence[Mapping[str, Any]]) -> str:
    """The accumulated star count, as a line.

    When the API of the star history was read, the points are the sum of
    the stars of each week since the beginning of the project. When it
    was not, the points are the ones the directory measured itself, one
    per collection.
    """
    if len(points) < 2:
        return ""
    width = 660.0
    height = 130.0
    top = 26.0
    bottom = 30.0
    plot = height - top - bottom
    values = [int(point.get("stars") or 0) for point in points]
    highest = max(values) or 1
    left = 24.0
    usable = width - 2 * left

    coordinates: list[tuple[float, float]] = []
    for index, value in enumerate(values):
        x = left + (index * usable / (len(values) - 1) if len(values) > 1 else usable / 2)
        # The axis starts at zero: a curve that starts at the lowest
        # point would turn a small growth into a steep line.
        y = top + plot - (value / highest) * (plot - 22)
        coordinates.append((x, y))

    parts = [
        f'<svg class="chart-svg" viewBox="0 0 {width:.0f} {height:.0f}'
        f'" role="img" aria-label="{t("Curva de estrelas do repositório")}">',
        f'<polyline fill="none" stroke="var(--accent)" stroke-width="2" '
        f'points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in coordinates)}" />',
    ]
    # A point per week is a lot of points: the circles and the numbers
    # only appear when the series is short enough to be read.
    dense = len(points) > 60
    for index, ((x, y), value) in enumerate(zip(coordinates, values)):
        label = str(points[index].get("label") or "")
        last = index == len(points) - 1
        if not dense or last:
            parts.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="var(--accent)"><title>'
                f'{t("{value} estrelas em {label}", value=_thousands(value), label=label)}'
                '</title></circle>'
            )
        if not dense or last:
            parts.append(
                f'<text x="{x:.1f}" y="{max(y - 9, 11):.1f}" font-size="9.5" '
                f'fill="var(--muted)" text-anchor="middle">{_thousands(value)}</text>'
            )
        if index in (0, len(points) - 1):
            parts.append(
                f'<text x="{x:.1f}" y="{height - 8}" font-size="9.5" '
                f'fill="var(--faint)" text-anchor="middle">{_escape(label)}</text>'
            )
    parts.append("</svg>")
    return "".join(parts)


def _svg_stars_weekly(weeks: Sequence[Mapping[str, Any]]) -> str:
    """The stars of each week, as bars.

    The curve says how many stars the project has; this says how fast
    they come — the difference between a project that grew and one that
    is still remembered.
    """
    if not weeks:
        return ""
    width = 660.0
    height = 130.0
    top = 22.0
    bottom = 26.0
    plot = height - top - bottom
    values = [int(week.get("stars") or 0) for week in weeks]
    highest = max(values) or 1
    left = 24.0
    usable = width - 2 * left
    slot = usable / len(weeks)
    bar = max(2.0, slot * 0.62)

    parts = [
        f'<svg class="chart-svg" viewBox="0 0 {width:.0f} {height:.0f}'
        f'" role="img" aria-label="{t("Estrelas por semana")}">'
    ]
    # The line of zero, so the bars have something to stand on.
    parts.append(
        f'<line x1="{left:.1f}" y1="{top + plot:.1f}" x2="{width - left:.1f}" '
        f'y2="{top + plot:.1f}" stroke="var(--line)" stroke-width="1" />'
    )
    for index, week in enumerate(weeks):
        value = int(week.get("stars") or 0)
        height_of_bar = (value / highest) * (plot - 16)
        x = left + index * slot + (slot - bar) / 2
        y = top + plot - height_of_bar
        label = str(week.get("label") or "")
        parts.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar:.1f}" height="'
            f'{max(height_of_bar, 1.0):.1f}" rx="1.5" fill="var(--accent)" opacity=".85"><title>'
            f'{t("{value} estrelas em {label}", value=_thousands(value), label=label)}'
            '</title></rect>'
        )
    # The biggest week, said out loud.
    if values:
        biggest = max(range(len(values)), key=lambda index: values[index])
        x = left + biggest * slot + slot / 2
        parts.append(
            f'<text x="{x:.1f}" y="{max(top + plot - (values[biggest] / highest) * (plot - 16) - 6, 11):.1f}" '
            f'font-size="9.5" fill="var(--muted)" text-anchor="middle">'
            f"{_thousands(values[biggest])}</text>"
        )
    for index in (0, len(weeks) - 1):
        label = str(weeks[index].get("label") or "")
        x = left + index * slot + slot / 2
        parts.append(
            f'<text x="{x:.1f}" y="{height - 6}" font-size="9.5" '
            f'fill="var(--faint)" text-anchor="middle">{_escape(label)}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def _chart_set(charts: Sequence[Mapping[str, Any]]) -> str:
    """The charts of the panel, with the switcher that chooses one.

    The reader asks a different question of each metric, so the page
    offers the choice instead of stacking six graphs and letting the
    reader guess which one matters. The switcher is a row of buttons
    with a small script; without JavaScript every chart stays on the
    page, stacked.
    """
    if not charts:
        return ""
    chips = []
    panels = []
    for index, chart in enumerate(charts):
        chart_id = str(chart.get("id") or f"c{index}")
        chips.append(
            f'<button type="button" class="chip" data-chart="{_escape(chart_id)}" '
            f'aria-pressed="{"true" if index == 0 else "false"}">'
            f'{_escape(chart.get("chip") or chart.get("title") or "")}</button>'
        )
        insight = str(chart.get("insight") or "")
        panels.append(
            f'<div class="chart" data-chart-panel="{_escape(chart_id)}">'
            f"<h4>{_escape(chart.get('title') or '')}</h4>"
            f'<p class="cap">{_escape(chart.get("caption") or "")}</p>'
            f"{chart.get('svg') or ''}"
            + (f'<p class="insight">{_escape(insight)}</p>' if insight else "")
            + "</div>"
        )
    chips.append(
        '<button type="button" class="chip" data-chart="todos" aria-pressed="false">'
        f'{t("Todos")}</button>'
    )
    return (
        '<div class="charts chartset" data-chartset>'
        f'<div class="chips">{"".join(chips)}</div>'
        f'{"".join(panels)}'
        "</div>"
    )


def render_maturity(panel: Mapping[str, Any]) -> str:
    """The maturity panel: the numbers that answer "is this project ready?".

    The panel receives plain data, already formatted. It computes
    nothing: the state, the comparisons and the periods are decided in
    `rb.maturity`, where the rules are written.
    """
    state = panel.get("state") or {}
    facts = panel.get("facts") or []
    signals = panel.get("signals") or []
    activity = panel.get("activity") or {}
    merged = panel.get("merged") or []
    curve = panel.get("stars_curve") or {}

    facts_html = "".join(
        '<div class="fact">'
        f'<span class="k">{_escape(fact.get("label"))}</span>'
        f'<span class="v">{_escape(fact.get("value"))}</span>'
        "</div>"
        for fact in facts
    )

    signals_html = ""
    for signal in signals:
        trend = signal.get("trend")
        trend_class = {1: "up", -1: "down", 0: "flat"}.get(trend, "")
        arrow = (
            f'<span class="trend {trend_class}">{_escape(signal.get("trend_text"))}</span>'
            if trend is not None
            else ""
        )
        signals_html += (
            f'<div class="signal"><span class="k">{_escape(signal.get("label"))}'
            f'</span><span class="v">{_escape(signal.get("value"))}{arrow}</span><span class="d">'
            f'{_escape(signal.get("detail"))}</span><span class="src">'
            f'{t("fonte: {source}", source=_escape(signal.get("source")))}</span></div>'
        )

    charts: list[dict[str, Any]] = []
    insights = panel.get("insights") or {}

    activity_svg = _svg_activity(list(activity.get("weeks") or []))
    if activity_svg:
        weeks = len(activity.get("weeks") or [])
        charts.append(
            {
                "id": "ritmo",
                "chip": t("Ritmo do código"),
                "title": t("Commits por semana"),
                "caption": (
                    t("As {weeks} últimas semanas, em commits por semana. As quatro últimas estão destacadas: são o período comparado com as quatro anteriores.", weeks=weeks)
                ),
                "svg": activity_svg,
                "insight": insights.get("activity", ""),
            }
        )

    merged_svg = _svg_merged(merged)
    if merged_svg:
        charts.append(
            {
                "id": "prs",
                "chip": t("PRs mesclados"),
                "title": t("Pull requests mesclados por mês"),
                "caption": (
                    t("O que a API de busca do GitHub conta como mesclado, mês a mês. O mês em andamento aparece em amarelo: ele ainda não acabou.")
                ),
                "svg": merged_svg,
                "insight": insights.get("merged", ""),
            }
        )

    merge_time_svg = _svg_merge_time(merged)
    if merge_time_svg:
        # A month with more merged pull requests than one search answer
        # holds is measured on a sample. The chart says which months, so
        # the line is not read as more precise than it is.
        sampled = [
            item
            for item in merged
            if item.get("sampled") and not item.get("partial")
        ]
        sample_note = ""
        if sampled:
            months = len(sampled)
            page_size = panel.get("search_page") or 100
            sample_note = (
                '<p class="sample-note">'
                f'{t("Nos meses fechados com mais de {page_size} PRs mesclados ({months} {deles}), a mediana foi medida numa amostra: a API de busca devolve no máximo {page_size2} pull requests por consulta, e o diretório mede os {page_size3} criados mais recentemente dentro do mês. São os pontos vazados do gráfico.", page_size=_thousands(page_size), months=_thousands(months), deles='dele' if months == 1 else 'deles', page_size2=_thousands(page_size), page_size3=_thousands(page_size))}'
                '</p>'
            )
        charts.append(
            {
                "id": "merge",
                "chip": t("Tempo até o merge"),
                "title": t("Tempo até o merge"),
                "caption": (
                    t("A mediana das horas entre abrir e mesclar um pull request, mês a mês. O volume diz quanto código andou; isto diz quanto o projeto responde a quem contribui. O mês em andamento fica de fora: só tem os PRs já mesclados, que são os rápidos.")
                ),
                "svg": merge_time_svg + sample_note,
                "insight": insights.get("merge_time", ""),
            }
        )

    concentration = panel.get("concentration") or {}
    concentration_svg = _svg_concentration(concentration)
    if concentration_svg:
        charts.append(
            {
                "id": "concentracao",
                "chip": t("Concentração"),
                "title": t("Concentração do trabalho"),
                "caption": (
                    t("A fatia do maior contribuidor no total de commits. É a pergunta de quem vai adotar a ferramenta: se essa pessoa sair, o projeto para?")
                ),
                "svg": concentration_svg,
                "insight": insights.get("concentration", ""),
            }
        )

    backlog = panel.get("backlog") or {}
    backlog_svg = _svg_backlog(backlog)
    if backlog_svg:
        charts.append(
            {
                "id": "fila",
                "chip": t("Fila de pull requests"),
                "title": t("A fila e o ritmo"),
                "caption": (
                    t("Quantos pull requests esperam revisão hoje e quantos o projeto mescla em um mês. As duas barras são a mesma coisa em unidades diferentes: o tempo.")
                ),
                "svg": backlog_svg,
                "insight": insights.get("backlog", ""),
            }
        )

    governance = panel.get("governance") or {}
    checks = governance.get("checks") or []
    scorecard_svg = _svg_scorecard(checks)
    missing = str(governance.get("missing") or "")
    if scorecard_svg:
        caption = (
            t("As verificações do OpenSSF Scorecard, a varredura semanal que mede a higiene do repositório: proteção do branch, revisão de código, releases assinadas, dependências fixadas.")
        )
        if governance.get("date_label"):
            caption += f' {t("Resultado de {date_label}.", date_label=governance['date_label'])}'
        charts.append(
            {
                "id": "governanca",
                "chip": t("Governança"),
                "title": t("Governança e segurança"),
                "caption": caption,
                "svg": scorecard_svg,
                "insight": str(governance.get("insight") or ""),
            }
        )

    elif missing:
        # A varredura não alcançou este repositório: a página diz isso, em
        # vez de esconder o gráfico. Sem número, sem zero — a ausência da
        # resposta, declarada.
        charts.append(
            {
                "id": "governanca",
                "chip": t("Governança"),
                "title": t("Governança e segurança"),
                "caption": (
                    t("A varredura semanal do OpenSSF Scorecard mede a higiene do repositório: proteção do branch, revisão de código, releases assinadas, dependências fixadas.")
                ),
                "svg": (
                    '<p class="muted small">'
                    f"{_escape(missing)}.</p>"
                ),
                "insight": "",
            }
        )

    files = governance.get("files") or []
    if files:
        detail = []
        if governance.get("health") is not None:
            detail.append(
                t("O GitHub dá {health}% de saúde a este projeto.", health=governance['health'])
            )
        if governance.get("license"):
            detail.append(t("Licença: {license}.", license=governance['license']))
        if governance.get("rulesets"):
            detail.append(
                t("{rulesets_active} de {rulesets} regras de proteção ativas.", rulesets_active=governance['rulesets_active'], rulesets=governance['rulesets'])
            )
        charts.append(
            {
                "id": "comunidade",
                "chip": t("Saúde do projeto"),
                "title": t("A saúde do projeto"),
                "caption": (
                    t("Os arquivos que o projeto mantém e as regras que ele mesmo criou para proteger o branch principal. É a pergunta de quem quer contribuir: aqui se acha como entrar?")
                ),
                "svg": _community_list(files),
                "insight": " ".join(detail),
            }
        )

    points = curve.get("points") or []
    weekly = panel.get("stars_weekly") or {}
    weeks = weekly.get("weeks") or []
    weekly_svg = _svg_stars_weekly(weeks)
    if weekly_svg:
        charts.append(
            {
                "id": "estrelas-semana",
                "chip": t("Estrelas por semana"),
                "title": t("Estrelas por semana"),
                "caption": str(weekly.get("note") or ""),
                "svg": weekly_svg,
                "insight": str(weekly.get("insight") or ""),
            }
        )

    stars_svg = _svg_stars(points)
    curve_insight = (
        str(weekly.get("curve_insight") or "") or insights.get("stars", "")
    )
    if stars_svg:
        charts.append(
            {
                "id": "estrelas",
                "chip": t("Curva de estrelas"),
                "title": t("Curva de estrelas"),
                "caption": str(curve.get("note") or ""),
                "svg": stars_svg,
                "insight": curve_insight,
            }
        )
    elif points:
        charts.append(
            {
                "id": "estrelas",
                "chip": t("Curva de estrelas"),
                "title": t("Curva de estrelas"),
                "caption": str(curve.get("note") or ""),
                "svg": (
                    '<p class="muted small">'
                    f'{t("Estrelas agora: {stars}.", stars=_escape(points[-1].get("stars")))}</p>'
                ),
                "insight": curve_insight,
            }
        )

    charts_html = _chart_set(charts)

    return f"""
<section>
<div class="panel">
<div class="panel-head">
<h2>{t("Maturidade do projeto")}</h2>
<span class="state-pill" data-state="{_escape(state.get("label"))}">{_escape(t(str(state.get("label") or "")))}</span>
</div>
<p class="muted small" style="margin:.1rem 0 0">{_escape(state.get("detail"))}</p>
<div class="facts">{facts_html}</div>
<h3>{t("Pulso")}</h3>
<p class="muted small" style="margin:.1rem 0 0">
{t("Cada indicador traz o período que ele compara. Nenhum deles é uma nota composta: o número e a comparação são a informação.")}
</p>
<div class="signals">{signals_html}</div>
<div class="charts">{charts_html}</div>
<p class="panel-note">
{t("Fonte: API do GitHub, coletada em {collected_label}. Todo número acima é o que a API respondeu; o que ela não respondeu não aparece.", collected_label=_escape(panel.get("collected_label")))}
</p>
</div>
</section>
"""


def _perf_label(metric: str) -> str:
    """The metric of the source, said the way a person says it."""
    friendly = {
        "decode_tok_s": t("tok/s de decodificação"),
        "prefill_tok_s": t("tok/s de prefill"),
        "tok_s": "tok/s",
    }
    return friendly.get(metric, metric.replace("_", " "))


def _plural(number: int, singular: str, plural: str) -> str:
    """A count with the word that fits it: 1 avaliação, 3 avaliações."""
    word = singular if number == 1 else plural
    return f"{_thousands(number)} {word}"


def _source_link(source: object) -> str:
    """The place the measurement came from, as a link the reader can open.

    The source declares where each number came from as a path on its own
    site. That path becomes a link. When the source declared no place, the
    page says so, and when it declared something this module cannot turn
    into an address, the text is shown as it came — the widget does not
    invent a destination.
    """
    text = str(source or "").strip()
    if not text:
        return t("sem dado")
    url = bestmodel.source_url(text)
    if url is None:
        return _escape(text)
    return (
        f'<a href="{_escape(url)}" target="_blank" rel="noopener">'
        f"{_escape(text)}</a>"
    )


def _measure_cta(widget: Mapping[str, Any]) -> str:
    """The way out of a pool that has no measurement for this machine.

    A pool with no number is not the end of the answer: it is the place
    where the answer can be produced. The reader measures the machine and
    the number joins the pool, and from then on the page answers for
    everybody.

    Two doors, and the difference matters. The probe measures the machine
    and signs what it measured, so the number it publishes is the number
    it read. The capture page is for a number that came from somewhere
    else, which the community then weighs.

    The rig of the reader goes with the CTA, in the form the source's own
    quickstart uses: `benchmark-probe plan --gpu <rig>`. The rig key is
    the one the reader chose on the form, so the command that comes out
    of the page is the command for their machine and not for another one.
    """
    rig = str(widget.get("rig") or "")
    command = (
        f'<code class="measure-cta-cmd">benchmark-probe plan --gpu {_escape(rig)}</code>'
        if rig
        else ""
    )
    return (
        '<div class="measure-cta"><p class="measure-cta-title">'
        f'{t("O pool ainda não mediu esta máquina.")}</p><p class="measure-cta-body">'
        f'{t("A ausência de número aqui não é um veredito: é uma lacuna. A resposta existe, e a forma de ela aparecer é medindo.")}'
        f'</p><ul class="measure-cta-doors"><li><strong>{t("Meça e publique.")}</strong> '
        f'{t("O probe do bestmodel detecta a máquina, roda o modelo e assina o que mediu — o número que entra no pool é o número que ele leu.")}'
        ' '
        + command
        + f' <a href="{_escape(bestmodel.CLI_URL)}'
          '" target="_blank" rel="noopener">bestmodel.run/cli</a>.</li><li><strong>'
          f'{t("Ou publique um número que você viu.")}</strong> '
          f'{t("A página de captura guarda a origem, e a comunidade pesa o que foi declarado.")}'
          f' <a href="{_escape(bestmodel.CAPTURE_URL)}'
          '" target="_blank" rel="noopener">bestmodel.run/submit</a>.</li></ul><p class="measure-cta-note">'
          f'{t("A lista completa das máquinas que o pool mediu está em")} <a href="'
          f'{_escape(bestmodel.HARDWARE_URL)}'
          '" target="_blank" rel="noopener">bestmodel.run/hardware</a>.</p></div>'
    )


def _pick_card(pick: Any) -> str:
    """One model of the widget, as a card.

    The bits and the quality come from the source as well: without the
    bits, two cards of the same model look like a repetition.
    """
    vram = getattr(pick, "vram_peak_gib", None)
    vram_text = f"{_decimal(vram, 2)} GiB" if vram is not None else t("sem dado")
    metric = getattr(pick, "perf_metric", None)
    value = getattr(pick, "perf_value", None)
    if metric is None or value is None:
        perf_text = t("sem dado")
        perf_title = ""
    else:
        perf_text = f"{_decimal(value, 1)} {_perf_label(str(metric))}"
        perf_title = str(metric)
    n_runs = getattr(pick, "n_runs", None)
    runs_text = _plural(int(n_runs), t("execução"), t("execuções")) if n_runs else t("sem dado")
    source = getattr(pick, "source", None)
    confidence = getattr(pick, "confidence", "") or t("sem dado")

    bits = getattr(pick, "bits", None)
    quant = getattr(pick, "quant", None)
    detail = []
    if bits is not None:
        detail.append(f"{bits} bit" if bits == 1 else f"{bits} bits")
    if quant:
        detail.append(str(quant))
    detail_text = " · ".join(detail)

    quality = getattr(pick, "quality_eval_score", None)
    n_evals = getattr(pick, "quality_n_evals", None)
    quality_text = t("sem dado")
    if quality is not None:
        quality_text = _decimal(quality, 3)
        if n_evals is not None:
            quality_text += f' ({_plural(int(n_evals), t("avaliação"), t("avaliações"))})'

    def row(label: str, content: str, title: str = "") -> str:
        title_attr = f' title="{_escape(title)}"' if title else ""
        return (
            "<div>"
            f"<dt>{_escape(label)}</dt>"
            f"<dd{title_attr}>{content}</dd>"
            "</div>"
        )

    return (
        '<div class="pick">'
        '<div class="pick-head">'
        f"<strong>{_escape(getattr(pick, 'model_id', ''))}</strong>"
        f'<span class="badge">{_escape(confidence)}</span>'
        "</div>"
        f'<p class="pick-sub">{_escape(detail_text)}</p>'
        f'<p class="pick-sub">{_escape(getattr(pick, "hf_repo", ""))}</p>'
        '<dl class="pick-numbers">'
        + row("Runtime", _escape(getattr(pick, "runtime", "")))
        + row(t("VRAM pico"), _escape(vram_text))
        + row(t("Desempenho"), _escape(perf_text), perf_title)
        + row(t("Qualidade"), _escape(quality_text))
        + row(t("Evidência"), _escape(runs_text))
        + f'</dl><p class="pick-source">{t("fonte: {source}", source=_source_link(source))}'
          '</p></div>'
    )


def _rig_form(widget: Mapping[str, Any]) -> str:
    """The form that says which machine the reader has.

    The widget only answers when the machine is named: the question
    "does this project run on my hardware" needs the hardware. The form
    is a GET, so the answer is a link the reader can share and the page
    works without JavaScript.
    """
    rig = str(widget.get("rig") or "")
    vram = widget.get("vram")
    intent = str(widget.get("intent") or "")
    path = str(widget.get("path") or "")

    options = [f'<option value="">{t("escolha a máquina")}</option>']
    for key, label, memory in model_widget.RIGS:
        selected = " selected" if key == rig else ""
        options.append(
            f'<option value="{_escape(key)}" data-vram="{memory:g}"{selected}>'
            f"{_escape(label)} ({memory:g} GiB)</option>"
        )
    vram_value = f"{float(vram):g}" if vram else ""

    return (
        '<form class="rig-form" method="get" action="' + _escape(path) + f'"><p class="rig-q">{t("Qual é a sua máquina?")}'
                                                                         f'</p><div class="rig-fields"><label for="rig">{t("Máquina")}'
                                                                         f'</label><select id="rig" name="gpu" data-rig-select>{"".join(options)}'
                                                                         f'</select><label for="vram">{t("Memória da GPU (GiB)")}'
                                                                         '</label><input id="vram" name="vram" type="number" step="0.5" min="1" max="256" value="'
                                                                         f'{_escape(vram_value)}" placeholder="24"><input type="hidden" name="intent" value="'
                                                                         f'{_escape(intent)}"><button class="btn" type="submit">{t("Ver o que roda aqui")}'
                                                                         '</button></div><p class="small muted" style="margin:.6rem 0 0">'
                                                                         f'{t("A lista completa das máquinas que o pool mediu está em")}'
                                                                         ' <a href="https://www.bestmodel.run/hardware?as=agent" rel="noopener">bestmodel.run/hardware</a>.</p></form>'
    )


LOCAL_AI_INTRO = (
    "Este repositório é a sua liberdade na camada da aplicação: o código é "
    "livre, você lê o que roda no seu servidor, ninguém pode te cobrar por "
    "ele. Mas a inferência ainda vem emprestada. Enquanto o modelo é "
    "servido na nuvem de outra pessoa, cada token que a sua pergunta gasta "
    "é um token de outra pessoa, e a sua conta depende de uma decisão que "
    "não é sua. A camada de tokens é a última dependência do caminho."
)

LOCAL_AI_QUESTION = (
    "Para ser independente dela, a pergunta é uma só: você consegue rodar "
    "este projeto localmente?"
)


def _local_ai_section(widget: Mapping[str, Any]) -> str:
    """The section of the local model, with the question and the answer.

    The section answers the question of the token independence: the
    repository is free at the application layer, and the reader finds out
    here whether the model inside it runs on their own machine. The
    answer is the one the bestmodel API measured, for the machine the
    reader names.
    """
    entry = widget.get("entry") or {}
    picks = widget.get("picks")
    has_hardware = bool(widget.get("rig"))
    card = f'<div class="card">{_widget_card(widget)}</div>' if has_hardware else ""
    return (
        '<section class="widget-section token-layer"><h2 class="widget-title">'
        f'{t("Independência de tokens")}</h2><p class="lead">{_escape(t(LOCAL_AI_INTRO))}'
        f'</p><p class="local-q">{_escape(t(LOCAL_AI_QUESTION))}</p><div class="card">'
        f'{_rig_form(widget)}</div>{card}<p class="panel-note">'
        f'{t("A resposta vem da API pública do bestmodel (contrato")}'
        ' <code>model-pick-v1</code>'
        f'{t("): modelo, memória de pico, velocidade e nível de confiança, como a fonte os mediu para a máquina que você escolheu.")}'
        '</p></section>'
    )


def _widget_card(widget: Mapping[str, Any]) -> str:
    """The bestmodel widget, for the repositories where it makes sense.

    The widget answers "which model runs on my machine". That question
    only has a meaning for a repository that runs a model, so the card
    is rendered only for the ones on the curated list, and it says why
    it is there.
    """
    entry = widget.get("entry") or {}
    picks = widget.get("picks")
    intent = str(widget.get("intent") or "")
    path = str(widget.get("path") or "")

    gpu = getattr(picks, "gpu", "") or ""
    vram_gib = getattr(picks, "vram_gib", None)
    snapshot_at = getattr(picks, "snapshot_at", None)
    floor = getattr(picks, "confidence_floor", None)
    model_picks = getattr(picks, "picks", ()) or ()

    if model_picks:
        cards = "".join(_pick_card(pick) for pick in model_picks)
        widget_table = f'<div class="picks">{cards}</div>'
    else:
        # A pool with no measurement is a gap, not a verdict. The page
        # says so, and it says how the gap is closed: the reader measures
        # the machine, and the number joins the pool.
        widget_table = (
            '<p class="no-data">'
            f'{t("A API do bestmodel não tem medição para esta máquina: sem dado, e nenhum número é inventado aqui.")}'
            '</p>'
            + _measure_cta(widget)
        )

    switch = ""
    intents = list(entry.get("intents") or [])
    if len(intents) > 1 and path:
        # The links keep the machine of the reader: the answer of
        # another intent is for the same hardware.
        rig = str(widget.get("rig") or "")
        vram = widget.get("vram")
        query = f"intent={{option}}&gpu={quote(rig, safe='')}"
        if vram:
            query += f"&vram={float(vram):g}"
        links = []
        for option in intents:
            current = option == intent
            links.append(
                f'<a href="{_escape(path)}?{_escape(query.format(option=option))}"'
                f' aria-current="{"true" if current else "false"}">'
                f"{_escape(widget.get('labels', {}).get(option, option))}</a>"
            )
        switch = f'<div class="intent-switch">{"".join(links)}</div>'

    floor_html = (
        '<p class="small muted" style="margin-top:.75rem">'
        f'{t("Nível de confiança declarado do conjunto:")} <code>{_escape(floor)}</code>.</p>'
        if floor
        else ""
    )
    snapshot_html = (
        f'<p class="small muted" style="margin-top:.35rem">{t("Instantâneo da fonte:")}'
        f' <span title="{_escape(snapshot_at)}">{_escape(_date(snapshot_at))}</span>.</p>'
        if snapshot_at
        else ""
    )

    return (
        f'<div><h3>{_escape(entry.get('title') or t("Modelo local"))}'
        f'</h3><div class="widget-why"><p>{_escape(entry.get("reason") or "")}</p></div>'
        f'{switch}<p class="small muted" style="margin:.35rem 0 .5rem">'
        f'{t("Intenção: {intent} · Máquina: {dado} · VRAM: {dado2} GiB", intent=_escape(widget.get('labels', {}).get(intent, intent)), dado=_escape(model_widget.rig_label(gpu) if gpu else t("sem dado")), dado2=_decimal(vram_gib, 1) if vram_gib is not None else t("sem dado"))}'
        '</p><p class="small muted" style="margin:0 0 .85rem">'
        f'{t("Fonte: API pública do bestmodel, contrato")} <code>model-pick-v1</code>'
        f'{t(". Todo número abaixo vem da resposta da fonte, com o nível de confiança que ela declarou.")}'
        f'</p>{widget_table}{floor_html}{snapshot_html}</div>'
    )


def render_repo(
    repo: Mapping[str, Any],
    panel: Mapping[str, Any] | None = None,
    widget: Mapping[str, Any] | None = None,
    base_url: str = "",
) -> str:
    """The repository page: the ficha, the widget where it makes sense, and
    the maturity panel.

    The widget is not on every page. It answers "which model runs on my
    machine", and that question only means something for a repository
    that runs a model. On the others, the page is about the maturity of
    the project.
    """
    full_name = str(repo.get("full_name") or "")
    topics = repo.get("topics") or ()
    topics_text = ", ".join(str(topic) for topic in topics)
    license_spdx = repo.get("license_spdx")
    license_text = license_spdx if license_spdx else t("sem licença declarada")
    html_url = repo.get("html_url") or ""
    source_link = (
        f'<a href="{_escape(html_url)}">{_escape(html_url)}</a>' if html_url else t("sem dado")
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
    pushed_text = _date(pushed_raw)
    if panel:
        # The panel carries the collection of today; the catalog carries
        # the one of the seed. The freshest number wins, and it is the
        # one the page shows.
        if panel.get("stars") is not None:
            stars_text = _thousands(panel.get("stars"))
        if panel.get("pushed_at"):
            pushed_raw = str(panel.get("pushed_at"))
            pushed_text = str(panel.get("pushed_label") or _date(pushed_raw))

    extra_rows = []
    if _field(repo, "origem") == "bookmark-x":
        extra_rows.append(
            f"<dt>{_escape(t('Origem'))}</dt><dd>{_escape(t('Bookmark X'))}</dd>"
        )
    status = _field(repo, "status_ativo")
    if status in _STATUS:
        extra_rows.append(
            f"<dt>{_escape(t('Status'))}</dt><dd>{_escape(t(status))}</dd>"
        )
    catalogued = _field(repo, "data_catalogacao")
    if catalogued:
        extra_rows.append(
            f"<dt>{_escape(t('Catalogação'))}</dt>"
            f"<dd>{_escape(_date(catalogued))}</dd>"
        )
    summary = _field(repo, "descricao_curta")
    if summary and not is_english():
        # The short description is written in Portuguese. The English page
        # already shows the description the project wrote itself.
        extra_rows.append(
            f"<dt>{_escape(t('Resumo'))}</dt><dd>{_escape(summary)}</dd>"
        )
    post_url = _field(repo, "post_url")
    if post_url:
        extra_rows.append(
            f"<dt>{_escape(t('Post no X'))}</dt>"
            f'<dd><a href="{_escape(post_url)}">{_escape(t("Post no X"))}</a></dd>'
        )
    ficha = (
        f'<div class="card"><h3>{t("Ficha do repositório")}</h3><dl class="meta"><dt>'
        f'{t("Categoria")}</dt><dd>{_escape(category_label(str(repo.get('category') or '')))}'
        f'</dd><dt>{t("Substitui")}</dt><dd>{_escape(repo.get('saas_replaced') or '')}'
        f'</dd><dt>{t("Estrelas")}</dt><dd>{_escape(stars_text)}</dd><dt>{t("Licença")}'
        f'</dt><dd>{_escape(license_text)}</dd><dt>{t("Último push")}</dt><dd><span title="'
        f'{_escape(pushed_raw)}">{_escape(pushed_text)}</span></dd><dt>{t("Tópicos")}</dt><dd>'
        f'{_escape(topics_text) if topics_text else t("sem dado")}</dd><dt>{t("Código")}'
        f'</dt><dd>{source_link}</dd>{''.join(extra_rows)}</dl></div>'
    )

    top = f"<section>{ficha}</section>"

    panel_html = render_maturity(panel) if panel else ""

    # The section of the local model goes last. The page is about the
    # maturity of the project; the question of the token independence
    # comes after, with the answer for the machine of the reader.
    widget_html = _local_ai_section(widget) if widget else ""

    body = f"""
<section style="margin-bottom:1.5rem">
{title_html}
<p class="lead">{_escape(repo.get("description") or "")}</p>
<div class="meta" style="display:flex;gap:.4rem;flex-wrap:wrap;margin-top:.75rem">
{_category_badge(str(repo.get("category") or ""))}
{_catalog_badges(repo)}
<span class="badge">{t("substitui {saas_replaced}", saas_replaced=_escape(repo.get("saas_replaced") or ""))}</span>
<span class="badge">{t("{stars_text} estrelas", stars_text=_escape(stars_text))}</span>
<span class="badge">{_escape(license_text)}</span>
</div>
</section>

{top}

{panel_html}

<section>
<div class="note">
{_share_links(share_url, t("{full_name} no repository.best — a alternativa open source que responde a esta busca.", full_name=full_name)) if share_url else ""}
<p style="margin:.85rem 0 0" class="small">
<a href="/compare?a={_escape(quote(full_name, safe=""))}">{t("Comparar este repositório com outro")}</a>
</p>
</div>
</section>

{widget_html}
"""
    return _layout(
        f"{full_name} - repository.best",
        body,
        description=str(repo.get("description") or ""),
        og_url=share_url,
        og_image=og_image_url(base_url),
    )


def _compare_picker(name_a: str, name_b: str = "", catalog: Sequence[str] = ()) -> str:
    """The form that chooses the second repository of a comparison."""
    options = []
    for full_name in catalog:
        if full_name == name_a:
            continue
        selected = " selected" if full_name == name_b else ""
        options.append(
            f'<option value="{_escape(full_name)}"{selected}>'
            f"{_escape(full_name)}</option>"
        )
    return (
        '<form class="compare-picker" action="/compare" method="get"><input type="hidden" name="a" value="'
        f'{_escape(name_a)}"><label for="compare-b">{t("Comparar com")}'
        '</label><select id="compare-b" name="b"><option value="">'
        f'{t("escolha um repositório…")}</option>{"".join(options)}'
        f'</select><button class="btn" type="submit">{t("Comparar")}</button></form>'
    )


def render_compare_start(
    name_a: str = "",
    name_b: str = "",
    catalog: Sequence[str] = (),
    base_url: str = "",
) -> str:
    """The page that asks which two repositories to compare.

    It is also what the address /compare shows: a comparison without two
    repositories is a question, not an error.
    """
    options = []
    for full_name in catalog:
        options.append(f'<option value="{_escape(full_name)}">{_escape(full_name)}</option>')
    options_html = "".join(options)
    body = f"""
<section>
<h1>{t("Comparar dois repositórios")}</h1>
<p class="lead">
{t("Escolha dois repositórios do catálogo. A comparação põe lado a lado os mesmos números do painel de maturidade — e as curvas, na mesma escala.")}
</p>
<form class="card compare-form" action="/compare" method="get">
<label for="compare-a">{t("Primeiro repositório")}</label>
<select id="compare-a" name="a">
<option value="">{t("escolha…")}</option>
{options_html}
</select>
<label for="compare-b">{t("Segundo repositório")}</label>
<select id="compare-b" name="b">
<option value="">{t("escolha…")}</option>
{options_html}
</select>
<button class="btn" type="submit">{t("Comparar")}</button>
</form>
</section>
"""
    return _layout(
        t("Comparar dois repositórios - repository.best"),
        body,
        description=(
            t("Comparação de maturidade entre dois repositórios open source: números de desenvolvimento e curvas lado a lado.")
        ),
        og_image=og_image_url(base_url),
    )


def render_compare(
    repo_a: Mapping[str, Any],
    repo_b: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
    panel_a: Mapping[str, Any],
    panel_b: Mapping[str, Any],
    base_url: str = "",
    catalog: Sequence[str] = (),
) -> str:
    """Two repositories side by side: the numbers and the curves.

    The candidate list says which repository answers the search. This
    page answers the question that comes after it: of these two, which
    is the safer bet.
    """
    name_a = str(repo_a.get("full_name") or "")
    name_b = str(repo_b.get("full_name") or "")

    def head_card(repo: Mapping[str, Any], panel: Mapping[str, Any]) -> str:
        state = panel.get("state") or {}
        full_name = str(repo.get("full_name") or "")
        return (
            f'<div class="card compare-card"><h3><a href="{_escape(_repo_path(full_name))}">'
            f'{_escape(full_name)}</a></h3><p class="small muted">'
            f'{_escape(repo.get("description") or "")}'
            '</p><div class="meta" style="display:flex;gap:.35rem;flex-wrap:wrap;margin-top:.6rem">'
            f'{_category_badge(str(repo.get("category") or ""), only_labeled=True)}'
            f'{_catalog_badges(repo)}<span class="badge">'
            f'{t("{stars} estrelas", stars=_thousands(panel.get("stars") or 0))}'
            f'</span><span class="state-pill" data-state="{_escape(state.get("label"))}">'
            f'{_escape(t(str(state.get("label") or "")))}</span></div></div>'
        )

    table_rows = []
    for row in rows:
        leader = str(row.get("leader") or "")
        cell_a = f'<td class="{"lead" if leader == "a" else ""}">'
        cell_b = f'<td class="{"lead" if leader == "b" else ""}">'
        table_rows.append(
            "<tr>"
            f'<th scope="row">{_escape(row.get("label"))}</th>'
            f"{cell_a}{_escape(row.get('a'))}</td>"
            f"{cell_b}{_escape(row.get('b'))}</td>"
            f'<td class="ratio">{_escape(row.get("ratio"))}</td>'
            "</tr>"
        )

    charts: list[dict[str, Any]] = []

    def series_of(values: Sequence[Any], labels: Sequence[str], color: str, label: str):
        return {
            "label": label,
            "color": color,
            "values": [None if v is None else float(v) for v in values],
            "labels": list(labels),
        }

    weeks_a = list((panel_a.get("activity") or {}).get("weeks") or [])
    weeks_b = list((panel_b.get("activity") or {}).get("weeks") or [])
    if weeks_a and weeks_b:
        count = min(len(weeks_a), len(weeks_b))
        charts.append(
            {
                "id": "commits",
                "chip": t("Commits por semana"),
                "title": t("Commits por semana"),
                "caption": (
                    t("As 52 últimas semanas de cada projeto, na mesma escala. A linha de cima é o primeiro repositório; a de baixo, o segundo.")
                ),
                "svg": _svg_compare(
                    [
                        series_of(
                            weeks_a[-count:],
                            [""] * count,
                            "var(--accent)",
                            name_a,
                        ),
                        series_of(
                            weeks_b[-count:],
                            [""] * count,
                            "var(--series-2)",
                            name_b,
                        ),
                    ]
                ),
                "insight": "",
            }
        )

    def merged_series(panel: Mapping[str, Any]):
        items = [
            item
            for item in (panel.get("merged") or [])
            if not item.get("partial")
        ]
        return (
            [float(item.get("count") or 0) for item in items],
            [str(item.get("label") or "") for item in items],
        )

    counts_a, labels_a = merged_series(panel_a)
    counts_b, labels_b = merged_series(panel_b)
    if counts_a and counts_b:
        size = min(len(counts_a), len(counts_b))
        charts.append(
            {
                "id": "prs",
                "chip": t("PRs mesclados"),
                "title": t("Pull requests mesclados por mês"),
                "caption": (
                    t("Quantos pull requests entraram em cada mês, nos dois projetos, na mesma escala.")
                ),
                "svg": _svg_compare(
                    [
                        series_of(
                            counts_a[-size:],
                            labels_a[-size:],
                            "var(--accent)",
                            name_a,
                        ),
                        series_of(
                            counts_b[-size:],
                            labels_b[-size:],
                            "var(--series-2)",
                            name_b,
                        ),
                    ]
                ),
                "insight": "",
            }
        )

    def merge_time_series(panel: Mapping[str, Any]):
        items = [
            item
            for item in (panel.get("merged") or [])
            if not item.get("partial") and item.get("median") is not None
        ]
        return (
            [float(item.get("median")) for item in items],
            [str(item.get("label") or "") for item in items],
        )

    times_a, time_labels_a = merge_time_series(panel_a)
    times_b, time_labels_b = merge_time_series(panel_b)
    if times_a and times_b:
        size = min(len(times_a), len(times_b))
        charts.append(
            {
                "id": "merge",
                "chip": t("Tempo até o merge"),
                "title": t("Tempo mediano até o merge"),
                "caption": (
                    t("As horas entre abrir e mesclar um pull request, mês a mês, nos dois projetos. A linha mais baixa é a que responde mais rápido a quem contribui.")
                ),
                "svg": _svg_compare(
                    [
                        series_of(
                            times_a[-size:],
                            time_labels_a[-size:],
                            "var(--accent)",
                            name_a,
                        ),
                        series_of(
                            times_b[-size:],
                            time_labels_b[-size:],
                            "var(--series-2)",
                            name_b,
                        ),
                    ]
                ),
                "insight": "",
            }
        )

    def weekly_stars(panel: Mapping[str, Any]):
        weeks = (panel.get("stars_weekly") or {}).get("weeks") or []
        return {str(item.get("week") or ""): int(item.get("stars") or 0) for item in weeks}

    def week_label(week: str) -> str:
        return _date(week)

    weeks_a = weekly_stars(panel_a)
    weeks_b = weekly_stars(panel_b)
    if weeks_a and weeks_b:
        # The two series are put on the same weeks: the axis is the
        # calendar, not the position in the list.
        dates = sorted(set(weeks_a) | set(weeks_b))[-52:]
        charts.append(
            {
                "id": "estrelas",
                "chip": t("Estrelas por semana"),
                "title": t("Estrelas por semana"),
                "caption": (
                    t("As estrelas de cada semana nos dois projetos, na mesma escala. A fonte é a API de histórico de estrelas do GitHub, a mesma que o star-history.com lê.")
                ),
                "svg": _svg_compare(
                    [
                        series_of(
                            [float(weeks_a.get(date, 0)) for date in dates],
                            [week_label(date) for date in dates],
                            "var(--accent)",
                            name_a,
                        ),
                        series_of(
                            [float(weeks_b.get(date, 0)) for date in dates],
                            [week_label(date) for date in dates],
                            "var(--series-2)",
                            name_b,
                        ),
                    ]
                ),
                "insight": "",
            }
        )

    swap = (
        '<a class="btn btn--ghost" href="'
        f'{_escape("/compare?a=" + quote(name_b, safe="") + "&b=" + quote(name_a, safe=""))}">'
        f'{t("Trocar de lugar")}</a>'
    )
    picker = _compare_picker(name_a, name_b, catalog)
    body = f"""
<section>
<h1>{t("Comparar dois repositórios")}</h1>
<p class="lead">
{t("Os mesmos números dos painéis, lado a lado. A coluna em destaque é a que lidera cada linha — e, nas linhas de tempo, a que é melhor: uma fila curta e um merge rápido valem mais do que um número grande.")}
</p>
<div class="compare-head">
{head_card(repo_a, panel_a)}
{head_card(repo_b, panel_b)}
</div>
<div class="compare-actions">{swap}</div>
{picker}
</section>

<section>
<div class="card">
<h2>{t("Número a número")}</h2>
<div class="table-wrap">
<table class="compare-table">
<thead><tr>
<th scope="col">{t("Métrica")}</th>
<th scope="col">{_escape(name_a)}</th>
<th scope="col">{_escape(name_b)}</th>
<th scope="col">{t("Diferença")}</th>
</tr></thead>
<tbody>{"".join(table_rows)}</tbody>
</table>
</div>
<p class="panel-note">
{t("A diferença é a razão entre o maior e o menor. Nas linhas de tempo, o destaque é de quem tem menos: a fila curta e o merge rápido.")}
</p>
</div>
</section>

<section>
<h2>{t("Curvas lado a lado")}</h2>
{_chart_set(charts)}
</section>
"""
    return _layout(
        t("{name_a} contra {name_b} - repository.best", name_a=name_a, name_b=name_b),
        body,
        description=(
            t("Comparação de maturidade entre {name_a} e {name_b}: números de desenvolvimento e curvas lado a lado.", name_a=name_a, name_b=name_b)
        ),
        og_url=(base_url.rstrip("/") + "/compare?a=" + quote(name_a, safe="") + "&b=" + quote(name_b, safe="")) if base_url else "",
        og_image=og_image_url(base_url),
    )


def render_error(title: str, message: str, base_url: str = "") -> str:
    """An error page, with the title and the reason of the failure."""
    body = f"""
<section>
<div class="card" style="text-align:center;padding:2.5rem 1.25rem">
<h1 style="margin-bottom:.5rem">{_escape(title)}</h1>
<p class="lead" style="margin:0 auto 1.5rem">{_escape(message)}</p>
{_search_form()}
<p style="margin:0"><a href="/">{t("Voltar para a página inicial")}</a></p>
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
                f'<div class="card demand"><div><a class="q" href="/search?q={_escape(query)}">'
                f'{_escape(query)}</a><div class="when">'
                f'{t("primeira vez {first_seen} · última vez {last_seen}", first_seen=_date(entry.get("first_seen")), last_seen=_date(entry.get("last_seen")))}'
                '</div></div><span class="count">'
                f'{t("{occurrences}× pedido", occurrences=_escape(entry.get("occurrences") or 0))}'
                '</span></div>'
            )
        table = "".join(cards)
    else:
        table = f'<p class="muted">{t("Nenhuma busca sem resposta ainda.")}</p>'

    body = f"""
<section>
<h1>{t("Mural de buscas sem resposta")}</h1>
<p class="lead">
{t("O que o catálogo ainda não cobre. A demanda mais repetida fica no topo: é ela que diz o que o diretório ainda não tem — e o que dá para construir.")}
</p>
<div class="grid" style="gap:.6rem">{table}</div>
</section>

<section>
<h2>{t("Espalhe o mural")}</h2>
<div class="note">
<p style="margin:0 0 .75rem">
{t("O mural é público e cresce com o uso. Três caminhos para levar a demanda para mais gente:")}
</p>
{_share_links(base_url + "/unanswered", t("repository.best — o Mural de Buscas sem Resposta")) if base_url else ""}
<p style="margin:.85rem 0 0" class="small">
<a href="/embed">{t("Embutir o mural no seu site")}</a> ·
<a href="/unanswered.xml">{t("Assinar o RSS")}</a>
</p>
</div>
</section>
"""
    return _layout(
        t("Mural de buscas sem resposta - repository.best"),
        body,
        description=(
            t("As buscas que o catálogo do repository.best não cobre: cada uma é uma demanda registrada, aberta para quem quiser construir a alternativa open source que falta.")
        ),
        og_url=(base_url + "/unanswered") if base_url else "",
        og_image=og_image_url(base_url),
    )


def render_embed_page(base_url: str = "") -> str:
    """The page that explains how to embed the wall on another site."""
    origin = base_url.rstrip("/")
    snippet = (
        f'<iframe src="{origin}'
        '/embed/mural" width="100%" height="320" style="border:0;border-radius:14px" title="'
        f'{t("Mural de buscas sem resposta")}"></iframe>'
    )
    body = f"""
<section>
<h1>{t("Widget do mural")}</h1>
<p class="lead">
{t("Um iframe e nada mais. Quem embute o mural traz gente para o diretório, e o mural mostra a demanda que essa pessoa não achou — o começo do ciclo.")}
</p>
<div class="grid-2">
<div class="card">
<h3>{t("O código")}</h3>
<pre><code>{_escape(snippet)}</code></pre>
<div class="share">
<span class="label">{t("Copiar")}</span>
<button class="btn btn--ghost btn--sm" type="button" data-copy="{_escape(snippet)}" data-toast="{t("Código copiado")}">{t("Código do widget")}</button>
</div>
<p class="small muted" style="margin-top:.75rem">
{t("A altura é livre: ajuste pelo atributo")} <code>height</code>.
</p>
</div>
<div class="card">
<h3>{t("Como ele se paga")}</h3>
<p class="muted small" style="margin:.35rem 0 0">
{t("Cada visitante do widget vê a demanda mais pedida. Ao clicar, ele chega na busca — que, se o catálogo não cobrir, registra uma demanda nova. O mural cresce, a demanda mais repetida sobe, e o diretório ganha o que falta.")}
</p>
</div>
</div>
</section>

<section>
<h2>{t("Prévia real")}</h2>
<p class="muted small" style="margin:.25rem 0 .85rem">
{t("O widget é servido pelo próprio diretório. O que está abaixo é ele rodando, sem mockup.")}
</p>
<div class="embed-preview">{snippet}</div>
</section>
"""
    return _layout(
        t("Widget do mural - repository.best"),
        body,
        description=t("O widget para embutir o Mural de Buscas sem Resposta em outro site."),
        og_url=(base_url + "/embed") if base_url else "",
        og_image=og_image_url(base_url),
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
        listing = f'<p class="empty">{t("Nenhuma busca sem resposta ainda.")}</p>'

    return f"""<!DOCTYPE html>
<html lang="{_html_lang()}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{t("Mural de buscas sem resposta - repository.best")}</title>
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
<h3>{t("Mural de buscas sem resposta")} <a href="{origin}/unanswered">{t("no repository.best →")}</a></h3>
{listing}
</div>
</body>
</html>
"""
