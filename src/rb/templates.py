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
import json
import os
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, Mapping, Sequence
from urllib.parse import quote

from . import bestmodel, charts, hardware, model_widget, numbers, visits
from .numbers import number
from .i18n import category_label, is_english, language_urls, t, visitor_language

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
  --series-3: #0b8a6a;
  --series-4: #b5179e;
  --series-5: #8a6d00;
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
    --series-2: #f0883e;
    --series-3: #2fc79c;
    --series-4: #f06ad8;
    --series-5: #d9b43a;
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
.brand svg { width: 1.7rem; height: 1.7rem; display: block; }
.brand span { font-size: 1.02rem; letter-spacing: -0.01em; }
nav.top-nav { margin-left: auto; display: flex; align-items: center; gap: .35rem; flex-wrap: wrap; }
nav.top-nav a {
  color: var(--muted); font-size: .92rem; font-weight: 500;
  padding: .38rem .7rem; border-radius: 999px;
}
nav.top-nav a:hover { color: var(--ink); background: var(--surface); text-decoration: none; }

/* ── blocks ─────────────────────────────────────────────────────────────── */
main { padding: 2.5rem 0 1rem; }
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
.grid > .card, .grid-2 > .card, .grid-3 > .card { margin-top: 0; }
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
  border: 0; background: transparent; color: var(--ink); font-family: inherit; text-overflow: ellipsis;
}
.search input:focus { outline: none; }
.search input::placeholder { color: var(--faint); }
.btn {
  display: inline-flex; align-items: center; justify-content: center; gap: .4rem;
  padding: .62rem 1.05rem; font-size: .95rem; font-weight: 600; font-family: inherit; line-height: 1.4;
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
.hero--split { display: grid; gap: 1.5rem 2.5rem; grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr); align-items: center; }
.prompt {
  display: grid; gap: .7rem; justify-items: start; background: var(--surface); border: 1px solid var(--accent);
  border-radius: var(--radius); padding: 1.1rem 1.2rem; box-shadow: var(--shadow); max-width: 44rem;
}
.prompt p { margin: 0; }
.prompt-label { font-size: .84rem; font-weight: 600; color: var(--muted); }
.prompt-text { font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace; font-size: .92rem; line-height: 1.55; overflow-wrap: anywhere; }
.by-hand .connects { margin-top: .8rem; grid-template-columns: minmax(0, 1fr); }
.demo { margin: 0; display: grid; gap: .7rem; min-width: 0; }
.demo p { margin: 0; }
.demo figcaption { font-size: .84rem; font-weight: 600; color: var(--muted); }
.demo-you { justify-self: end; max-width: 85%; background: var(--accent); color: var(--accent-ink); border-radius: var(--radius) var(--radius) 4px var(--radius); padding: .65rem .95rem; }
.demo-agent { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius) var(--radius) var(--radius) 4px; padding: 1rem 1.1rem; }
.demo-agent ol { list-style: none; margin: .7rem 0; padding: 0; }
.demo-agent li { padding: .55rem 0; border-top: 1px solid var(--line); overflow-wrap: anywhere; }
.demo-agent li a { font-weight: 650; }
.demo-agent li span { display: block; font-size: .84rem; color: var(--muted); font-variant-numeric: tabular-nums; }
.numbers { display: flex; flex-wrap: wrap; gap: 1rem 3rem; margin: 0 0 2.75rem; padding: 1.1rem 0; border-top: 1px solid var(--line); border-bottom: 1px solid var(--line); }
.numbers div { display: flex; flex-direction: column-reverse; }
.numbers dt { font-size: .84rem; color: var(--muted); }
.numbers dd { margin: 0; font-size: 1.45rem; font-weight: 700; letter-spacing: -.02em; line-height: 1.25; }
section > h2 + .search, section > h2 + .shelf { margin-top: .8rem; }
.shelf .n { color: var(--faint); }
@media (max-width: 52rem) { .hero--split { grid-template-columns: minmax(0, 1fr); } }
@media (max-width: 40rem) { .numbers { justify-content: space-between; gap: .8rem 1rem; } .numbers div { flex: 1 1 28%; } .numbers dd { font-size: 1.1rem; } }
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
.badge--piece { background: var(--accent-soft); color: var(--accent); }
.verdict--fusion { border-left: 4px solid var(--warn); }
.verdict--fusion .seal { background: var(--warn-soft); color: var(--warn); }
.verdict--gap { border-left: 4px solid var(--accent); }
.verdict--gap .seal { background: var(--accent-soft); color: var(--accent); }

