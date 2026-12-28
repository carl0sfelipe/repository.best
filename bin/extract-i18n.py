#!/usr/bin/env python3
"""extract-i18n.py — the visible text of the pages, for the two languages.

The catalog of `src/rb/i18n.py` is keyed by the Portuguese literal, so two
questions have to be answered mechanically instead of by reading the page:

1. **Which phrases still reach the page untranslated?** The answer comes
   from rendering the same pages in the two languages and comparing them.
   A phrase is untranslated when the Portuguese reading of the page has a
   sequence of letters that the English reading does not have: the English
   page is showing the Portuguese words. A phrase that says the same thing
   in both languages ("Widget", "Commits") has the same letters in both
   readings, and it is not a leak.

   The pages are rendered with controlled data — one fake repository, one
   fake wall entry, one neutral query — so the only strings in the reading
   are the strings of the code. The data of the real catalog (names,
   descriptions, topics) is never part of the comparison.

2. **Which phrases have to be in the catalog?** The answer comes from the
   source: every prose literal of a page module is a key of the catalog.

Usage:
    python3 bin/extract-i18n.py --gate        # exit 1 when a phrase leaks
    python3 bin/extract-i18n.py --leaks       # the leaking phrases, one per line
    python3 bin/extract-i18n.py --literals    # the literals that need a key
    python3 bin/extract-i18n.py --json        # the visible strings, as JSON

The limit of the tool is declared: it proves the pages it renders. A page
that needs data this tool does not build (a repository with a collected
maturity panel, a search with a real verdict) is not measured here — the
`--with-panel` flag brings the panel of the cached catalog in.

Nothing here is used at runtime: the tool is a measuring instrument.
"""

from __future__ import annotations

import argparse
import ast
import json
import pathlib
import re
import sys
from html.parser import HTMLParser

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rb import i18n  # noqa: E402
from rb import agents as G  # noqa: E402
from rb import fusions as F  # noqa: E402
from rb import answers as A  # noqa: E402
from rb import templates as T  # noqa: E402
from rb.verdict import Candidate, SearchResult  # noqa: E402

# The data the pages are rendered with. Every value is neutral: the point
# of the tool is to measure the strings of the code, and a data string
# that looks like prose would be measured as if it were one.
FAKE_REPO = {
    "full_name": "acme/widget",
    "category": "observability",
    "saas_replaced": "Datadog",
    "stars": 1234,
    "license_spdx": "MIT",
    "pushed_at": "2026-11-17T21:33:06Z",
    "description": "A tool that watches things.",
    "topics": ("logging", "monitoring"),
}

FAKE_WALL_ENTRY = {
    "query": "crm",
    "occurrences": 3,
    "first_seen": "2026-11-18T10:00:00Z",
    "last_seen": "2026-11-18T10:00:00Z",
}

FAKE_CATEGORIES = (("observability", 3), ("apps", 7))

# The strings the pages are rendered with, apart from the prose of the
# code. They are the data of the fake catalog, and they are in both
# readings in the same words: they are never translated, so they are
# never a leak. The comparison skips them.
DATA_STRINGS = {
    "acme/widget",
    "acme/other",
    "observability",
    "apps",
    "Datadog",
    "MIT",
    "A tool that watches things.",
    "logging",
    "monitoring",
    "crm",
    "logs",
    "http://x",
    "http://x/og.png",
    "http://x/og.png?lang=en",
}

# The strings that are the same in both languages: proper names, data of the
# fake repository and words the two languages share. Each one is listed by
# hand, so a new untranslated phrase is still a leak.
SAME_IN_BOTH = {
    "GitHub",
    "API",
    "claude mcp add --scope user --transport http repository-best http://x/mcp",
    "codex mcp add repository-best --url http://x/mcp",
    '{\n  "mcpServers": {\n    "repository-best": {\n      "url": "http://x/mcp"\n    }\n  }\n}',
    '[mcp_servers.repository-best]\nurl = "http://x/mcp"',
    "Claude Code",
    "claude mcp list",
    "codex mcp list",
    "starter kit",
    "Codex",
    "Cursor",
    "discover_for_project(need, language)",
    "search_repositories(query, limit)",
    "get_repository_health(repo)",
    "compare_repositories(repos)",
    "list_fusions(query)",
    "list_pre_fusions(query)",
    "list_unanswered(limit)",
    "suggest_repository(repository)",
    "repository.best",
    "Widget",
    "llms.txt",
    "X",
    "LinkedIn",
    "WhatsApp",
    "E-mail",
    "acme",
    "widget",
    "acme/widget - repository.best",
    "logging, monitoring",
    "2026-11-17T21:33:06Z",
    "score 0.9",
    "score 0.5",
    "score 0.2",
    "height",
    "loom alternative for screen recording",
}


