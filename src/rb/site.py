"""The HTML pages of repository.best.

The pages are served by the same application as the HTTP API:
`rb.api.create_app` calls `register_site` on the application it builds.

The pages themselves are rendered by `rb.templates`, and the model widget of
the repository page reads the public bestmodel API through `rb.bestmodel`.

Only the standard library is imported when this module is loaded: the HTTP
client and the framework are imported when they are used, so that importing
the site does not pull the whole application in.
"""

# NOTE: no `from __future__ import annotations` here on purpose. The routes
# annotate the framework's Request, and the framework resolves those
# annotations at runtime: a string annotation would hide the local import
# and the route would read `request` as a query parameter.

import time
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Iterable, Sequence
from urllib.parse import parse_qsl, quote, urlencode

from . import i18n, listings
from .answers import render_answer, render_search
from .builds import builds_for
from .sponsor_pages import register_sponsor
from .stats_pages import register_stats
from .suggest_pages import register_suggestions
from .agents import EXAMPLE_LANGUAGE, EXAMPLE_NEED, install_text, render_agents
from .fusions import fusion_cards, fusion_lines, fusions_with, load_fusions, render_fusions
from .prefusions import (
    load_prefusions, prefusion_cards, prefusions_with, render_new_prefusion, render_prefusion, render_prefusions,
)
from .i18n import t
from .templates import (
    compare_path,
    og_compare_url,
    _repo_path,
    render_compare_start,
    render_embed_page,
    render_embed_widget,
    render_compare,
    render_compare_many,
    render_error,
    render_home,
    render_repo,
    MARK,
    render_wall,
)
from .wall import is_public, language_of

if TYPE_CHECKING:  # pragma: no cover - imported for the type checkers only.
    from fastapi import FastAPI

# Repository root, used to resolve llms.txt whatever the working directory is.
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]

# The agent-facing contract of the directory, served at /llms.txt.
LLMS_TXT_PATH = REPOSITORY_ROOT / "llms.txt"

# The reference machine of the owner: an RTX 3090 with 24 GB of VRAM. The
# widget of the repository page answers for this machine, on the
# repositories that run a model. The intent is not fixed here: each
# curated entry says which intents mean something there.
REFERENCE_GPU = "rtx-3090-24gb"
REFERENCE_VRAM_GIB = 24.0

# How many candidates a search page shows.
CANDIDATE_LIMIT = 10


# How many entries the public wall page shows.
WALL_PAGE_SIZE = 50

# How many entries are read before the ones that cannot be shown are taken out.
WALL_READ_SIZE = 400

# How many entries the embeddable widget shows.
WIDGET_SIZE = 6


# How long the choice of a language is kept: one year.
LANGUAGE_COOKIE_SECONDS = 365 * 24 * 3600


def resolve_language(request: Any) -> str:
    """The language of the reader: the query, then the cookie, then the header."""
    asked = request.query_params.get("lang")
    if asked is not None:
        return asked if asked in i18n.LANGUAGES else i18n.visitor_language()
    kept = request.cookies.get(i18n.COOKIE_NAME)
    if kept in i18n.LANGUAGES:
        return kept
    first = request.headers.get("accept-language", "").split(",")[0].strip().lower()
    spoken = first.split(";")[0].split("-")[0]
    return spoken if spoken in i18n.LANGUAGES else i18n.visitor_language()


def language_switch_url(request: Any, language: str) -> str:
    """The address of this same page in another language."""
    query = [
        (key, value)
        for key, value in parse_qsl(request.url.query, keep_blank_values=True)
        if key != "lang"
    ]
    origin = str(request.base_url).rstrip("/")
    return f"{origin}{quote(request.url.path)}?{urlencode([*query, ('lang', language)])}"


def use_language(request: Any) -> str:
    """Speak the language of the reader from here to the end of the request.

    A route that builds sentences before it renders (the maturity panel, the
    labels of the widget) calls this first.
    """
    language = resolve_language(request)
    i18n.set_language(language)
    i18n.set_language_urls(
        {code: language_switch_url(request, code) for code in i18n.LANGUAGES}
    )
    return language