/* ── the request, part by part, and how to start ────────────────────────── */
.ask-title { margin: 0 0 .6rem; font-size: 1.05rem; }
.understood { margin: 0 0 .8rem; color: var(--muted); }
.thinking { margin: .7rem 0 0; color: var(--muted); font-size: .9rem; }
.thinking:not([hidden])::before {
  content: ""; display: inline-block; width: .55rem; height: .55rem; margin-right: .5rem;
  border-radius: 50%; background: var(--accent); animation: think 1.1s ease-in-out infinite;
}
.thinking.failed::before { animation: none; background: var(--faint); }
@keyframes think { 50% { opacity: .25; } }
@media (prefers-reduced-motion: reduce) { .thinking::before { animation: none !important; } }
#answer.busy { opacity: .55; transition: opacity .15s ease; }
.talk { margin-top: 1rem; }
.talk .ask-q { margin: 0 0 .5rem; font-weight: 600; }
.talk .examples { margin: 0 0 .7rem; }
.talk .small { margin: .5rem 0 0; }
.chip-btn {
  font: inherit; font-size: .9rem; color: var(--ink); background: var(--surface); cursor: pointer;
  border: 1px solid var(--line); border-radius: 999px; padding: .4rem .85rem; text-align: left;
}
.chip-btn:hover { border-color: var(--accent); }
.parts { list-style: none; margin: 0; padding: 0; display: grid; gap: .6rem; }
.part {
  display: flex; gap: .9rem; background: var(--surface); border: 1px solid var(--line);
  border-radius: var(--radius); padding: .95rem 1.1rem;
}
.part > div { min-width: 0; flex: 1; }
.step-n {
  flex: 0 0 auto; width: 1.7rem; height: 1.7rem; border-radius: 50%; display: grid; place-items: center;
  font-size: .85rem; font-weight: 700; color: var(--accent); background: var(--accent-soft);
}
.part-body { display: flex; flex-wrap: wrap; gap: .4rem 1.2rem; align-items: center; margin-top: .4rem; }
.finds { flex: 1 1 100%; display: grid; gap: .5rem; justify-items: start; }
.find {
  width: 100%; display: flex; flex-wrap: wrap; gap: .2rem .8rem; align-items: baseline;
  border-top: 1px solid var(--line); padding-top: .5rem;
}
.find p { flex: 1 1 100%; margin: 0; font-size: .88rem; color: var(--muted); overflow-wrap: anywhere; }
.paths { display: grid; gap: .8rem; grid-template-columns: repeat(auto-fit, minmax(min(100%, 20rem), 1fr)); }
#answer h2 { margin-bottom: .8rem; }
#answer .verdict h2 { margin-bottom: .25rem; }
.paths .card { margin: 0; }
.path h3 { margin: 0 0 .4rem; }
.path p { margin: 0 0 .8rem; }
.sponsor { border-color: var(--accent, #4262ef); margin: 0 0 .8rem; }
.sponsor h3, .sponsor h2 { margin: .5rem 0 .4rem; }
.sponsor p { margin: 0 0 .8rem; }
form + p.small, .do + p.small { margin-top: .8rem; }
.stages { display: grid; gap: .6rem; padding-left: 1.2rem; color: var(--muted, #667085); }
.stages .is-now { color: inherit; font-weight: 700; }
.stages .is-done::after { content: " ✓"; }
textarea { width: 100%; padding: .7rem .8rem; margin: .4rem 0; font: inherit; color: inherit; background: transparent; border: 1px solid currentColor; border-radius: 10px; }
.linklike { padding: 0; border: 0; background: none; color: inherit; font: inherit; text-decoration: underline; cursor: pointer; }
.do { list-style: none; counter-reset: do; margin: 0; padding: 0; display: grid; gap: .8rem; }
.do li { counter-increment: do; display: grid; grid-template-columns: 1.4rem minmax(0, 1fr); align-items: center; }
.do li::before { content: counter(do) "."; color: var(--muted); font-variant-numeric: tabular-nums; }
.do li > * { grid-column: 2; justify-self: start; }
.do li > .brief { justify-self: stretch; }
.brief { margin-top: .6rem; }
.brief summary { cursor: pointer; color: var(--muted); font-size: .88rem; }
.brief pre {
  white-space: pre-wrap; overflow-wrap: anywhere; font-size: .82rem; max-height: 22rem; overflow: auto;
  background: var(--surface-2); border: 1px solid var(--line); border-radius: var(--radius-sm); padding: .9rem;
}
.brief .cand-list { margin-top: .8rem; }

/* ── candidates ─────────────────────────────────────────────────────────── */
.cand-list { display: grid; gap: .6rem; }
.cand {
  display: flex; gap: 1.25rem; align-items: flex-start; justify-content: space-between;
  background: var(--surface); border: 1px solid var(--line);
  border-radius: var(--radius); padding: .95rem 1.1rem;
  transition: border-color .12s ease, transform .12s ease;
}
.cand:hover { border-color: var(--accent); transform: translateY(-1px); }
.cand > div:nth-child(2) { flex: 1; min-width: 0; }
.cand .name { font-weight: 650; color: var(--ink); }
.cand .meta { display: flex; flex-wrap: wrap; gap: .4rem; margin-top: .45rem; align-items: center; }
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

.demands { display: grid; gap: .55rem; }
.demands .card { margin: 0; padding: .85rem 1.1rem; }
.demand > div { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.demand .count { white-space: nowrap; }
.demands + h2 { margin: 2rem 0 .8rem; }

/* ── lists of projects ──────────────────────────────────────────────────── */
.stats { margin: 1.1rem 0 0; color: var(--muted); font-size: .9rem; }
.stats b { color: var(--ink); }
.crumbs { margin: 0 0 .6rem; font-size: .88rem; color: var(--muted); }
.pick-card { display: grid; gap: .15rem; align-content: start; color: var(--ink); padding: .95rem 1.1rem; }
.pick-card:hover { text-decoration: none; border-color: var(--accent); }
.pick-card .n { color: var(--muted); font-weight: 500; font-size: .85rem; }
.pick-card .small { overflow-wrap: anywhere; line-height: 1.45; }
.pick-card .names { display: grid; gap: .15rem; }
.index { list-style: none; margin: .8rem 0 0; padding: 0; columns: 4 9.5rem; column-gap: 1.2rem; }
.index li { break-inside: avoid; padding: .22rem 0; }
.section-head { display: flex; justify-content: space-between; align-items: baseline; gap: 1rem; margin-bottom: .8rem; }
.section-head h2 { margin: 0; }
.section-head a { white-space: nowrap; font-size: .92rem; }
.cand .about { margin: .2rem 0 0; color: var(--muted); font-size: .93rem; line-height: 1.5; overflow-wrap: anywhere; }
.actions { display: flex; flex-wrap: wrap; gap: .5rem; margin-top: 1.1rem; }
.connects { display: grid; gap: .8rem; grid-template-columns: repeat(auto-fit, minmax(min(100%, 17rem), 1fr)); margin-bottom: .8rem; }
.connects .card { margin: 0; }
.connect { display: flex; flex-direction: column; align-items: flex-start; gap: .5rem; }
.connect h3, .connect p { margin: 0; }
.connect pre { width: 100%; white-space: pre-wrap; overflow-wrap: anywhere; margin: 0; font-size: .8rem; }
.connect pre.lines { white-space: pre; overflow-wrap: normal; overflow-x: auto; }
.connect { min-width: 0; }
.vote { margin: 0; }
.vote .n { color: var(--accent); }
.vote .n:empty { display: none; }
.hire { margin: .9rem 0 0; }
.recipe { margin-top: .9rem; padding-top: .8rem; border-top: 1px solid var(--line); }
.recipe h4 { margin: 0 0 .5rem; font-size: .95rem; }
.connect .btn { margin-top: auto; }
.pillar h3 { margin: 0 0 .35rem; } .pillar p { margin: 0; }
.tools { margin: 0; display: grid; gap: .2rem; } .tools dd { margin: 0 0 .7rem; color: var(--muted); }
.verdict p + p { margin-top: .45rem; }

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
footer.bottom nav { display: flex; flex-wrap: wrap; gap: .3rem 1.1rem; font-size: .88rem; }
footer.bottom nav a { color: var(--muted); }
footer.bottom p { margin: 0; flex: 1 1 100%; color: var(--muted); font-size: .88rem; }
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
.maturity > .muted { margin: .1rem 0 0; }
/* The four questions: one number each, and the shape of its last year. */
.asks { display: grid; grid-template-columns: repeat(4, 1fr); gap: .8rem; margin: 1.1rem 0; }
.ask {
  display: flex; flex-direction: column; gap: .35rem; padding: 1.05rem 1.1rem;
  background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius);
  color: var(--ink); text-decoration: none;
}
.ask:hover { border-color: var(--accent); text-decoration: none; }
.ask:focus-visible, .tc-plot:focus-visible, .ranges button:focus-visible, .chartset .chip:focus-visible,
.maturity summary:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.ask .q { font-size: .84rem; color: var(--muted); }
.ask .v { font-size: 1.55rem; font-weight: 700; letter-spacing: -.02em; line-height: 1.2; }
.ask .delta { font-size: .84rem; letter-spacing: 0; margin-left: .45rem; color: var(--muted); white-space: nowrap; }
.ask .delta.up { color: var(--ok); }
.ask .delta.down { color: var(--danger); }
.ask .d { font-size: .8rem; line-height: 1.4; color: var(--muted); }
.ask .spark { height: 30px; } .ask .meter { margin: 11px 0; }
.spark { width: 100%; display: block; overflow: visible; }
.meter { display: block; height: 8px; border-radius: 999px; background: color-mix(in srgb, var(--tone, var(--accent)) 20%, transparent); overflow: hidden; }
.meter i { display: block; height: 100%; min-width: 2px; border-radius: 999px; background: var(--tone, var(--accent)); }
.meter[data-tone="ok"] { --tone: var(--ok); } .meter[data-tone="warn"] { --tone: var(--warn); } .meter[data-tone="danger"] { --tone: var(--danger); }
/* The raw counts: a line of reference, not a wall of boxes. */
.facts { display: flex; flex-wrap: wrap; gap: .7rem 1.9rem; margin: 0 0 1.2rem; padding: .2rem .1rem; }
.facts dt { font-size: .78rem; color: var(--muted); }
.facts dd { margin: 0; font-weight: 600; }
/* Who is on the charts. It stays in sight while the charts go by. */
.versus {
  position: sticky; top: 4rem; z-index: 6; display: flex; flex-wrap: wrap; gap: .5rem .8rem; align-items: center; justify-content: space-between;
  padding: .6rem .8rem; margin-bottom: .6rem; background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); box-shadow: var(--shadow);
  scroll-margin-top: 5rem;
}
.whos, .offers, .versus .add, .versus form { display: flex; flex-wrap: wrap; gap: .4rem; align-items: center; }
.who { display: inline-flex; align-items: center; gap: .4rem; font-size: .88rem; font-weight: 600; padding: .25rem .6rem; border: 1px solid var(--line); border-radius: 999px; }
.who a { color: var(--ink); } .who .drop { color: var(--muted); font-size: 1.1rem; line-height: 1; padding: .15rem .3rem; margin-right: -.3rem; }
.who i { width: .65rem; height: .65rem; border-radius: 50%; background: var(--accent); }
.who i.s2 { background: var(--series-2); } .who i.s3 { background: var(--series-3); } .who i.s4 { background: var(--series-4); } .who i.s5 { background: var(--series-5); }
.versus input { font: inherit; font-size: .9rem; width: 13rem; max-width: 100%; padding: .4rem .7rem; border: 1px solid var(--line); border-radius: var(--radius-sm); background: var(--bg); color: var(--ink); }
.offers { margin: 0 0 .9rem; } .offer { font-size: .84rem; color: var(--muted); border: 1px dashed var(--line); border-radius: 999px; padding: .22rem .65rem; }
.offer:hover { color: var(--ink); border-color: var(--accent); text-decoration: none; }
.maturity.busy { opacity: .55; transition: opacity .15s ease; }
.maturity > #estrelas { margin-bottom: 1.4rem; } .by-number { margin: 1.6rem 0 .7rem; }
.tiles { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .8rem; }
.tile {
  background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius);
  padding: 1.2rem 1.25rem; min-width: 0; scroll-margin-top: 5rem;
}
.tile--wide { grid-column: 1 / -1; }
.tile h3 { margin: 0 0 .3rem; font-size: 1.05rem; }
.tile h4, .chart h3 { margin: 0 0 .2rem; font-size: .9rem; }
.insight, .cap { font-size: .86rem; line-height: 1.5; color: var(--muted); margin: 0 0 .9rem; }
.pair section { margin: 0; padding: 0; min-width: 0; }
.pair { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1.8rem; }
.stack { display: grid; gap: 1.5rem; margin-top: .7rem; } .stack .insight { margin: .6rem 0 0; }
.split { display: flex; justify-content: space-between; gap: 1rem; font-size: .88rem; margin: .55rem 0 .35rem; }
.split b { font-size: 1.15rem; margin-right: .2rem; }
.ranges { display: inline-flex; padding: 3px; margin: 0 0 1.1rem; background: var(--surface-2); border: 1px solid var(--line); border-radius: 999px; }
.ranges button {
  font: inherit; font-size: .82rem; font-weight: 600; min-height: 32px; padding: 0 .95rem; cursor: pointer;
  border: 0; border-radius: 999px; background: transparent; color: var(--muted);
}
.ranges button:hover { color: var(--ink); }
.ranges button[aria-pressed="true"] { background: var(--accent); color: var(--accent-ink); }
[data-ranges].js [data-off] { display: none; }
/* A chart over time. The marks stretch; the text is HTML and does not. */
.tc { padding: 1.4rem 0 2.5rem 3rem; position: relative; }
.tc-plot { position: relative; height: 190px; touch-action: pan-y; border-radius: 4px; cursor: crosshair; }
.tc-plot svg { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }
.tc-grid { position: absolute; left: 0; right: 0; border-top: 1px solid var(--line); }
.tc-grid b { position: absolute; right: 100%; top: 0; transform: translateY(-50%); padding-right: .55rem; white-space: nowrap; }
.tc-grid b, .tc-x span, .tc-mark { font: 500 .74rem/1 inherit; font-family: inherit; font-size: .74rem; line-height: 1; font-weight: 500; font-style: normal; color: var(--muted); font-variant-numeric: tabular-nums; }
.tc-x { position: relative; height: 0; }
.tc-x span { position: absolute; top: .6rem; transform: translateX(-50%); white-space: nowrap; text-align: center; line-height: 1.3; }
.tc-x [data-edge="start"] { transform: none; margin-left: -.2rem; } .tc-x [data-edge="end"] { transform: translateX(-85%); }
path.line { fill: none; stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; vector-effect: non-scaling-stroke; }
path.s1 { stroke: var(--accent); } path.s2 { stroke: var(--series-2); }
path.s3 { stroke: var(--series-3); } path.s4 { stroke: var(--series-4); } path.s5 { stroke: var(--series-5); }
path.area { fill: var(--accent); opacity: .1; }
.tc-dot { position: absolute; width: 10px; height: 10px; margin: 0 0 -5px -5px; border-radius: 50%; border: 2px solid var(--surface); background: var(--accent); }
.tc-dot.s2, .tc-legend .s2 { background: var(--series-2); }
.tc-dot.s3, .tc-legend .s3, .tc-tip i.s3 { background: var(--series-3); }
.tc-dot.s4, .tc-legend .s4, .tc-tip i.s4 { background: var(--series-4); }
.tc-dot.s5, .tc-legend .s5, .tc-tip i.s5 { background: var(--series-5); }
.tc-bars { position: absolute; inset: 0; display: flex; gap: 2px; align-items: flex-end; } .tc-bars--dense { gap: 1px; }
.tc-bars s { flex: 1 1 0; height: 100%; display: flex; align-items: flex-end; justify-content: center; text-decoration: none; }
.tc-bars u { width: 100%; max-width: 24px; min-height: 1px; border-radius: 3px 3px 0 0; background: var(--accent); }
.tc-bars .off u { background: color-mix(in srgb, var(--accent) 45%, var(--surface)); }
.tc-bars .running u { background: color-mix(in srgb, var(--accent) 22%, var(--surface)); box-shadow: inset 0 0 0 1px var(--accent); }
.tc-bars s.at u { background: var(--ink); }
.tc-mark { position: absolute; transform: translate(-50%, -.4rem); color: var(--ink); }
.tc-mark[data-edge="start"] { transform: translate(0, -.4rem); } .tc-mark[data-edge="end"] { transform: translate(-85%, -.4rem); }
.tc-cross { position: absolute; top: 0; bottom: 0; border-left: 1px solid var(--muted); pointer-events: none; }
.tc-tip {
  position: absolute; z-index: 5; top: -.6rem; pointer-events: none; min-width: 8.5rem; padding: .5rem .7rem;
  background: var(--surface-2); color: var(--ink); border: 1px solid var(--line); border-radius: var(--radius-sm);
  box-shadow: var(--shadow); font-size: .8rem; line-height: 1.45; white-space: nowrap;
}
.tc-tip[hidden], .tc-cross[hidden] { display: none; }
.tc-tip b { font-size: .98rem; } .tc-tip div { color: var(--muted); } .tc-tip small { display: block; color: var(--muted); }
.tc-tip i, .tc-legend i { display: inline-block; width: 14px; height: 3px; border-radius: 2px; margin-right: .45rem; vertical-align: middle; background: var(--accent); }
.tc-tip i.s2 { background: var(--series-2); }
.tc-legend { display: flex; flex-wrap: wrap; gap: .3rem 1.2rem; margin: 0; font-size: .84rem; }
.maturity summary, .tc-table summary { cursor: pointer; font-size: .8rem; color: var(--muted); width: fit-content; padding: .25rem 0; }
.maturity summary:hover, .tc-table summary:hover { color: var(--ink); }
.tc-table > div { max-height: 17rem; overflow: auto; border: 1px solid var(--line); border-radius: var(--radius-sm); margin: .3rem 0 .6rem; }
.tc-table table { font-size: .82rem; } .tc-table th, .tc-table td { padding: .35rem .7rem; }
.tc-table tbody th { font-weight: 500; text-align: left; } .tc-table td { text-align: right; font-variant-numeric: tabular-nums; }
.tc-table small { color: var(--muted); } .tc-table .cap { margin: .2rem 0 .4rem; }
.checks { list-style: none; margin: 0 0 .9rem; padding: 0; display: grid; gap: .75rem; }
.checks li { display: grid; grid-template-columns: minmax(0, 11rem) minmax(0, 1fr) 2.8rem; gap: .1rem .8rem; align-items: center; font-size: .88rem; }
.checks b { text-align: right; font-variant-numeric: tabular-nums; } .checks b small { color: var(--muted); font-weight: 500; }
.checks .why { grid-column: 1 / -1; font-size: .78rem; color: var(--muted); }
.checks-rest { font-size: .84rem; color: var(--muted); margin: 0 0 .5rem; } .checks-rest b { color: var(--ink); font-weight: 600; }
.sources { margin-top: 1rem; } .sources td, .sources th { font-size: .82rem; }
.charts { display: grid; gap: 1.4rem; }
.chartset { margin-top: 1rem; padding: 1.2rem 1.25rem; background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); }
.chartset .chips { display: flex; gap: .4rem; flex-wrap: wrap; }
.chartset .chip {
  font-family: inherit; font-size: .82rem; font-weight: 600; cursor: pointer; min-height: 32px;
  padding: 0 .85rem; border-radius: 999px;
  border: 1px solid var(--line); background: var(--surface-2); color: var(--muted);
}
.chartset .chip:hover { border-color: var(--accent); color: var(--ink); }
.chartset .chip[aria-pressed="true"] { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
.chartset .chart[hidden] { display: none; }
@media (max-width: 60rem) { .asks { grid-template-columns: repeat(2, 1fr); } .tiles, .pair { grid-template-columns: minmax(0, 1fr); } }
@media (max-width: 40rem) {
  .asks { gap: .55rem; } .ask { padding: .8rem .85rem; } .ask .v { font-size: 1.22rem; } .ask .delta { display: block; margin: .15rem 0 0; }
  .versus { position: static; padding: .5rem .6rem; }
  .versus .add, .versus form { flex: 1 1 100%; } .versus input { flex: 1; width: auto; min-width: 0; }
  .tile, .chartset { padding: 1rem; } .tc-plot { height: 165px; } .tc-x [data-minor] { display: none; }
  .checks li { grid-template-columns: minmax(0, 1fr) 6rem 2.6rem; }
}
.checklist { list-style: none; margin: .3rem 0 0; padding: 0; display: grid; gap: .4rem; }
.checklist li { display: flex; align-items: baseline; gap: .6rem; font-size: .92rem; }
.checklist .mark { font-weight: 700; width: 1rem; text-align: center; }
.checklist li.yes .mark { color: var(--ok); }
.checklist li.no .mark { color: var(--faint); }
.checklist li.no .what { color: var(--faint); }
.legend { display: flex; gap: 1rem; flex-wrap: wrap; font-size: .76rem; color: var(--muted); margin-top: .45rem; }
.legend .sw { display: inline-block; width: .65rem; height: .65rem; border-radius: 3px; margin-right: .3rem; vertical-align: -1px; }
.panel-note { font-size: .78rem; color: var(--muted); margin: 1.1rem 0 0; }
.compare-check { display: flex; align-items: flex-start; padding-top: .15rem; }
.compare-check input { width: 1rem; height: 1rem; accent-color: var(--accent); cursor: pointer; }
.compare-bar { display: flex; gap: .8rem; align-items: center; flex-wrap: wrap; margin-top: .9rem; }
.compare-bar .btn[disabled] { opacity: .45; cursor: not-allowed; }
.compare-picker { display: flex; gap: .5rem; align-items: center; flex-wrap: wrap; margin-top: .9rem; }
.compare-picker label { font-size: .82rem; font-weight: 600; color: var(--muted); }
.compare-picker input:not([type=hidden]), .compare-form input {
  font-family: inherit; font-size: .88rem; padding: .42rem .6rem;
  border: 1px solid var(--line); border-radius: var(--radius-sm);
  background: var(--surface); color: var(--ink); max-width: 100%;
}
.compare-form { display: grid; gap: .55rem; justify-items: start; max-width: 34rem; margin-top: 1.2rem; }
.compare-form label { font-size: .82rem; font-weight: 600; color: var(--muted); }
.compare-form input { width: 100%; padding: .65rem .7rem; }
.compare-many.study-table { min-width: 0; table-layout: fixed; }
.study h4 { margin: .8rem 0 .2rem; }
.study ul { margin: 0 0 .5rem; padding-left: 1.1rem; }
.study li { margin-bottom: .35rem; }
.prefusion-form { display: grid; gap: .7rem; max-width: 34rem; }
.prefusion-form label { display: grid; gap: .25rem; font-weight: 600; color: var(--muted); }
.prefusion-form input { width: 100%; padding: .65rem .7rem; font: inherit; color: var(--ink); background: var(--bg); border: 1px solid var(--line); border-radius: var(--radius-sm); }
.compare-picker input:not([type=hidden]) { width: 18rem; }
.compare-head { display: grid; gap: 1rem; grid-template-columns: repeat(auto-fit, minmax(18rem, 1fr)); margin-top: 1.4rem; }
.compare-head .compare-card { margin-top: 0; }
.compare-card h3 { margin: 0 0 .35rem; font-size: 1rem; word-break: break-word; }
.compare-card h3 a { text-decoration: none; }
.compare-actions { margin-top: .9rem; }
.compare-table th[scope="row"] { text-align: left; font-weight: 600; color: var(--ink); }
.compare-table td { text-align: right; font-variant-numeric: tabular-nums; }
.compare-table td.lead { color: var(--ok); font-weight: 700; }
.compare-table td.ratio { color: var(--faint); font-size: .82rem; }
.compare-table th[scope="row"] { text-transform: none; letter-spacing: 0; font-size: .9rem; }
.compare-table thead th { font-size: .82rem; text-transform: none; letter-spacing: 0; color: var(--muted); }
.compare-table thead th + th { text-align: right; }
.compare-many { min-width: 46rem; } .compare-many thead th { overflow-wrap: anywhere; vertical-align: bottom; }
.compare-many th:first-child { position: sticky; left: 0; background: var(--surface); }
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
  /* One line for the brand and one for the menu, which slides sideways. */
  header.top .shell { flex-direction: column; align-items: stretch; gap: .2rem; padding-top: .55rem; padding-bottom: .35rem; }
  nav.top-nav { margin: 0 -.4rem; flex-wrap: nowrap; overflow-x: auto; gap: 0; scrollbar-width: none; }
  nav.top-nav { justify-content: space-between; }
  nav.top-nav a { white-space: nowrap; font-size: .8rem; padding-left: .3rem; padding-right: .3rem; }
  nav.top-nav a.wide { display: none; }
  .search input { padding: .7rem .6rem; text-overflow: ellipsis; }
  .search .btn { padding-left: .85rem; padding-right: .85rem; }
  .demand { flex-wrap: wrap; gap: .5rem .8rem; }
  .demand > div { flex: 1 1 100%; }
  .demand { justify-content: flex-start; }
  .demand .count { order: 1; }
  .grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .6rem; }
  .pick-card { padding: .8rem .85rem; }
  .steps { gap: .6rem; }
  .compare-table .ratio, .compare-table:not(.compare-many) thead th:last-child { display: none; }
  .compare-many { min-width: 34rem; table-layout: fixed; } .compare-many th:first-child { width: 8.2rem; }
  .compare-many th[scope="row"] { font-size: .8rem; }
  .compare-table th, .compare-table td { padding: .6rem .55rem; overflow-wrap: anywhere; }
  dl.meta { grid-template-columns: 1fr; gap: .1rem; }
  dl.meta dt { margin-top: .5rem; }
  .cand { gap: .7rem; padding: .85rem .9rem; }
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
  // The names of the projects, for the fields of the comparison.
  var typing;
  document.addEventListener('input', function (event) {
    var field = event.target;
    if (!field.matches('[data-names]') || field.value.trim().length < 2) { return; }
    clearTimeout(typing);
    typing = setTimeout(function () {
      var said = field.value;
      fetch('/api/repos?limit=12&q=' + encodeURIComponent(said.trim())).then(function (reply) {
        return reply.ok ? reply.json() : [];
      }).then(function (found) {
        if (field.value !== said) { return; }
        field.list.replaceChildren.apply(field.list, found.map(function (one) {
          var option = document.createElement('option');
          option.value = one.full_name;
          return option;
        }));
      }).catch(function () {});
    }, 150);
  });
  document.addEventListener('click', function (event) {
    var button = event.target.closest('[data-copy]');
    if (!button) { return; }
    var value = button.getAttribute('data-copy');
    var done = function () {
      toast(button.getAttribute('data-toast') || (english ? 'Copied' : 'Copiado'));
      // The button says it too. A second click only starts the time again.
      if (!button._label) { button._label = button.textContent; button.style.minWidth = button.offsetWidth + 'px'; }
      button.textContent = english ? 'Copied!' : 'Copiado!';
      window.clearTimeout(button._t);
      button._t = window.setTimeout(function () { button.textContent = button._label; button._label = ''; button.style.minWidth = ''; }, 2000);
    };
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
  // One vote for each request. The server is who counts; this only remembers
  // the button that was pressed here.
  function voted(form) {
    var button = form.querySelector('button');
    button.disabled = true;
    button.title = button.getAttribute('data-voted');
  }
  function kept() { try { return JSON.parse(localStorage.getItem('rb-votes') || '[]'); } catch (err) { return []; } }
  document.querySelectorAll('[data-vote]').forEach(function (form) {
    if (kept().indexOf(form.getAttribute('data-vote')) >= 0) { voted(form); }
  });
  document.addEventListener('submit', function (event) {
    var form = event.target.closest('[data-vote]');
    if (!form) { return; }
    event.preventDefault();
    fetch(form.action, {method: 'POST', headers: {'Accept': 'application/json'}}).then(function (reply) {
      if (!reply.ok) { throw new Error('vote'); }
      return reply.json();
    }).then(function (data) {
      form.querySelector('[data-votes]').textContent = '+' + data.votes;
      voted(form);
      toast(form.querySelector('button').title);
      try { localStorage.setItem('rb-votes', JSON.stringify(kept().concat(form.getAttribute('data-vote')).slice(-200))); } catch (err) {}
    }).catch(function () { toast(english ? 'The vote was not counted. Try again.' : 'O voto não entrou. Tente de novo.'); });
  });

  // The preview of the widget is as tall as the widget.
  document.querySelectorAll('.embed-preview iframe').forEach(function (frame) {
    function fit() { try { frame.style.height = frame.contentDocument.body.scrollHeight + 'px'; } catch (err) {} }
    frame.addEventListener('load', fit);
    window.addEventListener('resize', fit);
    fit();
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
  // The listeners are on the document because the answer can be replaced.
  function marked() {
    return Array.prototype.map.call(
      document.querySelectorAll('[data-compare]:checked'),
      function (box) { return box.getAttribute('data-compare'); });
  }
  document.addEventListener('change', function (event) {
    var go = document.querySelector('[data-compare-go]');
    if (!go || !event.target.matches('[data-compare]')) { return; }
    var two = marked();
    go.disabled = two.length < 2 || two.length > 5;
    go.textContent = two.length === 2
      ? (english ? 'Compare ' : 'Comparar ') + two[0] + (english ? ' with ' : ' com ') + two[1]
      : two.length > 5 ? (english ? 'Mark up to 5' : 'Marque até 5')
      : two.length > 2 ? (english ? 'Compare these ' + two.length : 'Comparar estes ' + two.length)
      : (english ? 'Compare the marked ones' : 'Comparar os marcados');
  });
  document.addEventListener('click', function (event) {
    var two = marked();
    if (event.target.closest('[data-compare-go]') && two.length >= 2 && two.length <= 5) {
      window.location.href = '/compare?' + two.map(function (name, at) {
        return 'abcde'.charAt(at) + '=' + encodeURIComponent(name);
      }).join('&');
    }
  });

  // What the catalog does not have, looked up on GitHub from this browser.
  // The names and descriptions there are written by anyone: text only.
  function find(slot) {
    if (slot._asked) { return; }
    slot._asked = true;
    var words = slot.getAttribute('data-github');
    var fallback = slot.querySelector('[data-find]');
    fetch('https://api.github.com/search/repositories?per_page=8&q=' +
          encodeURIComponent(words + ' stars:>50 archived:false'), {referrerPolicy: 'no-referrer'})
      .then(function (reply) { if (!reply.ok) { throw new Error(reply.status); } return reply.json(); })
      .then(function (data) {
        var found = (data.items || []).filter(function (item) {
          return item.license && String(item.html_url).indexOf('https://github.com/') === 0;
        }).slice(0, 3);
        var note = document.createElement('span');
        note.className = 'small muted';
        note.textContent = found.length
          ? (english ? 'Found on GitHub just now, not checked by us:' : 'Achados agora no GitHub, ainda sem a nossa conferência:')
          : (english ? 'Nothing well known on GitHub either. The field is open.' : 'Nada conhecido no GitHub também. O campo está livre.');
        slot.insertBefore(note, fallback);
        found.forEach(function (item) {
          var row = document.createElement('div');
          row.className = 'find';
          var link = document.createElement('a');
          link.href = item.html_url; link.target = '_blank'; link.rel = 'noopener nofollow';
          link.textContent = item.full_name;
          var stars = document.createElement('span');
          stars.className = 'small muted';
          stars.textContent = item.stargazers_count.toLocaleString(english ? 'en' : 'pt-BR') +
            (english ? ' stars' : ' estrelas');
          var add = document.createElement('a');
          add.className = 'small'; add.target = '_blank'; add.rel = 'noopener';
          add.href = slot.getAttribute('data-add') + '&repository=' + encodeURIComponent(item.html_url);
          add.textContent = english ? 'Add to the catalog' : 'Colocar no catálogo';
          var about = document.createElement('p');
          about.textContent = (item.description || '').slice(0, 140);
          row.append(link, stars, add, about);
          slot.insertBefore(row, fallback);
        });
        fallback.textContent = english ? 'See more on GitHub' : 'Ver mais no GitHub';
      })
      .catch(function () { fallback.textContent = english ? 'Search on GitHub' : 'Procurar no GitHub'; });
  }
  function findAll() { document.querySelectorAll('[data-github][data-auto]').forEach(find); }
  document.addEventListener('click', function (event) {
    var link = event.target.closest('[data-find]');
    var slot = link && link.closest('[data-github]');
    if (slot && !slot._asked && window.fetch) { event.preventDefault(); find(slot); }
  });

  // The conversation: the first request, then what the person adds to it.
  var answer = document.querySelector('#answer[data-said]');
  var thinking = document.querySelector('[data-thinking]');
  var working = thinking ? thinking.textContent : '';
  var busy = false;
  function ask(said, first) {
    if (busy) { return; }
    busy = true;
    thinking.hidden = false;
    thinking.classList.remove('failed');
    thinking.textContent = working;
    if (!first) { answer.classList.add('busy'); thinking.scrollIntoView({block: 'center'}); }
    fetch('/api/assist?lang=' + (english ? 'en' : 'pt'), {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({said: said, wall: /[?&]from=wall(&|$)/.test(window.location.search)})
    }).then(function (reply) { if (!reply.ok) { throw new Error(reply.status); } return reply.json(); })
      .then(function (data) {
        if (!data.html) { throw new Error('no answer'); }
        answer.innerHTML = data.html;
        answer.setAttribute('data-said', JSON.stringify(said));
        thinking.hidden = true;
      })
      .catch(function () {
        thinking.classList.add('failed');
        thinking.textContent = thinking.getAttribute('data-failed');
      })
      .then(function () { busy = false; answer.classList.remove('busy'); findAll(); });
  }
  function say(text) {
    var said = JSON.parse(answer.getAttribute('data-said'));
    if (text.trim()) { ask(said.concat([text.trim()]), false); }
  }
  document.addEventListener('submit', function (event) {
    if (!answer || !event.target.matches('[data-talk]')) { return; }
    event.preventDefault();
    say(event.target.querySelector('input').value);
  });
  document.addEventListener('click', function (event) {
    var chip = event.target.closest('[data-say]');
    if (answer && chip) { say(chip.getAttribute('data-say')); }
  });
  if (answer && answer.hasAttribute('data-pending')) {
    ask(JSON.parse(answer.getAttribute('data-said')), true);
  } else { findAll(); }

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

  // The range of the stars: one view at a time.
  function ranges(root) { root.querySelectorAll('[data-ranges]').forEach(function (box) {
    var buttons = box.querySelectorAll('[data-range]');
    if (!buttons.length) { return; }
    box.classList.add('js');
    buttons.forEach(function (button) {
      button.addEventListener('click', function () {
        buttons.forEach(function (one) { one.setAttribute('aria-pressed', one === button ? 'true' : 'false'); });
        box.querySelectorAll('[data-view]').forEach(function (view) {
          view.toggleAttribute('data-off', view.getAttribute('data-view') !== button.getAttribute('data-range'));
        });
      });
    });
  }); }
  ranges(document);

  // The readout of a chart: the nearest date under the pointer, or the one
  // the arrow keys choose. The same numbers are in the table below it.
  function readouts(root) { root.querySelectorAll('[data-tc]').forEach(function (chart) {
    var data = JSON.parse(chart.getAttribute('data-tc'));
    var plot = chart.querySelector('.tc-plot');
    var tip = chart.querySelector('.tc-tip');
    var cross = chart.querySelector('.tc-cross');
    var bars = chart.querySelectorAll('.tc-bars s');
    var at = -1;
    var hide = function () {
      tip.hidden = cross.hidden = true;
      if (bars[at]) { bars[at].classList.remove('at'); }
      at = -1;
    };
    var show = function (index) {
      if (index === at) { return; }
      if (bars[at]) { bars[at].classList.remove('at'); }
      at = index;
      var row = data.rows[index];
      tip.textContent = '';
      var when = document.createElement('div');
      when.textContent = row[1];
      tip.appendChild(when);
      row[2].forEach(function (value, number) {
        var line = document.createElement('div');
        if (data.names.length > 1) {
          var key = document.createElement('i');
          key.className = 's' + (number + 1);
          line.appendChild(key);
        }
        var strong = document.createElement('b');
        strong.textContent = value;
        strong.style.color = 'var(--ink)';
        line.appendChild(strong);
        line.appendChild(document.createTextNode(' ' + data.names[number]));
        tip.appendChild(line);
      });
      if (row[3]) {
        var note = document.createElement('small');
        note.textContent = row[3];
        tip.appendChild(note);
      }
      tip.hidden = false;
      if (bars[index]) { bars[index].classList.add('at'); } else { cross.hidden = false; cross.style.left = row[0] + '%'; }
      var x = row[0] / 100 * plot.clientWidth;
      var left = x + 14 + tip.offsetWidth > plot.clientWidth ? x - 14 - tip.offsetWidth : x + 14;
      tip.style.left = Math.max(-40, left) + 'px';
    };
    var follow = function (event) {
      var box = plot.getBoundingClientRect();
      var x = (event.clientX - box.left) / box.width * 100;
      var best = 0;
      data.rows.forEach(function (row, index) {
        if (Math.abs(row[0] - x) < Math.abs(data.rows[best][0] - x)) { best = index; }
      });
      show(best);
    };
    plot.addEventListener('pointermove', follow);
    plot.addEventListener('pointerdown', follow);
    plot.addEventListener('pointerleave', function (event) { if (event.pointerType === 'mouse') { hide(); } });
    plot.addEventListener('blur', hide);
    plot.addEventListener('keydown', function (event) {
      var last = data.rows.length - 1;
      var next = { ArrowLeft: at < 0 ? last : at - 1, ArrowRight: at < 0 ? 0 : at + 1, Home: 0, End: last }[event.key];
      if (event.key === 'Escape') { hide(); return; }
      if (next === undefined) { return; }
      event.preventDefault();
      show(Math.max(0, Math.min(last, next)));
    });
  }); }
  readouts(document);

  // One more project on the charts, or one less, without leaving the page.
  // The address is the state, so the link that is copied shows the same.
  function swap(url, push) {
    var old = document.getElementById('graficos');
    var pressed = old.querySelector('[data-range][aria-pressed="true"]');
    var range = pressed && pressed.getAttribute('data-range');
    old.classList.add('busy');
    old.setAttribute('aria-busy', 'true');
    fetch(url, {headers: {'Accept': 'text/html'}}).then(function (reply) {
      if (!reply.ok) { throw new Error(reply.status); }
      return reply.text();
    }).then(function (text) {
      var next = new DOMParser().parseFromString(text, 'text/html').getElementById('graficos');
      if (!next) { throw new Error('no charts'); }
      old.replaceWith(next);
      ranges(next);
      readouts(next);
      var same = range && next.querySelector('[data-range="' + range + '"]');
      if (same) { same.click(); }
      if (push) { history.pushState({swap: true}, '', url); }
      var field = push && next.querySelector('.versus [data-names]');
      if (field && window.matchMedia('(hover: hover)').matches) { field.focus({preventScroll: true}); }
    }).catch(function () { window.location.href = url; });
  }
  if (document.getElementById('comparar') && window.DOMParser) {
    document.addEventListener('click', function (event) {
      var link = event.target.closest('a[data-swap]');
      if (!link || event.metaKey || event.ctrlKey || event.shiftKey || event.button) { return; }
      event.preventDefault();
      swap(link.href, true);
    });
    document.addEventListener('submit', function (event) {
      var form = event.target;
      if (!form.matches('form[data-swap]')) { return; }
      event.preventDefault();
      swap(form.getAttribute('action') + '?' + new URLSearchParams(new FormData(form)).toString().replace(/%2F/gi, '/'), true);
    });
    // Choosing a name of the list is enough: no second click.
    document.addEventListener('input', function (event) {
      var field = event.target;
      if (!field.matches('[data-pick]') || (event.inputType && event.inputType !== 'insertReplacementText')) { return; }
      var known = Array.prototype.some.call(field.list.options, function (one) { return one.value === field.value; });
      if (known) { field.form.requestSubmit(); }
    });
    window.addEventListener('popstate', function () {
      if (!window.location.hash) { swap(window.location.href, false); }
    });
  }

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
    "tirar print da tela",
    "transcrever áudio de reuniões",
    "remover o fundo de uma foto",
    "controlar minhas finanças",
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


def _field(item: Any, key: str) -> str:
    """One optional field of a repository or of a scored candidate."""
    if isinstance(item, Mapping):
        return str(item.get(key) or "")
    return str(getattr(item, key, "") or "")


def _license_text(spdx: object) -> str:
    """The license in words. NOASSERTION is GitHub saying it did not recognize it."""
    if not spdx:
        return t("sem licença declarada")
    return t("licença fora do padrão") if spdx == "NOASSERTION" else str(spdx)


def _catalog_badges(item: Any) -> str:
    """The discreet provenance of a repository catalogued from a bookmark.

    It says where the project came from and nothing about its health: that is
    measured on GitHub, and only one badge of the card says it.

    Empty when the repository has none of these fields, so the cards of
    the original catalog stay as they were.
    """
    parts: list[str] = []
    if _field(item, "origem") == "bookmark-x":
        parts.append(
            f'<span class="badge badge--origin">{_escape(t("Bookmark X"))}</span>'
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


def og_repo_url(base_url: str, full_name: str) -> str:
    """The picture of one project."""
    return f'{base_url.rstrip("/")}/og/repo/{quote(full_name)}.png?lang={"en" if is_english() else "pt"}' if base_url else ""


def og_compare_url(base_url: str, names: Sequence[str]) -> str:
    """The picture of a comparison."""
    path = compare_path(names).partition("?")[2]
    return f'{base_url.rstrip("/")}/og/compare.png?{path}&lang={"en" if is_english() else "pt"}' if base_url else ""


# The mark of the directory: two circles that overlap, the sign of a fusion.
MARK = (
    '<svg viewBox="0 0 32 32" aria-hidden="true"><defs><linearGradient id="m" x1="0" y1="0" x2="1" y2="1">'
    '<stop stop-color="#4c6ef5"/><stop offset="1" stop-color="#7048e8"/></linearGradient></defs>'
    '<rect width="32" height="32" rx="9" fill="url(#m)"/>'
    '<g fill="none" stroke="#fff" stroke-width="2.6"><circle cx="12.6" cy="16" r="5.6"/><circle cx="19.4" cy="16" r="5.6"/></g></svg>'
)

GITHUB_URL = "https://github.com/carl0sfelipe/repository.best"

_SHORTCODE_RE = re.compile(r":[a-z0-9_+-]+:")
_DASH_RE = re.compile(r"\s*\u2014\s*|\s+\u2013\s+")
# Letters and signs stay; pictures and what only changes a picture go.
_KEPT_SIGNS = "©®™°"


def plain_text(words: object) -> str:
    """The words of a project without the pictures, the emoji codes and the
    long dashes people put in a description on GitHub."""
    text = _DASH_RE.sub(", ", _SHORTCODE_RE.sub(" ", str(words or "")))
    text = "".join(
        char for char in text
        if char in _KEPT_SIGNS or not (
            unicodedata.category(char) in ("So", "Sk", "Cf", "Co", "Cs") and ord(char) > 127 or "\ufe00" <= char <= "\ufe0f"))
    return " ".join(text.split()).lstrip(",.;: ")


def json_ld(data: Mapping[str, Any]) -> str:
    """Structured data for the search engines, safe inside a script."""
    text = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    return f'<script type="application/ld+json">{text}</script>'


def _about(item: Any, limit: int = 170) -> str:
    """What the project is, in one line and in the language of the reader
    when the catalog has it. The emoji codes of GitHub are not text."""
    words = _field(item, "summary_en") or _field(item, "description")
    if not is_english():
        words = _field(item, "summary_pt") or _field(item, "descricao_curta") or words
    words = plain_text(words)
    if len(words) <= limit:
        return words
    # A whole sentence reads better than a longer one cut in the middle.
    sentence = max(words[:limit].rfind(end) for end in (". ", "! ", "? "))
    if sentence >= limit // 3:
        return words[: sentence + 1]
    return words[:limit].rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"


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
    current = "en" if is_english() else "pt"
    address = links[current].replace("://www.", "://", 1)
    if current == visitor_language():
        address = address.removesuffix(f"lang={current}").rstrip("?&")
    # Who else is on the charts does not make another page for a search engine.
    address = re.sub(r"(?<=[?&])with=[^&]*&?", "", address).rstrip("?&")
    alternates += f'<link rel="canonical" href="{_escape(address)}">'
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
        f'{_escape(url)}" data-toast="{t("Link copiado")}">{t("Copiar link")}'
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
    counting = visits.enabled()
    counted = f'<p class="small muted">{t("Contamos as visitas sem cookies e sem guardar o seu IP.")}</p>' if counting else ""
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
            social += (
                f'<meta property="og:image" content="{_escape(og_image)}" />'
                f'<meta name="twitter:image" content="{_escape(og_image)}" />')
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
<link rel="icon" href="/favicon.svg" type="image/svg+xml"><link rel="icon" href="/favicon.png" type="image/png" sizes="96x96"><link rel="apple-touch-icon" href="/favicon.png">
<meta name="theme-color" content="#f3f4f6" media="(prefers-color-scheme: light)"><meta name="theme-color" content="#0d0f14" media="(prefers-color-scheme: dark)">
<link rel="alternate" type="application/rss+xml" title="{t("Mural de buscas sem resposta")}" href="/unanswered.xml">
<style>{STYLE}</style>
</head>
<body>
<a class="skip" href="#conteudo">{t("Pular para o conteúdo")}</a>
<header class="top">
<div class="shell">
<a class="brand" href="/">{MARK}<span>repository.best</span></a>
<nav class="top-nav">
<a href="/agents">{t("Agentes")}</a>
<a href="/fusions">{t("Fusões")}</a>
<a href="/pre-fusions">{t("Pré-fusões")}</a>
<a href="/pieces">{t("Peças")}</a>
<a href="/alternatives">{t("Alternativas")}</a>
<a href="/compare">{t("Comparar")}</a>
<a href="/unanswered">{t("Mural")}</a>
<a class="wide" href="{GITHUB_URL}">GitHub</a>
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
<p>{t("repository.best: projetos open source para usar e para fundir, com veredito de três modos.")}</p>
<nav aria-label="{t("Rodapé")}">
<a href="/suggest">{t("Sugerir um projeto")}</a>
<a href="/embed">{t("Widget para o seu site")}</a>
<a href="/unanswered.xml">{t("RSS do mural")}</a>
<a href="/agents">{t("Para agentes de código")}</a>
<a href="{GITHUB_URL}">GitHub</a>
<a href="/docs">API</a>
<a href="/llms.txt">llms.txt</a>
<a href="https://llms.surf" rel="noopener">{t("Feito com a fábrica de software llms.surf")}</a>
</nav>{counted}
</div>
</footer>
<div class="toast" role="status" aria-live="polite"></div>
<script>{SCRIPT}{visits.SCRIPT if counting else ""}</script>
</body>
</html>
"""


def _search_form(value: str = "") -> str:
    """The search box of the pages. It keeps what was asked, to be corrected."""
    return (
        '<form class="search" action="/search" method="get" role="search"><input type="search" name="q" maxlength="300" placeholder="'
        f'{t("ex.: gerar vídeo com IA e postar no YouTube")}" value="{_escape(value)}" aria-label="{t("O que você quer fazer?")}'
        f'" required><button class="btn" type="submit">{t("Buscar")}</button></form>'
    )


def _wall_path(query: object) -> str:
    """The page of a demand, opened from the wall: reading the wall is not
    asking again, so this visit does not count as a new request."""
    return "/search?q=" + quote(str(query), safe="") + "&amp;from=wall"


def render_home(
    categories: Sequence[tuple[str, int]],
    base_url: str = "",
    popular: Sequence[str] = (),
    model: bool = False,
    products: str = "",
    facts: Mapping[str, Any] | None = None,
    fusions: str = "",
    found: Mapping[str, Any] | None = None,
) -> str:
    """The home page: one line to give to the agent, with a real answer beside
    it, three numbers, and the search for who prefers to look alone.

    `found` is the answer of discover_for_project that the example shows.
    """
    from .agents import by_hand, example, prompt_box

    # What people really ask takes the place of our own examples.
    examples = "".join(
        f'<a href="/search?q={quote(query, safe="")}">{_escape(query)}</a>'
        for query in [*popular, *map(t, EXAMPLE_QUERIES)][:4]
    )
    stats = ""
    if facts:
        stats = '<dl class="numbers">' + "".join(
            f"<div><dt>{label}</dt><dd>{_escape(value)}</dd></div>" for label, value in (
                (t("projetos no catálogo"), number(facts["projects"])), (t("produtos pagos com alternativa"), number(facts["products"])),
                (t("última leitura do GitHub"), _date(facts["date"])))) + "</dl>"
    replace = f"""
<section>
<div class="section-head"><h2>{t("O que você quer deixar de pagar?")}</h2><a href="/alternatives">{t("Ver todos os produtos")}</a></div>
{products}
</section>
""" if products else ""
    join = f"""
<section>
<div class="section-head"><h2>{t("Fusões para começar")}</h2><a href="/fusions">{t("Ver todas as fusões")}</a></div>
{fusions}
</section>
""" if fusions else ""
    shelf = "".join(
        f'<a href="/categories/{_escape(name)}">{_escape(category_label(name))} <span class="n">{_escape(count)}</span></a>'
        for name, count in categories)
    demo = example(found) if found else ""

    body = f"""
<section class="hero{" hero--split" if demo else ""}">
<div>
<h1>{t("Seu agente acha o projeto open source certo enquanto você constrói.")}</h1>
<p class="lead">{t("Ele sugere 2 ou 3, com adoção, ritmo e licença medidos no GitHub. Você só escolhe.")}</p>
{prompt_box(base_url) if base_url else ""}
{by_hand(base_url) if base_url else ""}
</div>
{demo}
</section>
{stats}
<section>
<h2>{t("Ou procure você mesmo")}</h2>
{_search_form()}
<div class="examples">{examples}</div>
{f'<p class="small muted">{t("Quando o catálogo não sabe responder, a IA do llms.surf lê o seu pedido, usando um provedor externo.")}</p>' if model else ""}
</section>
{replace}
{join}
<section>
<h2>{t("Categorias")}</h2>
<div class="examples shelf">{shelf}</div>
</section>
"""
    data = {
        "@context": "https://schema.org", "@type": "WebSite", "name": "repository.best", "url": base_url,
        "potentialAction": {
            "@type": "SearchAction", "target": base_url + "/search?q={search_term_string}",
            "query-input": "required name=search_term_string"},
    }
    return _layout(
        t("repository.best: o raio-X de projetos open source para agentes de código"),
        body + (json_ld(data) if base_url else ""),
        description=(
            t("Saúde, ritmo e licença de projetos open source, medidos no GitHub, para o seu agente de código consultar por MCP antes de escolher. E uma página limpa para você comparar.")
        ),
        og_url=base_url or "",
        og_image=og_image_url(base_url),
    )


def _setting(name: str) -> str:
    """An address the owner set, or nothing. Only a web address is one."""
    url = os.environ.get(name, "").strip()
    return url if url.startswith("https://") else ""


def hire_url() -> str:
    """Where to ask for a private implementation: a page, a calendar or a
    contact the owner set, and llms.surf when nothing was set. A value that is
    not an address ("off") takes the offers away."""
    return _setting("RB_CONTACT_URL") if os.environ.get("RB_CONTACT_URL", "").strip() else "https://llms.surf"


def hire_note(question: str = "") -> str:
    """The discreet offer of the pages where something has to be built."""
    url = hire_url()
    if not url:
        return ""
    return (f'<p class="small muted hire">{question or t("Quer isto funcionando na sua empresa?")} '
            f'<a href="{_escape(url)}" rel="noopener" target="_blank">{t("Peça uma implementação privada via llms.surf")}</a></p>')


HOSTS = (("Hetzner", "RB_DEPLOY_HETZNER_URL"), ("Railway", "RB_DEPLOY_RAILWAY_URL"), ("DigitalOcean", "RB_DEPLOY_DIGITALOCEAN_URL"))


def deploy_note(repo: Mapping[str, Any]) -> str:
    """Where to rent a server for a project that runs on one, when the owner
    set the links. The page says that they pay us."""
    hosted = "container" in (repo.get("joins") or ()) or any(
        str(topic).replace("-", "") == "selfhosted" for topic in repo.get("topics") or ())
    links = [f'<a href="{_escape(_setting(name))}" rel="sponsored noopener" target="_blank">{host}</a>'
             for host, name in HOSTS if _setting(name)] if hosted else []
    return f'<p class="small muted">{t("Rodar no seu servidor (links de afiliado):")} {" · ".join(links)}</p>' if links else ""


# Products that are open source themselves. Who competes with one of them is
# an alternative to its paid cloud, and does not free anybody of closed code.
# By hand: "Conductor" and "Dash" are also the names of other products.
OPEN_PRODUCTS = {
    "Supermemory": "supermemoryai/supermemory", "Mem0": "mem0ai/mem0", "Supabase": "supabase/supabase",
    "Firecrawl": "firecrawl/firecrawl", "Portainer": "portainer/portainer", "Excalidraw+": "excalidraw/excalidraw",
}


def replaces_text(product: str) -> str:
    """What a project replaces, as the text of its badge."""
    if product in OPEN_PRODUCTS:
        return t("alternativa à nuvem do {product}", product=product)
    return t("substitui {saas_replaced}", saas_replaced=product)


# How another program uses a project: the slugs of `joins` in the notes.
JOIN_LABELS = {
    "python": "pacote Python", "javascript": "pacote JavaScript ou TypeScript", "native": "biblioteca em C, C++, Rust ou Go",
    "jvm": "biblioteca em Java ou Kotlin", "swift": "biblioteca em Swift ou Objective-C", "dotnet": "biblioteca em .NET",
    "php-ruby": "biblioteca em PHP, Ruby ou Elixir", "dart": "biblioteca em Dart", "http-api": "API HTTP", "cli": "linha de comando",
    "webhook": "webhook", "plugin": "aceita plugins", "mcp": "MCP", "embed": "componente para página", "files": "arquivos em formato aberto",
    "weights": "modelo treinado para baixar", "database": "conexão de banco ou fila", "container": "contêiner pronto",
}


@lru_cache(maxsize=1)
def _terms() -> dict[str, str]:
    """The words of takes and gives in Portuguese, from bin/translate-terms.py."""
    path = Path(__file__).resolve().parents[2] / "data" / "i18n" / "terms-pt.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _joins(repo: Mapping[str, Any]) -> str:
    """How the project connects to others: what a fusion is made of."""
    rows = []
    for title, key in ((t("Recebe"), "takes"), (t("Entrega"), "gives")):
        words = [str(word) for word in repo.get(key) or ()]
        if words:
            # The vocabulary of the catalog is English. A word without a
            # translation stays as it is.
            shown = words if is_english() else [_terms().get(word, word) for word in words]
            rows.append(f'<dt>{title}</dt><dd>{_escape(", ".join(shown))}</dd>')
    ways = [t(JOIN_LABELS[slug]) for slug in repo.get("joins") or () if slug in JOIN_LABELS]
    if ways:
        rows.append(f'<dt>{t("Conecta por")}</dt><dd>{_escape(", ".join(ways))}</dd>')
    return "".join(rows)


def _language_badge(item: Any) -> str:
    """The main language of the project, as GitHub counts it."""
    language = _field(item, "language")
    return f'<span class="badge badge--lang">{_escape(language)}</span>' if language else ""


def _repo_row(item: Any, summary: Mapping[str, Any] | None = None, compare: bool = True) -> str:
    """One project of a list: what it is, what it replaces, and is it alive."""
    full_name = _field(item, "full_name")
    stars = item.get("stars") if isinstance(item, Mapping) else getattr(item, "stars", 0)
    license_spdx = item.get("license_spdx") if isinstance(item, Mapping) else getattr(item, "license_spdx", None)
    badges = [_category_badge(_field(item, "category")), _catalog_badges(item)]
    replaced = _field(item, "saas_replaced")
    if replaced:
        badges.append(f'<span class="badge">{_escape(replaces_text(replaced))}</span>')
    else:
        badges.append(f'<span class="badge badge--piece">{t("peça")}</span>')
    badges.append(_language_badge(item))
    badges.append(f'<span class="badge">{t("{stars} estrelas", stars=_escape(_thousands(stars or 0)))}</span>')
    badges.append(f'<span class="badge">{_escape(_license_text(license_spdx))}</span>')
    if summary:
        state = str(summary.get("state") or "")
        if state:
            badges.append(f'<span class="badge badge--state" data-state="{_escape(state)}">{_escape(t(state))}</span>')
        if summary.get("commits_per_year"):
            badges.append(f'<span class="badge">{t("{commits_per_year} commits/ano", commits_per_year=_escape(summary["commits_per_year"]))}</span>')
        if summary.get("contributors"):
            badges.append(f'<span class="badge">{t("{contributors} contribuidores", contributors=_escape(summary["contributors"]))}</span>')
    badges += [f'<span class="badge">{_escape(need)}</span>' for need in hardware.badges(full_name)]
    about = _about(item)
    # One project alone has nothing to be compared with.
    check = (
        f'<label class="compare-check" title="{t("marque para comparar")}">'
        f'<input type="checkbox" data-compare="{_escape(full_name)}" aria-label="{t("Comparar {name}", name=_escape(full_name))}"></label>'
    ) if compare else ""
    return (
        f'<div class="cand">{check}'
        f'<div><a class="name" href="{_repo_path(full_name)}">{_escape(full_name)}</a>'
        + (f'<p class="about">{_escape(about)}</p>' if about else "")
        + f'<div class="meta">{"".join(badges)}</div></div></div>'
    )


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
            f'<span class="mark">{"✓" if present else "✕"}</span>'
            f'<span class="what">{_escape(item.get("label"))}</span></li>'
        )
    return f'<ul class="checklist">{"".join(items)}</ul>'


def _chart_set(blocks: Sequence[Mapping[str, Any]]) -> str:
    """The charts of the panel, with the switcher that chooses one.

    One metric at a time, with room for two lines. The switcher is a row
    of buttons with a small script; without JavaScript every chart stays
    on the page, stacked.
    """
    if not blocks:
        return ""
    chips = []
    panels = []
    for index, chart in enumerate(blocks):
        chart_id = str(chart.get("id") or f"c{index}")
        chips.append(
            f'<button type="button" class="chip" data-chart="{_escape(chart_id)}" '
            f'aria-pressed="{"true" if index == 0 else "false"}">'
            f'{_escape(chart.get("chip") or chart.get("title") or "")}</button>'
        )
        insight = str(chart.get("insight") or "")
        panels.append(
            f'<div class="chart" data-chart-panel="{_escape(chart_id)}">'
            f"<h3>{_escape(chart.get('title') or '')}</h3>"
            f'<p class="cap">{_escape(chart.get("caption") or "")}</p>'
            f"{chart.get('svg') or ''}"
            + (f'<p class="insight">{_escape(insight)}</p>' if insight else "")
            + "</div>"
        )
    return (
        '<div class="charts chartset" data-chartset>'
        f'<div class="chips">{"".join(chips)}</div>'
        f'{"".join(panels)}'
        "</div>"
    )


def _details_note(*parts: str) -> str:
    """How a chart was measured, for who wants to check it."""
    text = " ".join(part for part in parts if part)
    if not text:
        return ""
    return (
        f'<details class="tc-table"><summary>{t("Como é medido")}</summary>'
        f'<p class="cap">{_escape(text)}</p></details>'
    )


def _tile(chart_id: str, title: str, insight: str, body: str, note: str = "", wide: bool = False) -> str:
    """One block of the dashboard: the title, what the numbers say, the chart."""
    return (
        f'<article class="tile{" tile--wide" if wide else ""}" id="{chart_id}">'
        f"<h3>{_escape(title)}</h3>"
        + (f'<p class="insight">{_escape(insight)}</p>' if insight else "")
        + f"{body}{note}</article>"
    )


def _headline_cards(cards: Sequence[Mapping[str, Any]]) -> str:
    """The four questions of who is about to adopt the project."""
    html = []
    for card in cards:
        delta = card.get("delta") or ""
        shape = ""
        if card.get("spark"):
            shape = charts.sparkline(card["spark"])
        elif card.get("share") is not None:
            shape = charts.meter(float(card["share"]), str(card.get("tone") or "accent"))
        html.append(
            f'<a class="ask" href="#{_escape(card["target"])}">'
            f'<span class="q">{_escape(card["question"])}</span>'
            f'<span class="v">{_escape(card["value"])}'
            + (
                f'<small class="delta {_escape(card.get("delta_tone") or "flat")}">{_escape(delta)}</small>'
                if delta else ""
            )
            + f'</span>{shape}<span class="d">{_escape(card["detail"])}</span></a>'
        )
    return f'<div class="asks">{"".join(html)}</div>'


def _stars_tile(panel: Mapping[str, Any]) -> str:
    """The stars: the total and the new ones, over a range the reader picks."""
    curve = panel.get("stars_curve") or {}
    weekly = panel.get("stars_weekly") or {}
    points = curve.get("points") or []
    title = t("Curva de estrelas")
    note = _details_note(str(curve.get("note") or ""))
    if len(points) < 2:
        body = (
            '<p class="muted small">'
            f'{t("Estrelas agora: {stars}.", stars=_thousands(panel.get("stars") or 0))}</p>'
        )
        return _tile("estrelas", title, "", body, note, wide=True)
    if not curve.get("measured"):
        body = charts.time_chart(
            [{"name": t("Estrelas"), "points": [(p["at"], p["stars"]) for p in points]}],
            label=title, period="day", from_zero=False,
        )
        return _tile(
            "estrelas", title, str((panel.get("insights") or {}).get("stars") or ""),
            body, note, wide=True,
        )

    weeks = [(str(p["at"]), int(p["added"])) for p in points]
    total = [(str(p["at"]), int(p["stars"])) for p in points]
    # A range longer than the project is the whole project, and it says so.
    ranges = [
        (key, name, size)
        for key, name, size in (("1a", t("1 ano"), 52), ("3a", t("3 anos"), 156))
        if len(points) > size * 1.15
    ]
    ranges.append(("tudo", t("Desde o início"), len(points)))
    start = ranges[-1][0]
    views = []
    for key, name, size in ranges:
        # A bar has to be wide enough to be seen: weeks, then months, then years.
        period = "week" if size <= 60 else "month" if size <= 270 else "year"
        gained = weeks[-size:] if period == "week" else charts.added_up(weeks[-size:], period)
        if period == "month" and size < len(weeks):
            # The first month of a cut range is a piece of a month.
            gained = gained[1:]
        gained_title = {
            "week": t("Estrelas por semana"),
            "month": t("Estrelas novas por mês"),
            "year": t("Estrelas novas por ano"),
        }[period]
        shown = total[-size:]
        views.append(
            f'<div data-view="{key}"{"" if key == start else " data-off"}>'
            f'<div class="pair"><section><h4>{t("Total de estrelas")}</h4>'
            + charts.time_chart(
                [{"name": t("Estrelas"), "points": shown}],
                label=f'{t("Total de estrelas")}, {name}', from_zero=size == len(points),
            )
            + f'</section><section><h4>{gained_title}</h4>'
            + charts.time_chart(
                [{"name": t("Estrelas novas"), "points": gained}],
                label=f'{t("Estrelas novas")}, {name}', kind="bar",
                period=period, running=True,
            )
            + "</section></div></div>"
        )
    buttons = "".join(
        f'<button type="button" data-range="{key}" aria-pressed="{"true" if key == start else "false"}">'
        f"{_escape(name)}</button>"
        for key, name, _ in ranges
    )
    switch = (
        f'<div class="ranges" role="group" aria-label="{t("Período")}">{buttons}</div>'
        if len(ranges) > 1 else ""
    )
    body = f'<div data-ranges>{switch}{"".join(views)}</div>'
    return _tile("estrelas", title, str(weekly.get("insight") or ""), body, _details_note(
        str(weekly.get("curve_insight") or ""), str(curve.get("note") or ""),
    ), wide=True)


def _scorecard_list(checks: Sequence[Mapping[str, Any]]) -> str:
    """The checks of the OpenSSF: the weak ones first, the perfect ones folded.

    A `-1` means the check could not run. It is not a zero, and it has no bar.
    """
    weak, strong, unknown = [], [], []
    for check in checks:
        score = int(check.get("score") or 0)
        name = _escape(check.get("name"))
        if check.get("unknown"):
            unknown.append(name)
            continue
        if score >= 10:
            strong.append(name)
            continue
        tone = "danger" if score < 4 else "warn" if score < 7 else "ok"
        weak.append(
            f'<li><span class="what">{name}</span>{charts.meter(score * 10, tone)}'
            f'<b>{score}<small>/10</small></b>'
            f'<span class="why" lang="en">{_escape(check.get("reason"))}</span></li>'
        )
    out = f'<ul class="checks">{"".join(weak)}</ul>' if weak else ""
    if strong:
        out += f'<p class="checks-rest"><b>{t("Nota 10 em:")}</b> {", ".join(strong)}.</p>'
    if unknown:
        out += f'<p class="checks-rest"><b>{t("O OpenSSF não conseguiu avaliar:")}</b> {", ".join(unknown)}.</p>'
    return out


def render_maturity(panel: Mapping[str, Any], bar: str = "", compared: str = "") -> str:
    """The maturity panel: the numbers that answer "is this project ready?".

    It reads from the top down: the state of the project, four questions with
    their answers, and then the charts that prove them. The panel receives
    plain data; the rules are in `rb.maturity`.

    The stars come first: they are what a person recognizes. `bar` chooses who
    else is on the charts, and `compared` takes the place of the charts of one.
    """
    if compared:
        return f'<section class="maturity" id="graficos">{bar}{compared}</section>'
    state = panel.get("state") or {}
    insights = panel.get("insights") or {}
    activity = panel.get("activity") or {}
    # The newest month comes first in the record; a chart runs the other way.
    merged = list(reversed(panel.get("merged") or []))
    tiles = []

    weeks = list(activity.get("weeks") or [])
    if weeks:
        tiles.append(_tile(
            "ritmo", t("Commits por semana"), insights.get("activity", ""),
            charts.time_chart(
                [{"name": "Commits", "points": list(zip(activity["starts"], weeks))}],
                label=t("Commits por semana"), kind="bar", highlight=4, running=True,
            ),
            _details_note(
                t("As {weeks} últimas semanas. As quatro últimas semanas completas estão em destaque: são elas que a página compara com as quatro anteriores. A semana em andamento fica fora da conta.", weeks=len(weeks))
            ),
        ))

    if merged:
        tiles.append(_tile(
            "prs", t("Pull requests mesclados por mês"), insights.get("merged", ""),
            charts.time_chart(
                [{"name": t("PRs mesclados"), "points": [(m["month"], m["count"]) for m in merged]}],
                label=t("Pull requests mesclados por mês"), kind="bar", period="month",
                running=bool(merged[-1].get("partial")),
            ) if any(m["count"] for m in merged) else "",
            _details_note(
                t("O que a API de busca do GitHub conta como mesclado, mês a mês. O mês em andamento aparece mais claro: ele ainda não acabou.")
            ),
        ))

    closed = [m for m in merged if not m.get("partial")]
    if len([m for m in closed if m.get("median") is not None]) >= 2:
        sampled = [m for m in closed if m.get("sampled") and m.get("median") is not None]
        sample_note = ""
        if sampled:
            page_size = _thousands(panel.get("search_page") or 100)
            sample_note = t("Nos meses fechados com mais de {page_size} PRs mesclados ({months} {deles}), a mediana foi medida numa amostra: a API de busca devolve no máximo {page_size2} pull requests por consulta, e o diretório mede os {page_size3} criados mais recentemente dentro do mês.", page_size=page_size, months=_thousands(len(sampled)), deles=t("dele") if len(sampled) == 1 else t("deles"), page_size2=page_size, page_size3=page_size)
        # A median of days in hours is a number nobody reads.
        in_days = max(float(m["median"] or 0) for m in closed) >= 72
        scale = 24.0 if in_days else 1.0
        suffix = " d" if in_days else " h"
        tiles.append(_tile(
            "merge", t("Tempo até o merge"), insights.get("merge_time", ""),
            charts.time_chart(
                [{"name": t("Mediana"), "points": [
                    (m["month"], None if m.get("median") is None else float(m["median"]) / scale)
                    for m in closed
                ]}],
                label=t("Tempo mediano até o merge, por mês"), period="month",
                unit=lambda value: f"{_decimal(value)}{suffix}", axis_unit=suffix,
                notes={
                    m["month"]: t("medida numa amostra de {sample_size} PRs", sample_size=_thousands(m["sample"]))
                    for m in sampled
                },
            ),
            _details_note(
                t("A mediana do tempo entre abrir e mesclar um pull request, mês a mês. O mês em andamento fica de fora: só tem os PRs já mesclados, que são os rápidos."),
                sample_note,
            ),
        ))

    people = []
    concentration = panel.get("concentration") or {}
    if concentration:
        people.append(
            f'<div id="concentracao"><div class="split"><span><b>{_escape(concentration["share_label"])}%</b> '
            f'{_escape(concentration["top_contributor"])}</span><span class="muted">'
            f'{t("os outros: {others_label}%", others_label=_escape(concentration["others_label"]))}</span></div>'
            f'{charts.meter(float(concentration["share"]))}'
            f'<p class="insight">{_escape(insights.get("concentration", ""))}</p></div>'
        )
    backlog = panel.get("backlog") or {}
    if backlog:
        top = max(float(backlog["open"]), float(backlog["per_month"]))
        people.append(
            f'<div id="fila"><div class="split"><span><b>{_escape(backlog["open_label"])}</b> '
            f'{t("PRs abertos hoje")}</span></div>{charts.meter(float(backlog["open"]) / top * 100, "warn")}'
            f'<div class="split"><span><b>{_escape(backlog["per_month_label"])}</b> '
            f'{t("mesclados por mês")}</span></div>{charts.meter(float(backlog["per_month"]) / top * 100)}'
            f'<p class="insight">{_escape(insights.get("backlog", ""))}</p></div>'
        )
    if people:
        tiles.append(_tile("pessoas", t("Quem segura o projeto"), "", f'<div class="stack">{"".join(people)}</div>'))

    governance = panel.get("governance") or {}
    checks = governance.get("checks") or []
    missing = str(governance.get("missing") or "")
    caption = t("As verificações do OpenSSF Scorecard, a varredura semanal que mede a higiene do repositório: proteção do branch, revisão de código, releases assinadas, dependências fixadas.")
    if checks:
        if governance.get("date_label"):
            caption += f' {t("Resultado de {date_label}.", date_label=governance["date_label"])}'
        tiles.append(_tile(
            "governanca", t("Governança e segurança"), str(governance.get("insight") or ""),
            _scorecard_list(checks), _details_note(caption),
        ))
    elif missing:
        # The scan did not reach this repository: the page says so, instead
        # of hiding the block. No number, and no zero.
        tiles.append(_tile(
            "governanca", t("Governança e segurança"), "",
            f'<p class="muted small">{_escape(missing[:1].upper() + missing[1:])}.</p>',
            _details_note(caption),
        ))

    files = governance.get("files") or []
    if files:
        detail = []
        if governance.get("health") is not None:
            detail.append(t("O GitHub dá {health}% de saúde a este projeto.", health=governance["health"]))
        if governance.get("license"):
            detail.append(t("Licença: {license}.", license=governance["license"]))
        if governance.get("rulesets"):
            detail.append(
                t("{rulesets_active} de {rulesets} regras de proteção ativas.", rulesets_active=governance["rulesets_active"], rulesets=governance["rulesets"])
            )
        tiles.append(_tile(
            "comunidade", t("A saúde do projeto"), " ".join(detail), _community_list(files),
            _details_note(t("Os arquivos que o projeto mantém e as regras que ele mesmo criou para proteger o branch principal. É a pergunta de quem quer contribuir: aqui se acha como entrar?")),
        ))

    facts = "".join(
        f'<div><dt>{_escape(fact.get("label"))}</dt><dd>{_escape(fact.get("value"))}</dd></div>'
        for fact in panel.get("facts") or []
    )
    signals = "".join(
        f'<tr><th scope="row">{_escape(signal.get("label"))}</th><td><b>{_escape(signal.get("value"))}</b></td>'
        f'<td>{_escape(signal.get("detail"))}</td><td><code>{_escape(signal.get("source"))}</code></td></tr>'
        for signal in panel.get("signals") or []
    )
    return f"""
<section class="maturity" id="graficos">
{bar}
{_stars_tile(panel)}
<div class="panel-head">
<h2>{t("Maturidade do projeto")}</h2>
<span class="state-pill" data-state="{_escape(state.get("label"))}">{_escape(t(str(state.get("label") or "")))}</span>
</div>
<p class="muted">{_escape(state.get("detail"))}</p>
{_headline_cards(panel.get("headline") or [])}
<dl class="facts">{facts}</dl>
<div class="tiles">{"".join(tiles)}</div>
<details class="sources"><summary>{t("De onde vem cada número")}</summary>
<div class="table-wrap"><table><thead><tr><th scope="col">{t("Métrica")}</th><th scope="col">{t("Valor")}</th><th scope="col">{t("O que ele compara")}</th><th scope="col">{t("Fonte")}</th></tr></thead><tbody>{signals}</tbody></table></div>
</details>
<p class="panel-note">
{t("Fonte: API do GitHub, coletada em {collected_label}. Todo número acima é o que a API respondeu; o que ela não respondeu não aparece.", collected_label=_escape(panel.get("collected_label")))}
</p>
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
    into an address, the text is shown as it came, the widget does not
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
        f'{t("O probe do bestmodel detecta a máquina, roda o modelo e assina o que mediu: o número que entra no pool é o número que ele leu.")}'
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
        '<form class="rig-form" method="get" action="' + _escape(path) + f'#modelo-local"><p class="rig-q">{t("Qual é a sua máquina?")}'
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
        '<section id="modelo-local" class="widget-section token-layer"><h2 class="widget-title">'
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
    related: Sequence[Mapping[str, Any]] = (),
    product_path: str = "",
    fusions: str = "",
    bar: str = "",
    compared: str = "",
    compared_with: Sequence[str] = (),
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
    license_text = _license_text(license_spdx)
    html_url = repo.get("html_url") or ""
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
        # The stars are the ones of the catalog, which keeps the newest
        # reading: every page shows the same number.
        if panel.get("pushed_at"):
            pushed_raw = str(panel.get("pushed_at"))
            pushed_text = str(panel.get("pushed_label") or _date(pushed_raw))

    extra_rows = []
    if _field(repo, "origem") == "bookmark-x":
        extra_rows.append(
            f"<dt>{_escape(t('Origem'))}</dt><dd>{_escape(t('Bookmark X'))}</dd>"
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
    replaced = str(repo.get("saas_replaced") or "")
    replaced_html = f'<a href="{_escape(product_path)}">{_escape(replaced)}</a>' if product_path else _escape(replaced)
    category = str(repo.get("category") or "")
    ficha = (
        '<div class="card"><dl class="meta">'
        + (f'<dt>{t("Alternativa a") if replaced in OPEN_PRODUCTS else t("Substitui")}</dt><dd>{replaced_html}</dd>' if replaced else f'<dt>{t("Tipo")}</dt><dd>{t("Peça para construir produtos")}</dd>')
        + f'{_joins(repo)}'
        f'<dt>{t("Categoria")}</dt><dd><a href="/categories/{_escape(category)}">{_escape(category_label(category))}</a></dd>'
        f'<dt>{t("Último push")}</dt><dd><span title="{_escape(pushed_raw)}">{_escape(pushed_text)}</span></dd>'
        f'<dt>{t("Tópicos")}</dt><dd>{_escape(topics_text) if topics_text else t("sem dado")}</dd>'
        f'{"".join(extra_rows)}</dl></div>'
    )
    topics = repo.get("topics") or ()
    actions = (
        (f'<a class="btn" href="{_escape(html_url)}" rel="noopener">{t("Abrir no GitHub")}</a>' if html_url else "")
        + (f'<a class="btn btn--ghost" href="#comparar">{t("Comparar com outro")}</a>' if bar else
           f'<a class="btn btn--ghost" href="/compare?a={_escape(quote(full_name, safe=""))}">{t("Comparar com outro")}</a>')
    )
    others = ""
    if related:
        others = (
            f'<section><h2>{t("Outras opções")}</h2><div class="cand-list" style="margin-top:.8rem">'
            + "".join(_repo_row(one, compare=not bar and len(related) > 1) for one in related)
            + "</div>"
            + (f'<div class="compare-bar"><span class="small muted">{t("Marque dois projetos para comparar os números deles lado a lado.")}</span>'
               f'<button type="button" class="btn btn--ghost" data-compare-go disabled>{t("Comparar os marcados")}</button></div>'
               if not bar and len(related) > 1 else "")
            + "</section>"
        )

    top = f"<section>{ficha}</section>" + hardware.section(full_name, piece=not replaced)

    panel_html = render_maturity(panel, bar, compared) if panel else ""

    # The section of the local model goes last. The page is about the
    # maturity of the project; the question of the token independence
    # comes after, with the answer for the machine of the reader.
    widget_html = _local_ai_section(widget) if widget else ""

    body = f"""
<section style="margin-bottom:1.5rem">
{title_html}
<p class="lead">{_escape(_about(repo, 400))}</p>
<div class="meta" style="display:flex;gap:.4rem;flex-wrap:wrap;margin-top:.75rem">
{_category_badge(str(repo.get("category") or ""))}
{_catalog_badges(repo)}
<span class="badge">{_escape(replaces_text(replaced)) if replaced else t("peça")}</span>
{_language_badge(repo)}
<span class="badge">{t("{stars_text} estrelas", stars_text=_escape(stars_text))}</span>
<span class="badge">{_escape(license_text)}</span>
</div>
<div class="actions">{actions}</div>
{deploy_note(repo)}{hire_note(t("Quer {project} rodando na sua empresa?", project=_escape(name or full_name)))}
</section>

{panel_html}

{top}

{fusions}

{others}

<section>
<div class="note">
{_share_links(share_url, t("{full_name} no repository.best: a alternativa open source que responde a esta busca.", full_name=full_name) if replaced else t("{full_name} no repository.best: uma peça open source para construir algo novo.", full_name=full_name)) if share_url else ""}
</div>
</section>

{widget_html}
"""
    data = {
        "@context": "https://schema.org", "@type": "SoftwareSourceCode", "name": full_name,
        "description": _about(repo, 400), "codeRepository": html_url, "url": share_url,
        "dateModified": pushed_raw,
    }
    if license_spdx and license_spdx != "NOASSERTION":
        data["license"] = f"https://spdx.org/licenses/{license_spdx}.html"
    project = name or full_name
    title = (t("{project}: alternativa open source ao {product}", project=project, product=replaced)
             if replaced else full_name)
    return _layout(
        f"{title} - repository.best",
        body + (json_ld(data) if base_url else ""),
        description=(t("{project} substitui o {product}.", project=project, product=replaced) + " " if replaced and replaced not in OPEN_PRODUCTS else "") + _about(repo, 200),
        og_url=share_url + ("?" + "&".join(f"with={quote(one, safe='/')}" for one in compared_with) if compared_with and share_url else ""),
        og_image=og_compare_url(base_url, [full_name, *compared_with]) if compared_with else og_repo_url(base_url, full_name),
    )


def _name_input(field: str, label: str, value: str = "") -> str:
    """A field that finds a project by its letters. The script of the page asks
    /api/repos and fills the list; without it, the name typed is enough."""
    return (
        f'<label for="compare-{field}">{label}</label><input id="compare-{field}" name="{field}" value="{_escape(value)}" '
        f'list="names-{field}" data-names placeholder="{t("dono/projeto")}" maxlength="140" autocapitalize="off" '
        f'autocomplete="off" spellcheck="false" required><datalist id="names-{field}"></datalist>'
    )


def _add_field() -> str:
    """The same field, for the bar of the charts."""
    return (
        f'<input name="with" list="names-with" data-names data-pick placeholder="{t("Adicionar projeto")}" aria-label="{t("Adicionar projeto")}" '
        'maxlength="140" autocapitalize="off" autocomplete="off" spellcheck="false" required><datalist id="names-with"></datalist>')


def _compare_picker(name_a: str, name_b: str = "") -> str:
    """The form that chooses the second repository of a comparison."""
    return (
        f'<form class="compare-picker" action="/compare" method="get"><input type="hidden" name="a" value="{_escape(name_a)}">'
        f'{_name_input("b", t("Comparar com"), name_b)}'
        f'<button class="btn" type="submit">{t("Comparar")}</button></form>'
    )


def _license_cells(repos: Sequence[Mapping[str, Any]]) -> str:
    """The license of each project: it is not a number, so nobody leads."""
    return f'<tr><th scope="row">{t("Licença")}</th>' + "".join(
        f'<td>{_escape(_license_text(repo.get("license_spdx")))}</td>' for repo in repos)


def _language_cells(repos: Sequence[Mapping[str, Any]]) -> str:
    """The main language of each project, which nobody leads either."""
    return f'<tr><th scope="row">{t("Linguagem")}</th>' + "".join(
        f'<td>{_escape(repo.get("language") or numbers.missing())}</td>' for repo in repos)


def _hardware_cells(repos: Sequence[Mapping[str, Any]], end: str = "</tr>") -> str:
    """What each one needs to run, in the words of its author. Nobody leads."""
    rows = hardware.cells([str(repo.get("full_name") or "") for repo in repos])
    return "".join(
        f'<tr><th scope="row">{_escape(label)}</th>' + "".join(f"<td>{_escape(value)}</td>" for value in values) + end
        for label, values in rows)


def render_compare_start(
    name_a: str = "",
    name_b: str = "",
    unknown: Sequence[str] = (),
    base_url: str = "",
) -> str:
    """The page that asks which two repositories to compare.

    It is also what the address /compare shows: a comparison without two
    repositories is a question, not an error. `unknown` are the names that
    were asked for and the catalog does not have.
    """
    warning = "".join(
        f'<p class="note" role="alert">{t("O catálogo não tem {name}.", name=_escape(name))} <a href="/suggest">{t("Sugerir um projeto")}</a></p>'
        for name in unknown)
    body = f"""
<section>
<h1>{t("Comparar dois repositórios")}</h1>
<p class="lead">
{t("Escolha dois repositórios do catálogo. A comparação põe lado a lado os mesmos números do painel de maturidade, e as curvas, na mesma escala.")}
</p>
{warning}
<form class="card compare-form" action="/compare" method="get">
{_name_input("a", t("Primeiro repositório"), name_a)}
{_name_input("b", t("Segundo repositório"), name_b)}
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
        og_url=(base_url.rstrip("/") + "/compare") if base_url else "",
        og_image=og_image_url(base_url),
    )


def render_compare(
    repo_a: Mapping[str, Any],
    repo_b: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
    panel_a: Mapping[str, Any],
    panel_b: Mapping[str, Any],
    base_url: str = "",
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
            f'{_escape(_about(repo))}'
            '</p><div class="meta" style="display:flex;gap:.35rem;flex-wrap:wrap;margin-top:.6rem">'
            f'{_category_badge(str(repo.get("category") or ""), only_labeled=True)}'
            f'{_catalog_badges(repo)}{_language_badge(repo)}<span class="badge">'
            f'{t("{stars} estrelas", stars=_thousands(repo.get("stars") or 0))}'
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

    blocks: list[dict[str, Any]] = []

    def compare_chart(
        chart_id: str, title: str, caption: str, points_a: Sequence[Any], points_b: Sequence[Any], **how: Any
    ) -> None:
        """Two projects on the same dates and the same scale."""
        # Only the stretch both have: a project is not behind before it exists.
        first = max(points_a[0][0], points_b[0][0]) if points_a and points_b else None
        points_a = [one for one in points_a if first and one[0] >= first]
        points_b = [one for one in points_b if first and one[0] >= first]
        if len(points_a) < 2 or len(points_b) < 2:
            return
        blocks.append(
            {
                "id": chart_id,
                "chip": title,
                "title": title,
                "caption": caption,
                "svg": charts.time_chart(
                    [{"name": name_a, "points": points_a}, {"name": name_b, "points": points_b}],
                    label=title,
                    **how,
                ),
            }
        )

    def weeks_of(panel: Mapping[str, Any]) -> list[Any]:
        activity = panel.get("activity") or {}
        # The week in progress is a piece of a week.
        return list(zip(activity.get("starts") or [], activity.get("weeks") or []))[:-1]

    def months_of(panel: Mapping[str, Any], key: str) -> list[Any]:
        return [
            (str(item["month"]), item.get(key))
            for item in reversed(panel.get("merged") or [])
            if not item.get("partial")
        ]

    def stars_of(panel: Mapping[str, Any]) -> list[Any]:
        weeks = (panel.get("stars_weekly") or {}).get("weeks") or []
        return [(str(item["week"]), int(item.get("stars") or 0)) for item in weeks][:-1]

    compare_chart(
        "estrelas", t("Estrelas por semana"),
        t("As estrelas de cada semana nos dois projetos, na mesma escala. A fonte é a API de histórico de estrelas do GitHub, a mesma que o star-history.com lê."),
        stars_of(panel_a), stars_of(panel_b),
    )
    compare_chart(
        "commits", t("Commits por semana"),
        t("As últimas semanas completas de cada projeto, na mesma escala."),
        weeks_of(panel_a), weeks_of(panel_b),
    )
    compare_chart(
        "prs", t("Pull requests mesclados por mês"),
        t("Quantos pull requests entraram em cada mês, nos dois projetos, na mesma escala."),
        months_of(panel_a, "count"), months_of(panel_b, "count"), period="month",
    )
    compare_chart(
        "merge", t("Tempo mediano até o merge"),
        t("As horas entre abrir e mesclar um pull request, mês a mês, nos dois projetos. A linha mais baixa é a que responde mais rápido a quem contribui."),
        months_of(panel_a, "median"), months_of(panel_b, "median"), period="month",
        unit=lambda value: f"{_decimal(value)} h", axis_unit=" h",
    )

    swap = (
        '<a class="btn btn--ghost" href="'
        f'{_escape("/compare?a=" + quote(name_b, safe="") + "&b=" + quote(name_a, safe=""))}">'
        f'{t("Trocar de lugar")}</a>'
    )
    picker = _compare_picker(name_a, name_b)
    body = f"""
<section>
<h1>{t("Comparar dois repositórios")}</h1>
<p class="lead">
{t("Os mesmos números dos painéis, lado a lado. A coluna em destaque é a que lidera cada linha, e, nas linhas de tempo, a que é melhor: uma fila curta e um merge rápido valem mais do que um número grande.")}
</p>
<div class="compare-head">
{head_card(repo_a, panel_a)}
{head_card(repo_b, panel_b)}
</div>
<div class="compare-actions">{swap}</div>
{picker}
{_add_to_compare([name_a, name_b])}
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
<tbody>{_license_cells([repo_a, repo_b])}<td class="ratio"></td></tr>{_language_cells([repo_a, repo_b])}<td class="ratio"></td></tr>{_hardware_cells([repo_a, repo_b], '<td class="ratio"></td></tr>')}{"".join(table_rows)}</tbody>
</table>
</div>
<p class="panel-note">
{t("A diferença é a razão entre o maior e o menor. Nas linhas de tempo, o destaque é de quem tem menos: a fila curta e o merge rápido.")}
</p>
</div>
</section>

<section>
<h2>{t("Curvas lado a lado")}</h2>
{_chart_set(blocks)}
</section>
"""
    return _layout(
        t("{name_a} contra {name_b} - repository.best", name_a=name_a, name_b=name_b),
        body,
        description=(
            t("Comparação de maturidade entre {name_a} e {name_b}: números de desenvolvimento e curvas lado a lado.", name_a=name_a, name_b=name_b)
        ),
        og_url=(base_url.rstrip("/") + "/compare?a=" + quote(name_a, safe="") + "&b=" + quote(name_b, safe="")) if base_url else "",
        og_image=og_compare_url(base_url, [name_a, name_b]),
    )


def compare_path(names: Sequence[str]) -> str:
    """The address of the comparison of two to five projects."""
    return "/compare?" + "&".join(f"{key}={quote(name, safe='')}" for key, name in zip("abcde", names))


def _add_to_compare(names: Sequence[str]) -> str:
    """The form that puts one more project in the comparison."""
    if len(names) >= 5:
        return ""
    kept = "".join(f'<input type="hidden" name="{key}" value="{_escape(name)}">' for key, name in zip("abcde", names))
    key = "abcde"[len(names)]
    return (
        f'<form class="compare-picker" action="/compare" method="get">{kept}{_name_input(key, t("Incluir mais um"))}'
        f'<button class="btn btn--ghost" type="submit">{t("Incluir")}</button></form>'
    )


def render_compare_many(
    repos: Sequence[Mapping[str, Any]],
    rows: Sequence[Mapping[str, Any]],
    panels: Sequence[Mapping[str, Any]],
    base_url: str = "",
) -> str:
    """Three to five projects in one table, and on the same charts.

    The same numbers and the same rule of the comparison of two. There is no
    final grade: what matters more is a decision of the reader.
    """
    from .side_by_side import tiles

    names = [str(repo.get("full_name") or "") for repo in repos]
    heads = "".join(
        f'<th scope="col"><a href="{_escape(_repo_path(name))}">{_escape(name.partition("/")[2])}</a>'
        f'<div class="small muted">{_escape(name.partition("/")[0])}</div></th>' for name in names)
    lines = "".join(
        f'<tr><th scope="row">{_escape(row["label"])}</th>'
        + "".join(f'<td class="{"lead" if at in row["leaders"] else ""}">{_escape(cell)}</td>' for at, cell in enumerate(row["cells"]))
        + "</tr>" for row in rows)
    what = "".join(
        f'<li><a href="{_escape(_repo_path(name))}">{_escape(name)}</a>: {_escape(_about(repo))}</li>'
        for name, repo in zip(names, repos))
    chart = f'<section class="maturity"><h2>{t("Curvas lado a lado")}</h2>{tiles(names, panels)}</section>'
    title = t("Comparar {count} projetos", count=len(names))
    body = f"""
<section>
<h1>{title}</h1>
<p class="lead">{t("Os mesmos números dos painéis, lado a lado. Em destaque, quem lidera cada linha. Não há nota final: o que pesa mais é escolha sua.")}</p>
<ul>{what}</ul>
{_add_to_compare(names)}
</section>
<section>
<div class="card">
<h2>{t("Número a número")}</h2>
<div class="table-wrap">
<table class="compare-table compare-many">
<thead><tr><th scope="col">{t("Métrica")}</th>{heads}</tr></thead>
<tbody>{_license_cells(repos)}</tr>{_language_cells(repos)}</tr>{_hardware_cells(repos)}{lines}</tbody>
</table>
</div>
<p class="panel-note">{t("n/d quer dizer que o número não existe ou não foi medido, por exemplo quando o projeto não recebe pull requests.")}</p>
</div>
</section>
{chart}
"""
    return _layout(
        f"{title} - repository.best", body,
        description=t("Comparação de maturidade entre {names}.", names=", ".join(names)),
        og_url=base_url.rstrip("/") + compare_path(names) if base_url else "",
        og_image=og_compare_url(base_url, names),
    )


def render_error(title: str, message: str, base_url: str = "", og_url: str = "", og_image: str = "") -> str:
    """An error page, with the title and the reason of the failure."""
    body = f"""
<section>
<div class="card" style="text-align:center;padding:2.5rem 1.25rem">
<h1 style="margin-bottom:.5rem">{_escape(title)}</h1>
<p class="lead" style="margin:0 auto 1.5rem">{_escape(message)}</p>
<div style="display:grid;justify-items:stretch;max-width:44rem;margin:0 auto 1.2rem">{_search_form()}</div>
<p style="margin:0"><a href="/">{t("Voltar para a página inicial")}</a></p>
</div>
</section>
"""
    return _layout(f"{title} - repository.best", body, description=message, og_url=og_url, og_image=og_image)


def _vote(entry: Mapping[str, Any]) -> str:
    """The button of who needs the same thing. It is a form, so it works
    without the script too."""
    votes = int(entry.get("votes") or 0)
    return (
        f'<form class="vote" method="post" action="/unanswered/{int(entry.get("id") or 0)}/upvote" data-vote="{int(entry.get("id") or 0)}">'
        f'<button class="btn btn--ghost btn--sm" type="submit" data-voted="{t("Voto contado")}">{t("Eu também preciso")}'
        f'<span class="n" data-votes>{f"+{votes}" if votes else ""}</span></button></form>')


def _demands(entries: Sequence[Mapping[str, Any]]) -> str:
    """The demands, one on each line, the most repeated first."""
    rows = []
    for entry in entries:
        query = str(entry.get("query") or "")
        count = int(entry.get("occurrences") or 0)
        rows.append(
            f'<div class="card demand"><div><a class="q" href="{_wall_path(query)}">{_escape(query)}</a>'
            f'<div class="when">{t("último pedido em {date}", date=_date(entry.get("last_seen")))}</div></div>'
            f'<span class="count">{t("pedido 1 vez") if count == 1 else t("pedido {count} vezes", count=count)}</span>'
            f'{_vote(entry)}<a class="btn btn--ghost btn--sm" href="{_wall_path(query)}#start">{t("Começar")}</a></div>'
        )
    return f'<div class="demands">{"".join(rows)}</div>'


def render_wall(
    entries: Sequence[Mapping[str, Any]], base_url: str = "", others: Sequence[Mapping[str, Any]] = ()
) -> str:
    """The public wall of searches the catalog did not cover. `others` are the
    demands written in the other language of the site."""
    table = _demands(entries) if entries else f'<p class="muted">{t("Nenhuma busca sem resposta ainda.")}</p>'
    if others:
        table += f'<h2>{t("Pedidos em inglês")}</h2>{_demands(others)}'

    body = f"""
<section>
<h1>{t("Mural de buscas sem resposta")}</h1>
<p class="lead">
{t("O que as pessoas procuraram e o catálogo não tem. O mais pedido fica no topo. Se você sabe fazer, comece por aqui.")}
</p>
{table}
{hire_note(t("Precisa disso rodando em produção?"))}
</section>

<section>
<h2>{t("Espalhe o mural")}</h2>
<div class="note">
<p style="margin:0 0 .75rem">
{t("O mural é público e cresce com o uso. Três caminhos para levar a demanda para mais gente:")}
</p>
{_share_links(base_url + "/unanswered", t("repository.best: o Mural de Buscas sem Resposta")) if base_url else ""}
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
        '/embed/mural?lang='
        f'{"en" if is_english() else "pt"}" width="100%" height="320" style="border:0;border-radius:14px" title="'
        f'{t("Mural de buscas sem resposta")}"></iframe>'
    )
    body = f"""
<section>
<h1>{t("Widget do mural")}</h1>
<p class="lead">
{t("Um iframe e nada mais. Quem embute o mural traz gente para o diretório, e o mural mostra a demanda que essa pessoa não achou. É o começo do ciclo.")}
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
{t("Cada visitante do widget vê a demanda mais pedida. Ao clicar, ele chega na busca, que, se o catálogo não cobrir, registra uma demanda nova. O mural cresce, a demanda mais repetida sobe, e o diretório ganha o que falta.")}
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