def _candidate(full_name: str, score: float = 0.5) -> Candidate:
    """A candidate of the catalog, with neutral values."""
    return Candidate(
        full_name=full_name,
        category="observability",
        saas_replaced="Datadog",
        stars=1234,
        license_spdx="MIT",
        pushed_at="2026-11-17T21:33:06Z",
        description="A tool that watches things.",
        topics=("logging",),
        score=score,
        matched_terms=("logs",),
    )


def _searches() -> dict[str, SearchResult]:
    """One search of each verdict, with neutral values."""
    match = SearchResult(
        query="logs",
        verdict="MATCH",
        primary=_candidate("acme/widget", 0.9),
        fusion=None,
        candidates=(_candidate("acme/widget", 0.9),),
        threshold_used=0.42,
    )
    fusion = SearchResult(
        query="logs",
        verdict="FUSION",
        primary=None,
        fusion=(_candidate("acme/widget", 0.5), _candidate("acme/other", 0.5)),
        candidates=(_candidate("acme/widget", 0.5), _candidate("acme/other", 0.5)),
        threshold_used=0.42,
    )
    gap = SearchResult(
        query="crm",
        verdict="GAP",
        primary=None,
        fusion=None,
        candidates=(),
        threshold_used=0.42,
    )
    near = SearchResult(
        query="crm",
        verdict="GAP",
        primary=None,
        fusion=None,
        candidates=(_candidate("acme/widget", 0.2),),
        threshold_used=0.42,
    )
    return {"match": match, "fusion": fusion, "gap": gap, "near": near}


class _Collector(HTMLParser):
    """The visible text of a page: the text nodes and the labels.

    The `content` of a meta tag is only read when the meta tag carries
    text: the viewport and the type of the card are technical values, not
    phrases of the page.
    """

    TEXTUAL_META = {"description", "og:title", "og:description"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.strings: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style"):
            self.skip += 1
        attributes = dict(attrs)
        if tag == "meta":
            key = attributes.get("name") or attributes.get("property") or ""
            if key in self.TEXTUAL_META and attributes.get("content"):
                self.strings.append(attributes["content"])
            return
        for key, value in attrs:
            if value and key in ("title", "placeholder", "aria-label", "alt"):
                self.strings.append(value)

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)

    def handle_data(self, data: str) -> None:
        if self.skip:
            return
        text = data.strip()
        if text:
            self.strings.append(text)


def visible(page: str) -> list[str]:
    """The visible strings of one page."""
    collector = _Collector()
    collector.feed(page)
    return collector.strings


def render_pages(language: str, with_panel: bool = False) -> dict[str, str]:
    """Every page of the site, rendered in one language.

    The panel of the maturity comes from the real cache when `with_panel`
    is true: it is the only page whose text is decided outside the
    templates.
    """
    i18n.set_language(language)
    searches = _searches()
    pages: dict[str, str] = {
        "home": T.render_home(list(FAKE_CATEGORIES), "http://x"),
        "search_match": A.render_search("logs", searches["match"], "http://x"),
        "search_fusion": A.render_search("logs", searches["fusion"], "http://x"),
        "search_gap": A.render_search("crm", searches["gap"], "http://x"),
        "search_near": A.render_search("crm", searches["near"], "http://x"),
        "repo": T.render_repo(dict(FAKE_REPO), None, None, "http://x"),
        "compare_start": T.render_compare_start("acme/widget", "acme/other", ["acme/other"], "http://x"),
        "compare": T.render_compare(dict(FAKE_REPO), dict(FAKE_REPO), [], {}, {}, "http://x"),
        "wall": T.render_wall([dict(FAKE_WALL_ENTRY)], "http://x"),
        "agents": G.render_agents("http://x"),
        "embed_page": T.render_embed_page("http://x"),
        "embed_widget": T.render_embed_widget([dict(FAKE_WALL_ENTRY)], "http://x"),
        "fusions": F.render_fusions(F.load_fusions()[:0], "http://x"),
        "error": T.render_error(i18n.t("Busca sem pergunta"), i18n.t("A busca precisa de uma pergunta: escreva o que você procura.")),
    }
    if with_panel:
        pages.update(_panel_pages())
    return pages