def render_page(request: Any, render: Callable[[], str], status_code: int = 200) -> Any:
    """The page in the language of the reader.

    The cookie is written only when the reader asked for a language: the
    language of the browser is a guess, and a guess is not kept.
    """
    from fastapi.responses import HTMLResponse

    language = use_language(request)
    response = HTMLResponse(render(), status_code=status_code)
    response.headers["Content-Language"] = "en" if language == "en" else "pt-BR"
    response.headers["Vary"] = "Accept-Language, Cookie"
    if request.query_params.get("lang") in i18n.LANGUAGES:
        response.set_cookie(
            i18n.COOKIE_NAME, language, max_age=LANGUAGE_COOKIE_SECONDS,
            path="/", httponly=True, samesite="lax",
        )
    return response


def _xml_escape(value: object) -> str:
    """Any value as safe XML text."""
    return (
        str(value if value is not None else "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _rfc822(value: object) -> str:
    """An ISO instant as an RSS date: Wed, 18 Nov 2026 16:37:32 GMT.

    A reader of RSS expects RFC 822. The wall stores the instant in ISO;
    this is the translation, and it never invents a date.
    """
    text = str(value or "")
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return ""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return format_datetime(moment.astimezone(timezone.utc), usegmt=True)


def _categories(catalog: Any) -> list[tuple[str, int]]:
    """The categories of the catalog, with the count of repositories of each
    one, the most populated first."""
    counts: dict[str, int] = {}
    for repo in catalog.repos:
        name = str(repo.get("category") or "")
        counts[name] = counts.get(name, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


def _wall_entries(entries: Sequence[Any]) -> list[dict[str, Any]]:
    """The wall entries as plain dicts, for the templates."""
    return [
        {
            "id": entry.id,
            "query": entry.query,
            "occurrences": entry.occurrences,
            "votes": entry.votes,
            "first_seen": entry.first_seen,
            "last_seen": entry.last_seen,
        }
        for entry in entries
    ]


def visitor_of(request: Any) -> str:
    """Who is asking. Cloudflare writes the address of the visitor; the app
    itself only listens on this machine."""
    return request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "")


HOME_FUSIONS, HOME_PRODUCTS, REPO_FUSIONS = 3, 4, 6
EXAMPLE_SECONDS = 600


def _fusions_of(full_name: str) -> str:
    """The section of a project with the fusions it is part of."""
    cards = fusion_cards(fusions_with(full_name, load_fusions())[:REPO_FUSIONS])
    studies = prefusion_cards(prefusions_with(full_name, load_prefusions())[:REPO_FUSIONS])
    return (f'<section><h2>{t("Pré-fusões com este projeto")}</h2>{studies}</section>' if studies else "") + (
        f'<section><h2>{t("Fusões com este projeto")}</h2>{cards}</section>' if cards else "")


# The project of the example of /agents. The numbers are read when the page is.
EXAMPLE = "remotion-dev/remotion"
EXAMPLE_KEYS = ("repo", "stars", "license", "language", "status", "commits_last_4_weeks", "commits_per_year", "contributors",
                "top_contributor_share_pct", "pr_backlog_days", "pr_merge_median_hours", "measured_at")


def _example() -> dict[str, Any]:
    """A real answer of get_repository_health, with the main numbers."""
    from .mcp_server import health_of

    health = health_of(EXAMPLE)
    return {key: health[key] for key in EXAMPLE_KEYS if key in health}


def _by_name(catalog: Any) -> dict[str, dict[str, Any]]:
    """The repositories of the catalog, by full name."""
    return {str(repo.get("full_name")): repo for repo in catalog.repos}


def _find_repo(full_name: str) -> dict[str, Any] | None:
    """The repository of the catalog with this full name, or None."""
    from .mcp_server import load_catalog

    for repo in load_catalog().repos:
        if str(repo.get("full_name") or "") == full_name:
            return repo
    return None


def _maturity_panel(full_name: str) -> dict[str, Any] | None:
    """The maturity panel of one repository, as plain data.

    None when the repository was not collected yet: the page then shows
    no panel, rather than a panel of zeros.
    """
    from . import maturity, xray

    store = maturity.MaturityStore()
    repo = _find_repo(full_name)
    record = xray.record_of(store, repo) if repo else store.get(full_name)
    if record is None:
        return None
    return maturity.view_model(
        record,
        store.star_history(full_name),
        store.star_weeks(full_name),
        store.get_scorecard(full_name),
        store.get_community(full_name),
    )


def _maturity_summaries(result: Any) -> dict[str, dict[str, Any]]:
    """The short maturity of each candidate of a search."""
    return _summaries(getattr(one, "full_name", "") for one in getattr(result, "candidates", ()) or ())


def _summaries(names: Iterable[Any]) -> dict[str, dict[str, Any]]:
    """The short maturity of each repository of a list.

    The candidates are compared side by side on the page, and the
    question that follows a match is which one is alive. The summary
    answers it in three numbers. A candidate that was not collected has
    no summary, and no line.
    """
    from . import maturity

    store = maturity.MaturityStore()
    summaries: dict[str, dict[str, Any]] = {}
    for full_name in map(str, names):
        if not full_name:
            continue
        summary = maturity.summary_of(store, full_name)
        if summary is not None:
            summaries[full_name] = summary
    return summaries


def register_site(app: "FastAPI") -> bool:
    """Register the HTML pages on an existing FastAPI app, and say whether the
    sponsored first version is on.

    Pages:
      GET /             the home page: search box, categories, wall preview
      GET /search?q=    the three-mode verdict with the ranked candidates
      GET /repos/{owner}/{name}   one repository, with the bestmodel widget
      GET /suggest      where anybody suggests a repository
      GET /review       where the owner decides, when an admin key is set
      GET /unanswered   the public wall of uncovered searches
      GET /fusions      the fusions the community proposed
      GET /pre-fusions  the studies made before anybody writes code
      GET /embed        how to embed the wall on another site
      GET /embed/mural  the wall itself, as a standalone widget
      GET /unanswered.xml   the RSS of the wall
      GET /og.png       the image of the social preview
      GET /llms.txt     the agent-facing contract of the directory
    """
    from fastapi import HTTPException, Query, Request
    from fastapi.exception_handlers import http_exception_handler
    from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
    from starlette.exceptions import HTTPException as StarletteHTTPException

    from .mcp_server import discover, get_assistant, get_suggestions, get_wall, load_catalog, load_thresholds

    assistant = get_assistant()
    from .assist import clean_turns, resolve
    from .intent import incomplete
    from .mcp_server import note_gap, still_open


    def origin_of(request: Request) -> str:
        """The absolute origin of this request, without the trailing slash.

        The share links, the RSS and the social preview need the absolute
        address of the page: a link without it does not work outside this
        machine.
        """
        return str(request.base_url).rstrip("/")

    def find(query: str, language: str) -> Any:
        """What the search knows about a request, without calling the model."""
        return resolve(assistant, load_catalog(), clean_turns([query]), load_thresholds(), language,
                       CANDIDATE_LIMIT, may_ask=False)[0]

    def demands() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """The wall that people see: the requests that can be shown and that
        are still open, in the language of the reader and in the other one."""
        entries = [
            entry for entry in _wall_entries(get_wall().list_all(limit=WALL_READ_SIZE))
            if is_public(entry["query"]) and still_open(entry["query"])
        ][:WALL_PAGE_SIZE]
        language = "en" if i18n.is_english() else "pt"
        mine = [entry for entry in entries if language_of(entry["query"]) == language]
        return mine, [entry for entry in entries if entry not in mine]

    def preview(size: int) -> list[dict[str, Any]]:
        """The first requests, and the other language only to fill the space."""
        mine, others = demands()
        return (mine + others)[:size]

    register_suggestions(app, get_suggestions(), render_page, use_language, visitor_of)
    register_stats(app, render_page, visitor_of)
    sponsored = register_sponsor(app, find, render_page, use_language)

    shown: dict[str, Any] = {}

    def example_of(catalog: Any) -> dict[str, Any]:
        """The real answer of the home, read again every few minutes."""
        if shown.get("of") is not catalog or time.monotonic() > shown["until"]:
            shown.update(of=catalog, until=time.monotonic() + EXAMPLE_SECONDS, found=discover(EXAMPLE_NEED, EXAMPLE_LANGUAGE))
        return shown["found"]

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def home(request: Request) -> HTMLResponse:
        """The home page: the line for the agent, a real answer and the search."""
        catalog = load_catalog()
        found = example_of(catalog)
        return render_page(
            request,
            lambda: render_home(
                _categories(catalog.finished), origin_of(request),
                assistant.popular() if assistant else (), assistant is not None and assistant.ready(),
                listings.product_cards(catalog, listings.FEATURED[:HOME_PRODUCTS]),
                {"projects": len(catalog.repos), "products": len(listings.products(catalog)), "date": catalog.fetched_at},
                fusion_lines(load_fusions()[:HOME_FUSIONS]), found))

    @app.get("/install.md", response_class=PlainTextResponse, include_in_schema=False)
    def install_md(request: Request) -> PlainTextResponse:
        """What an agent reads to connect itself, from the one line of the home."""
        return PlainTextResponse(install_text(origin_of(request)), media_type="text/markdown")

    @app.get("/alternatives", response_class=HTMLResponse, include_in_schema=False)
    def alternatives_page(request: Request) -> HTMLResponse:
        """Every product the catalog can replace."""
        catalog = load_catalog()
        return render_page(
            request, lambda: listings.render_index(catalog, _categories(catalog.finished), origin_of(request)))

    @app.get("/pieces", response_class=HTMLResponse, include_in_schema=False)
    def pieces_page(request: Request) -> HTMLResponse:
        """What products are made of, by area."""
        catalog = load_catalog()
        return render_page(
            request, lambda: listings.render_pieces(catalog, _categories(catalog.pieces), origin_of(request)))

    @app.get("/alternatives/{slug}", response_class=HTMLResponse, include_in_schema=False)
    def product_page(request: Request, slug: str) -> HTMLResponse:
        """Who replaces one product."""
        entry = listings.products(load_catalog()).get(slug)
        if entry is None:
            raise HTTPException(status_code=404)
        name, repos = entry
        return render_page(request, lambda: listings.render_product(
            slug, name, repos, _summaries(repo["full_name"] for repo in repos), origin_of(request)))

    @app.get("/categories/{slug}", response_class=HTMLResponse, include_in_schema=False)
    def category_page(request: Request, slug: str) -> HTMLResponse:
        """The projects of one category."""
        if slug == "devtools":  # it was a second name of the same category
            return RedirectResponse("/categories/dev-tools", status_code=301)
        repos = listings.in_category(load_catalog(), slug)
        if not repos:
            raise HTTPException(status_code=404)
        return render_page(request, lambda: listings.render_category(
            slug, repos, _summaries(repo["full_name"] for repo in repos), origin_of(request)))

    @app.exception_handler(StarletteHTTPException)
    async def not_found(request: Request, error: StarletteHTTPException) -> Response:
        """A person gets a page, a program gets JSON."""
        path = request.url.path
        if error.status_code != 404 or path.startswith(("/api/", "/mcp")) or "text/html" not in request.headers.get("accept", ""):
            return await http_exception_handler(request, error)
        return render_page(
            request,
            lambda: render_error(
                t("Página não encontrada"), t("Este endereço não existe. Procure o que você precisa aqui:")),
            status_code=404)

    @app.get("/search", response_class=HTMLResponse, include_in_schema=False)
    def search_page(request: Request, q: str | None = None) -> HTMLResponse:
        """The three-mode verdict of one query, with the ranked candidates.

        A search the catalog could not answer is recorded in the wall of
        unanswered searches, exactly as the HTTP API records it.
        """
        query = (q or "").strip()
        if not query:
            return render_page(
                request,
                lambda: render_error(
                    t("Busca sem pergunta"),
                    t("A busca precisa de uma pergunta: escreva o que você procura."),
                ),
                status_code=400,
            )

        query, catalog = clean_turns([query])[0], load_catalog()
        result, advice, source = resolve(
            assistant, catalog, [query], load_thresholds(), use_language(request), CANDIDATE_LIMIT, may_ask=False)
        # The model is asked by the script of the page, so a crawler costs
        # nothing, and the wall waits for its verdict.
        talk = assistant is not None and assistant.ready()
        pending = talk and source == "unsure"
        if incomplete(result) and not pending and request.query_params.get("from") != "wall":
            note_gap(query, result)
        return render_page(
            request,
            lambda: render_search(
                query, result, origin_of(request), _maturity_summaries(result), advice,
                talk, _by_name(catalog), builds_for(query), pending, sponsored))

    @app.post("/api/assist", include_in_schema=False)
    def assist_endpoint(request: Request, body: dict[str, Any]) -> dict[str, Any]:
        """The model's reading of a request, drawn as the region of the page.

        `html` is null when the model does not answer: the page the visitor
        already has stays as it is.
        """
        if request.headers.get("sec-fetch-site", "same-origin") != "same-origin":
            raise HTTPException(status_code=403, detail="this endpoint serves the pages of the site")
        turns = clean_turns(body.get("said"))
        if assistant is None or not turns:
            return {"html": None}
        query, catalog = turns[0], load_catalog()
        result, advice, _ = resolve(
            assistant, catalog, turns, load_thresholds(), use_language(request), CANDIDATE_LIMIT, visitor_of(request))
        asked = len(turns) == 1 and not body.get("wall") and (advice is None or advice.size != "none")
        if asked and incomplete(result):
            note_gap(query, result)
        if advice is None:
            return {"html": None}
        return {"html": render_answer(
            query, result, origin_of(request), _maturity_summaries(result), advice,
            True, _by_name(catalog), builds_for(query), sponsored)}

    @app.get("/repos/{owner}/{name}", response_class=HTMLResponse, include_in_schema=False)
    def repository_page(
        request: Request,
        owner: str,
        name: str,
        intent: str | None = None,
        gpu: str | None = None,
        vram: float | None = None,
        others: list[str] = Query([], alias="with"),
    ) -> HTMLResponse:
        """One repository of the catalog.

        `with` puts up to four other projects on the same charts.

        The page is about the maturity of the project: the numbers of
        development that a person weighs before adopting a tool. The
        bestmodel widget appears only on the repositories that run a
        model, and only for the intents that mean something there.
        """
        from . import bestmodel, maturity, model_widget, side_by_side, xray

        use_language(request)
        full_name = f"{owner}/{name}"
        repo = _find_repo(full_name)
        if repo is None:
            return render_page(
                request,
                lambda: render_error(
                    t("Repositório não encontrado"),
                    t("O catálogo não tem {name}.", name=full_name),
                ),
                status_code=404,
            )

        panel = _maturity_panel(full_name)
        widget = None
        entry = model_widget.entry_for(full_name)
        if entry is not None:
            chosen = intent if intent in entry["intents"] else entry["default_intent"]
            # The machine of the reader. Without it there is no answer to
            # give: the question of the token independence needs the
            # hardware, and the page asks for it.
            rig = str(gpu or "").strip()
            memory = vram if vram and vram > 0 else model_widget.rig_vram(rig)
            picks = None
            if rig and memory:
                picks = bestmodel.fetch_picks(chosen, rig, float(memory))
            widget = {
                "entry": entry,
                "picks": picks,
                "intent": chosen,
                "path": _repo_path(full_name),
                "rig": rig,
                "vram": float(memory) if memory else None,
                "labels": {
                    option: model_widget.intent_label(option)
                    for option in entry["intents"]
                },
            }
        catalog = load_catalog()
        near = listings.related(catalog, repo)
        store = maturity.MaturityStore()
        chosen: dict[str, tuple[Any, Any]] = {}
        missing = []
        for said in [one.strip()[:140] for one in others[:8] if one.strip()] if panel else ():
            other = xray.find(catalog, said)
            record = xray.record_of(store, other) if other else None
            if record is None:
                missing.append(said)
            elif other is not repo and len(chosen) < side_by_side.MOST:
                chosen[str(other["full_name"])] = (other, record)

        def page() -> str:
            names = [full_name, *chosen]
            offers = [str(one["full_name"]) for one in near if store.get(str(one["full_name"]))]
            bar = side_by_side.bar(full_name, names[1:], offers, missing, origin_of(request)) if panel else ""
            compared = ""
            if chosen:
                records = [xray.record_of(store, repo), *(record for _, record in chosen.values())]
                rows = maturity.comparison_of([
                    (record, store.star_weeks(name), store.get_scorecard(name)) for name, record in zip(names, records)])
                compared = side_by_side.tiles(names, [panel, *(_maturity_panel(name) for name in names[1:])]) + side_by_side.table(
                    [repo, *(other for other, _ in chosen.values())], rows)
            return render_repo(
                repo, panel, widget, origin_of(request), near,
                "/alternatives/" + listings.slug_of(str(repo["saas_replaced"])) if repo.get("saas_replaced") else "",
                _fusions_of(full_name), bar, compared, names[1:])

        return render_page(request, page)

    @app.get("/compare", response_class=HTMLResponse, include_in_schema=False)
    def compare_page(
        request: Request, a: str | None = None, b: str | None = None,
        c: str | None = None, d: str | None = None, e: str | None = None,
    ) -> HTMLResponse:
        """Two to five repositories side by side: the numbers and the curves.

        A candidate list says which repository answers the search. This
        page answers the question that comes after: which one of the two
        is the safer bet.
        """
        from . import maturity, xray

        catalog = load_catalog()
        first, second = xray.find(catalog, a or ""), xray.find(catalog, b or "")
        if first is None or second is None:
            # A comparison without two repositories is a question, not an
            # error: the page asks which two.
            return render_page(
                request,
                lambda: render_compare_start(
                    a or "", b or "", [name.strip()[:140] for name, found in ((a or "", first), (b or "", second)) if name.strip() and not found],
                    origin_of(request)))
        store = maturity.MaturityStore()
        # A name nobody knows is left out, and a name said twice counts once.
        chosen = {str(repo["full_name"]): repo for repo in [first, second, *(xray.find(catalog, name) for name in (c, d, e) if name)] if repo}
        records = {name: xray.record_of(store, repo) for name, repo in chosen.items()}
        chosen = {name: repo for name, repo in chosen.items() if records[name] or repo in (first, second)}
        if len(chosen) > 2 and all(records[name] for name in chosen):
            weeks = {name: store.star_weeks(name) for name in chosen}
            return render_page(request, lambda: render_compare_many(
                list(chosen.values()),
                maturity.comparison_of([(records[name], weeks[name], store.get_scorecard(name)) for name in chosen]),
                [_maturity_panel(name) for name in chosen], origin_of(request)))
        record_a = xray.record_of(store, first)
        record_b = xray.record_of(store, second)
        if record_a is None or record_b is None:
            missing = [
                name
                for name, record in (
                    (str(first.get("full_name")), record_a),
                    (str(second.get("full_name")), record_b),
                )
                if record is None
            ]
            return render_page(
                request,
                lambda: render_error(
                    t("Comparar dois repositórios"),
                    t(
                        "Falta a coleta de maturidade de {names}. A comparação usa "
                        "os mesmos números medidos do painel.",
                        names=", ".join(missing),
                    ),
                    origin_of(request),
                    origin_of(request) + compare_path([str(first["full_name"]), str(second["full_name"])]),
                    og_compare_url(origin_of(request), [str(first["full_name"]), str(second["full_name"])]),
                ))
        return render_page(
            request,
            lambda: render_compare(
                first,
                second,
                maturity.comparison(
                    record_a,
                    record_b,
                    store.star_weeks(str(first["full_name"])),
                    store.star_weeks(str(second["full_name"])),
                    store.get_scorecard(str(first["full_name"])),
                    store.get_scorecard(str(second["full_name"])),
                ),
                maturity.view_model(
                    record_a,
                    store.star_history(str(first["full_name"])),
                    store.star_weeks(str(first["full_name"])),
                ),
                maturity.view_model(
                    record_b,
                    store.star_history(str(second["full_name"])),
                    store.star_weeks(str(second["full_name"])),
                ),
                origin_of(request),
            ))

    @app.get("/unanswered", response_class=HTMLResponse, include_in_schema=False)
    def unanswered(request: Request) -> HTMLResponse:
        """The public wall of searches the catalog did not cover."""
        def page() -> str:
            mine, others = demands()
            return render_wall(mine, origin_of(request), others)

        return render_page(request, page)

    @app.post("/unanswered/{demand}/upvote", include_in_schema=False)
    def upvote(request: Request, demand: int) -> Response:
        """Somebody needs the same thing. One vote for each address."""
        if request.headers.get("sec-fetch-site", "same-origin") != "same-origin":
            raise HTTPException(status_code=403, detail="vote on the page of the wall")
        entry = get_wall().get(demand)
        if entry is None or not is_public(entry.query):
            raise HTTPException(status_code=404)
        entry = get_wall().upvote(demand, visitor_of(request))
        if "application/json" in request.headers.get("accept", ""):
            return JSONResponse({"id": demand, "votes": entry.votes})
        return RedirectResponse("/unanswered", status_code=303)

    @app.get("/fusions", response_class=HTMLResponse, include_in_schema=False)
    def fusions_page(request: Request) -> HTMLResponse:
        """The fusions the community proposed."""
        return render_page(request, lambda: render_fusions(load_fusions(), origin_of(request)))

    def _health(names: Sequence[str]) -> list[dict[str, Any]]:
        """The x-ray of the projects of the catalog, in the order they were asked for."""
        from . import maturity, xray

        catalog, store = load_catalog(), maturity.MaturityStore()
        return [xray.health(store, repo) for repo in (xray.find(catalog, name) for name in names) if repo]

    @app.get("/pre-fusions", response_class=HTMLResponse, include_in_schema=False)
    def prefusions_page(request: Request) -> HTMLResponse:
        """The studies made before anybody writes code."""
        return render_page(request, lambda: render_prefusions(load_prefusions(), origin_of(request)))

    @app.get("/pre-fusions/new", response_class=HTMLResponse, include_in_schema=False)
    def new_prefusion_page(request: Request, question: str = "") -> HTMLResponse:
        """The request for an agent, with what the catalog already knows inside."""
        asked = [name.strip()[:140] for name in request.query_params.getlist("repo")[:4] if name.strip()]
        found = {name: _health([name]) for name in asked}
        health = list({one["repo"]: one for name in asked for one in found[name]}.values())
        return render_page(request, lambda: render_new_prefusion(
            " ".join(question.split())[:160], [one["repo"] for one in health], health,
            [name for name in asked if not found[name]], origin_of(request)))

    @app.get("/pre-fusions/{slug}", response_class=HTMLResponse, include_in_schema=False)
    def prefusion_page(request: Request, slug: str) -> HTMLResponse:
        """One study, with the numbers of today."""
        one = next((one for one in load_prefusions() if one["slug"] == slug), None)
        if one is None:
            raise HTTPException(status_code=404)
        return render_page(request, lambda: render_prefusion(one, _health(one["repos"]), origin_of(request)))

    @app.get("/agents", response_class=HTMLResponse, include_in_schema=False)
    def agents_page(request: Request) -> HTMLResponse:
        """How a coding agent connects, and what it can ask."""
        return render_page(request, lambda: render_agents(origin_of(request), _example()))

    @app.get("/embed", response_class=HTMLResponse, include_in_schema=False)
    def embed_page(request: Request) -> HTMLResponse:
        """The page that explains how to embed the wall on another site."""
        return render_page(request, lambda: render_embed_page(origin_of(request)))

    @app.get("/embed/mural", response_class=HTMLResponse, include_in_schema=False)
    def embed_widget(request: Request) -> HTMLResponse:
        """The wall as a standalone widget, to be embedded in another site."""
        page = render_page(request, lambda: render_embed_widget(preview(WIDGET_SIZE), origin_of(request)))
        # Said out loud: any site may show this page, and only this one.
        page.headers["Content-Security-Policy"] = "frame-ancestors *"
        return page

    @app.get("/unanswered.xml", include_in_schema=False)
    def unanswered_feed(request: Request) -> Response:
        """The RSS of the wall: the demands, newest first.

        The feed is the subscription that brings the person back: every
        new demand arrives in their reader, without a newsletter and
        without an account.
        """
        use_language(request)
        origin = origin_of(request)
        mine, others = demands()
        entries = sorted(mine + others, key=lambda entry: entry["last_seen"], reverse=True)
        items = []
        newest = ""
        for entry in entries:
            query = str(entry["query"])
            link = f"{origin}/search?q={quote(query, safe='')}"
            published = _rfc822(entry["last_seen"])
            if published and not newest:
                newest = published
            items.append(
                "<item>"
                f"<title>{_xml_escape(query)}</title>"
                f"<link>{_xml_escape(link)}</link>"
                f"<guid isPermaLink=\"false\">{_xml_escape(str(entry["id"]))}</guid>"
                f"<description>{_xml_escape(t('Demanda registrada {count} vez(es).', count=entry["occurrences"]))}</description>"
                f"<pubDate>{_xml_escape(published)}</pubDate>"
                "</item>"
            )
        feed = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<rss version="2.0"><channel>'
            f"<title>{_xml_escape(t('Mural de buscas sem resposta - repository.best'))}</title>"
            f"<link>{_xml_escape(origin + '/unanswered')}</link>"
            f"<description>{_xml_escape(t('As buscas que o catalogo ainda nao cobre.'))}</description>"
            + (f"<lastBuildDate>{_xml_escape(newest)}</lastBuildDate>" if newest else "")
            + "".join(items)
            + "</channel></rss>"
        )
        return Response(content=feed, media_type="application/rss+xml; charset=utf-8")

    def picture(request: Request, repos: list[dict[str, Any]]) -> Response:
        """The card of these projects, in the language of the link."""
        from . import maturity, og

        use_language(request)
        store = maturity.MaturityStore()
        paces = [str((maturity.summary_of(store, str(repo["full_name"])) or {}).get("commits_per_year") or "") for repo in repos]
        card = og.repo_card(repos[0], paces[0]) if len(repos) == 1 else og.compare_card(repos, paces)
        return Response(content=card, media_type="image/png", headers={"Cache-Control": "public, max-age=21600"})

    @app.get("/og/repo/{owner}/{name}.png", include_in_schema=False)
    def repo_picture(request: Request, owner: str, name: str) -> Response:
        """The picture of a shared project."""
        from . import xray

        repo = xray.find(load_catalog(), f"{owner}/{name}")
        if repo is None:
            raise HTTPException(status_code=404)
        return picture(request, [repo])

    @app.get("/og/compare.png", include_in_schema=False)
    def compare_picture(
        request: Request, a: str = "", b: str = "", c: str = "", d: str = "", e: str = "",
    ) -> Response:
        """The picture of a shared comparison. A name nobody knows is left out."""
        from . import xray

        found = [xray.find(load_catalog(), name) for name in (a, b, c, d, e) if name]
        repos = list({str(repo["full_name"]): repo for repo in found if repo}.values())
        if len(repos) < 2:
            raise HTTPException(status_code=404)
        return picture(request, repos)

    @app.get("/og.png", include_in_schema=False)
    def social_card(lang: str | None = None) -> Response:
        """The image of the social preview of the directory.

        A shared link has to show something: the card is a static file,
        served as it is. It is the same picture for every page, because it
        is the picture of the directory. There is one for each language.
        """
        name = "og-card-en.png" if lang == "en" else "og-card.png"
        card = REPOSITORY_ROOT / "static" / name
        if not card.is_file():
            return Response(content=b"", media_type="image/png", status_code=404)
        return Response(content=card.read_bytes(), media_type="image/png")

    @app.get("/favicon.svg", include_in_schema=False)
    def favicon_svg() -> Response:
        """The mark of the directory."""
        svg = MARK.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ', 1)
        return Response(content=svg, media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})

    @app.get("/favicon.png", include_in_schema=False)
    @app.get("/favicon.ico", include_in_schema=False)
    def favicon_png() -> Response:
        """The same mark, for the readers that do not draw SVG."""
        return Response(content=(REPOSITORY_ROOT / "static" / "favicon.png").read_bytes(), media_type="image/png",
                        headers={"Cache-Control": "public, max-age=86400"})

    @app.get("/robots.txt", response_class=PlainTextResponse, include_in_schema=False)
    def robots_txt(request: Request) -> PlainTextResponse:
        """What a crawler may read. The dev copy is not indexed."""
        if (request.url.hostname or "").startswith("dev."):
            return PlainTextResponse("User-agent: *\nDisallow: /\n")
        return PlainTextResponse(
            # The card of a shared search is drawn from the page itself.
            "User-agent: Twitterbot\nDisallow: /api/\n\n"
            "User-agent: *\nDisallow: /api/\nDisallow: /search\n"
            f"Sitemap: {origin_of(request)}/sitemap.xml\n"
        )

    @app.get("/sitemap.xml", include_in_schema=False)
    def sitemap_xml(request: Request) -> Response:
        """The pages of the directory: the fixed ones and one for each repository."""
        catalog = load_catalog()
        paths = ["/", "/agents", "/fusions", "/pre-fusions", "/pieces", "/alternatives", "/compare", "/unanswered", "/suggest", "/embed"]
        paths += [f"/alternatives/{slug}" for slug in listings.products(catalog)]
        paths += [f"/categories/{slug}" for slug, _ in _categories(catalog)]
        paths += [f"/pre-fusions/{one['slug']}" for one in load_prefusions()]
        paths += [f"/repos/{repo['full_name']}" for repo in catalog.repos]
        urls = "".join(
            f"<url><loc>{_xml_escape(origin_of(request) + quote(path))}</loc></url>" for path in paths
        )
        return Response(
            content='<?xml version="1.0" encoding="UTF-8"?>'
            f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>',
            media_type="application/xml",
        )

    @app.get("/llms.txt", response_class=PlainTextResponse, include_in_schema=False)
    def llms_txt() -> PlainTextResponse:
        """The contract of the directory, for an agent that reads text."""
        path = LLMS_TXT_PATH
        if i18n.visitor_language() == "en":
            path = path.with_name("llms.en.txt")
        if not path.is_file():
            return PlainTextResponse("llms.txt is missing\n", status_code=404)
        return PlainTextResponse(
            path.read_text(encoding="utf-8"), media_type="text/plain"
        )

    return sponsored