def _panel_pages() -> dict[str, str]:
    """The pages that carry the maturity panel, from the real cache."""
    from rb.maturity import MaturityStore, view_model

    store = MaturityStore()
    pages: dict[str, str] = {}
    for full_name in store.full_names():
        record = store.get(full_name)
        if record is None:
            continue
        panel = view_model(
            record,
            store.star_history(full_name),
            store.star_weeks(full_name),
            store.get_scorecard(full_name),
            store.get_community(full_name),
        )
        repo = dict(FAKE_REPO)
        repo["full_name"] = full_name
        pages[f"panel:{full_name}"] = T.render_repo(repo, panel, None, "http://x")
        break
    return pages


def letters(text: str) -> str:
    """The letters of a phrase, without the numbers and the punctuation.

    The comparison of the two languages cannot be made on the whole
    phrase: the number of the English page is `1,234` and the number of
    the Portuguese page is `1.234`. What both readings have in common is
    the words.
    """
    return "".join(char for char in text if char.isalpha())


def leaks(with_panel: bool = False) -> list[str]:
    """The phrases the English page still shows in Portuguese.

    A phrase is a leak when the English reading carries the same words as
    the Portuguese one: the English page is showing the Portuguese phrase.
    A phrase that says the same thing in both languages ("Widget",
    "Commits") has the same words in both readings, and it is not a leak
    when it went through the catalog.
    """
    portuguese = render_pages("pt", with_panel)
    english = render_pages("en", with_panel)
    english_letters = {
        letters(text)
        for page in english.values()
        for text in visible(page)
        if text not in DATA_STRINGS
    }
    found: list[str] = []
    for name, page in portuguese.items():
        for text in visible(page):
            if text in DATA_STRINGS or text in SAME_IN_BOTH:
                continue
            key = letters(text)
            if not key:
                continue
            if key in english_letters:
                found.append(f"{name}: {text}")
    return found


def fallbacks() -> list[str]:
    """The phrases the catalog did not know, served in Portuguese.

    The catalog is the memory of the module: when a phrase is missing
    from it, the page shows the Portuguese one. The module records it, so
    the gate can see a page that is half translated.
    """
    recorder = getattr(i18n, "fallbacks", None)
    if recorder is None:
        return []
    reset = getattr(i18n, "reset_fallbacks", None)
    if reset is not None:
        reset()
    render_pages("en", False)
    return list(recorder())


def format_problems() -> list[str]:
    """The numbers and the dates that did not follow the language.

    The page of the fake repository carries `1234` stars and a push of
    `2026-11-17`. The Portuguese reading writes `1.234` and `17/11/2026`;
    the English reading writes `1,234` and `Nov 17, 2026`. A reading that
    keeps the format of the other language is a page in the wrong
    language.
    """
    problems: list[str] = []
    portuguese = " ".join(
        text for page in render_pages("pt").values() for text in visible(page)
    )
    english = " ".join(
        text for page in render_pages("en").values() for text in visible(page)
    )
    if "1.234" not in portuguese:
        problems.append("the Portuguese reading does not write the number the Brazilian way")
    if "1.234" in english:
        problems.append("the English reading writes the number the Brazilian way")
    if "1,234" not in english:
        problems.append("the English reading does not write the number the English way")
    if "17/11/2026" not in portuguese:
        problems.append("the Portuguese reading does not write the date the Brazilian way")
    if "17/11/2026" in english:
        problems.append("the English reading writes the date the Brazilian way")
    if "Nov 17, 2026" not in english:
        problems.append("the English reading does not write the date the English way")
    return problems


def _is_prose(text: str) -> bool:
    """Whether a constant is a phrase the reader reads.

    The markup around it does not matter: a constant that carries words
    between two tags is still a phrase of the page. A technical value
    (an attribute assignment, an address, a template of code) is not.
    """
    stripped = re.sub(r"<[^>]*>", " ", text).strip()
    if not stripped or len(stripped) > 300:
        return False
    if any(mark in stripped for mark in ("=", "{", "}", ";", "://", "(")):
        return False
    words = re.findall(r"[A-Za-zÀ-ÿ]{2,}", stripped)
    return len(words) >= 1


def _prose_runs(text: str) -> list[str]:
    """The phrases inside a constant: the text between the marks.

    A constant of a template is markup with words between the tags. The
    words are the phrases; the markup is not.
    """
    if len(text) > 300:
        return []
    runs: list[str] = []
    for part in re.split(r"<[^>]*>", text):
        cleaned = " ".join(part.strip().strip("<>").strip().split())
        if not cleaned:
            continue
        if any(mark in cleaned for mark in ("=", "{", "}", ";", "://", "(")):
            continue
        if not re.search(r"[A-Za-zÀ-ÿ]{2,}", cleaned):
            continue
        # A single lowercase word in plain ASCII is a key of the code, not
        # a phrase of the page.
        if cleaned.isascii() and cleaned.islower() and " " not in cleaned:
            continue
        runs.append(cleaned)
    return runs


def _docstrings(tree: ast.AST) -> set[int]:
    """The constants that are docstrings, the prose of the code and not of the page."""
    found: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        body = getattr(node, "body", None) or []
        if not body:
            continue
        first = body[0]
        if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
            if isinstance(first.value.value, str):
                found.add(id(first.value))
    return found


def literals(paths: list[pathlib.Path]) -> list[str]:
    """The prose literals of the modules that are not in the catalog yet.

    A phrase reaches the page through `t()` or `tp()`. A prose literal
    outside those calls is a phrase the reader would still read in
    Portuguese on the English page: it is the worklist of the
    translation.
    """
    found: set[str] = set()
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docstrings = _docstrings(tree)
        inside: set[int] = set()
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
            if name not in ("t", "tp"):
                continue
            for argument in node.args:
                for child in ast.walk(argument):
                    inside.add(id(child))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if id(node) in inside or id(node) in docstrings:
                    continue
                found.update(_prose_runs(node.value))
            elif isinstance(node, ast.JoinedStr):
                for part in node.values:
                    if (
                        isinstance(part, ast.Constant)
                        and isinstance(part.value, str)
                        and id(part) not in inside
                        and id(part) not in docstrings
                    ):
                        found.update(_prose_runs(part.value))
    return sorted(found)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gate", action="store_true", help="exit 1 when a phrase leaks")
    parser.add_argument("--leaks", action="store_true", help="print the leaking phrases")
    parser.add_argument("--literals", action="store_true", help="print the literals that need a key")
    parser.add_argument("--json", action="store_true", help="print the visible strings as JSON")
    parser.add_argument("--lang", default="pt", help="the language to render")
    parser.add_argument("--with-panel", action="store_true", help="render the maturity panel too")
    args = parser.parse_args()

    if args.leaks or args.gate:
        found = leaks(args.with_panel)
        missed = fallbacks() if args.gate else []
        formats = format_problems() if args.gate else []
        if args.gate and (found or missed or formats):
            for line in found:
                print(f"FAIL: the English page still shows it in Portuguese: {line}", file=sys.stderr)
            for phrase in missed:
                print(f"FAIL: the catalog has no English for this phrase: {phrase}", file=sys.stderr)
            for problem in formats:
                print(f"FAIL: {problem}", file=sys.stderr)
            print(
                f"FAIL: {len(found)} phrase(s) still reach the English page in "
                f"Portuguese, {len(missed)} phrase(s) have no entry in the catalog "
                f"and {len(formats)} number/date format(s) are wrong",
                file=sys.stderr,
            )
            return 1
        if not args.gate:
            for line in found:
                print(line)
        return 0

    if args.literals:
        targets = [ROOT / "src" / "rb" / name for name in ("templates.py", "answers.py", "kit.py", "sponsor_pages.py")]
        if args.with_panel:
            targets.append(ROOT / "src" / "rb" / "maturity.py")
        for text in literals(targets):
            print(text)
        return 0

    pages = render_pages(args.lang, args.with_panel)
    if args.json:
        payload = {name: visible(page) for name, page in pages.items()}
        print(json.dumps(payload, ensure_ascii=False, indent=1))
        return 0

    for name, page in pages.items():
        print(f"--- {name}")
        for text in visible(page):
            print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
