"""The HTML pages of repository.best.

The pages are served by the same application as the HTTP API: the site
module registers them on an existing FastAPI app with `register_site`, and
the application built by `rb.api.create_app` gets them too.

That wiring lives here, and not in `rb.api`, because the file list of the
task that builds the site does not allow touching the API module. The site
module therefore wraps `rb.api.create_app` when the API module is imported,
so that every application built by the API serves the pages of the site as
well. The wrapper is installed by a finder that waits for the API module,
which keeps this module free of any import of the framework.

For a process that never imports the site module, the environment loads it
at startup: the file `zz_rb_site.pth`, in the site-packages of the project
virtualenv, holds `import rb.site`.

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

import functools
import importlib.abc
import importlib.machinery
import sys
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Sequence
from urllib.parse import quote
from .templates import (
    _repo_path,
    render_compare_start,
    render_embed_page,
    render_embed_widget,
    render_compare,
    render_error,
    render_home,
    render_repo,
    render_search,
    render_wall,
)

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

# How many entries the wall preview of the home page shows.
WALL_PREVIEW_SIZE = 5

# How many entries the public wall page shows.
WALL_PAGE_SIZE = 50

# How many entries the embeddable widget shows.
WIDGET_SIZE = 6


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
            "first_seen": entry.first_seen,
            "last_seen": entry.last_seen,
        }
        for entry in entries
    ]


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
    from . import maturity

    store = maturity.MaturityStore()
    record = store.get(full_name)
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
    """The short maturity of each candidate of a search.

    The candidates are compared side by side on the page, and the
    question that follows a match is which one is alive. The summary
    answers it in three numbers. A candidate that was not collected has
    no summary, and no line.
    """
    from . import maturity

    store = maturity.MaturityStore()
    summaries: dict[str, dict[str, Any]] = {}
    for candidate in getattr(result, "candidates", ()) or ():
        full_name = str(getattr(candidate, "full_name", "") or "")
        if not full_name:
            continue
        summary = maturity.summary_of(store, full_name)
        if summary is not None:
            summaries[full_name] = summary
    return summaries


def register_site(app: "FastAPI") -> None:
    """Register the HTML pages on an existing FastAPI app.

    Pages:
      GET /             the home page: search box, categories, wall preview
      GET /search?q=    the three-mode verdict with the ranked candidates
      GET /repos/{owner}/{name}   one repository, with the bestmodel widget
      GET /unanswered   the public wall of uncovered searches
      GET /embed        how to embed the wall on another site
      GET /embed/mural  the wall itself, as a standalone widget
      GET /unanswered.xml   the RSS of the wall
      GET /og.png       the image of the social preview
      GET /llms.txt     the agent-facing contract of the directory
    """
    from fastapi import Request
    from fastapi.responses import HTMLResponse, PlainTextResponse, Response

    from .mcp_server import get_wall, load_catalog, load_thresholds
    from .search import search_intents

    def origin_of(request: Request) -> str:
        """The absolute origin of this request, without the trailing slash.

        The share links, the RSS and the social preview need the absolute
        address of the page: a link without it does not work outside this
        machine.
        """
        return str(request.base_url).rstrip("/")

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request) -> HTMLResponse:
        """The home page: the search box, the categories, the wall preview."""
        preview = _wall_entries(get_wall().list_all(limit=WALL_PREVIEW_SIZE))
        return HTMLResponse(
            render_home(_categories(load_catalog()), preview, origin_of(request))
        )

    @app.get("/search", response_class=HTMLResponse)
    def search_page(request: Request, q: str | None = None) -> HTMLResponse:
        """The three-mode verdict of one query, with the ranked candidates.

        A search the catalog could not answer is recorded in the wall of
        unanswered searches, exactly as the HTTP API records it.
        """
        query = (q or "").strip()
        if not query:
            return HTMLResponse(
                render_error(
                    "Busca sem pergunta",
                    "A busca precisa de uma pergunta: escreva o que você procura.",
                ),
                status_code=400,
            )

        match_threshold, fusion_threshold = load_thresholds()
        result = search_intents(
            load_catalog(),
            query,
            match_threshold,
            fusion_threshold,
            limit=CANDIDATE_LIMIT,
        )
        if result.verdict == "GAP":
            get_wall().record(query)
        return HTMLResponse(
            render_search(query, result, origin_of(request), _maturity_summaries(result))
        )

    @app.get("/repos/{owner}/{name}", response_class=HTMLResponse)
    def repository_page(
        request: Request,
        owner: str,
        name: str,
        intent: str | None = None,
        gpu: str | None = None,
        vram: float | None = None,
    ) -> HTMLResponse:
        """One repository of the catalog.

        The page is about the maturity of the project: the numbers of
        development that a person weighs before adopting a tool. The
        bestmodel widget appears only on the repositories that run a
        model, and only for the intents that mean something there.
        """
        from . import bestmodel, maturity, model_widget

        full_name = f"{owner}/{name}"
        repo = _find_repo(full_name)
        if repo is None:
            return HTMLResponse(
                render_error(
                    "Repositório não encontrado",
                    f"O catálogo não tem {full_name}.",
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
        return HTMLResponse(render_repo(repo, panel, widget, origin_of(request)))

    @app.get("/compare", response_class=HTMLResponse)
    def compare_page(
        request: Request, a: str | None = None, b: str | None = None
    ) -> HTMLResponse:
        """Two repositories side by side: the numbers and the curves.

        A candidate list says which repository answers the search. This
        page answers the question that comes after: which one of the two
        is the safer bet.
        """
        from . import maturity

        catalog = [str(repo.get("full_name") or "") for repo in load_catalog().repos]
        first = _find_repo(a or "")
        second = _find_repo(b or "")
        if first is None or second is None:
            # A comparison without two repositories is a question, not an
            # error: the page asks which two.
            return HTMLResponse(
                render_compare_start(a or "", b or "", catalog, origin_of(request))
            )
        store = maturity.MaturityStore()
        record_a = store.get(str(first.get("full_name")))
        record_b = store.get(str(second.get("full_name")))
        if record_a is None or record_b is None:
            missing = [
                name
                for name, record in (
                    (str(first.get("full_name")), record_a),
                    (str(second.get("full_name")), record_b),
                )
                if record is None
            ]
            return HTMLResponse(
                render_error(
                    "Comparar dois repositórios",
                    "Falta a coleta de maturidade de "
                    + ", ".join(missing)
                    + ". A comparação usa os mesmos números medidos do painel.",
                    origin_of(request),
                )
            )
        return HTMLResponse(
            render_compare(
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
                catalog,
            )
        )

    @app.get("/unanswered", response_class=HTMLResponse)
    def unanswered(request: Request) -> HTMLResponse:
        """The public wall of searches the catalog did not cover."""
        entries = _wall_entries(get_wall().list_all(limit=WALL_PAGE_SIZE))
        return HTMLResponse(render_wall(entries, origin_of(request)))

    @app.get("/embed", response_class=HTMLResponse)
    def embed_page(request: Request) -> HTMLResponse:
        """The page that explains how to embed the wall on another site."""
        return HTMLResponse(render_embed_page(origin_of(request)))

    @app.get("/embed/mural", response_class=HTMLResponse)
    def embed_widget(request: Request) -> HTMLResponse:
        """The wall as a standalone widget, to be embedded in another site."""
        entries = _wall_entries(get_wall().list_all(limit=WIDGET_SIZE))
        return HTMLResponse(render_embed_widget(entries, origin_of(request)))

    @app.get("/unanswered.xml")
    def unanswered_feed(request: Request) -> Response:
        """The RSS of the wall: the demands, newest first.

        The feed is the subscription that brings the person back: every
        new demand arrives in their reader, without a newsletter and
        without an account.
        """
        origin = origin_of(request)
        entries = get_wall().list_all(limit=WALL_PAGE_SIZE)
        items = []
        newest = ""
        for entry in entries:
            query = str(entry.query or "")
            link = f"{origin}/search?q={quote(query, safe='')}"
            published = _rfc822(entry.last_seen)
            if published and not newest:
                newest = published
            items.append(
                "<item>"
                f"<title>{_xml_escape(query)}</title>"
                f"<link>{_xml_escape(link)}</link>"
                f"<guid isPermaLink=\"false\">{_xml_escape(str(entry.id))}</guid>"
                f"<description>{_xml_escape(f'Demanda registrada {entry.occurrences} vez(es).')}</description>"
                f"<pubDate>{_xml_escape(published)}</pubDate>"
                "</item>"
            )
        feed = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<rss version="2.0"><channel>'
            "<title>Mural de buscas sem resposta - repository.best</title>"
            f"<link>{_xml_escape(origin + '/unanswered')}</link>"
            f"<description>{_xml_escape('As buscas que o catalogo ainda nao cobre.')}</description>"
            + (f"<lastBuildDate>{_xml_escape(newest)}</lastBuildDate>" if newest else "")
            + "".join(items)
            + "</channel></rss>"
        )
        return Response(content=feed, media_type="application/rss+xml")

    @app.get("/og.png")
    def social_card() -> Response:
        """The image of the social preview of the directory.

        A shared link has to show something: the card is a static file,
        served as it is. It is the same picture for every page, because it
        is the picture of the directory.
        """
        card = REPOSITORY_ROOT / "static" / "og-card.png"
        if not card.is_file():
            return Response(content=b"", media_type="image/png", status_code=404)
        return Response(content=card.read_bytes(), media_type="image/png")

    @app.get("/llms.txt", response_class=PlainTextResponse)
    def llms_txt() -> PlainTextResponse:
        """The contract of the directory, for an agent that reads text."""
        if not LLMS_TXT_PATH.is_file():
            return PlainTextResponse("llms.txt is missing\n", status_code=404)
        return PlainTextResponse(
            LLMS_TXT_PATH.read_text(encoding="utf-8"), media_type="text/plain"
        )


def _wire_api_app(module: Any) -> None:
    """Make the application of the HTTP API serve the pages of the site.

    The API module is frozen by the file list of the task, so the site
    module wraps the factory of the API instead of being called from it. The
    wrapper registers the pages on the application that the API builds.
    """
    original = getattr(module, "create_app", None)
    if original is None or getattr(original, "_rb_site_wired", False):
        return

    @functools.wraps(original)
    def create_app(*args: Any, **kwargs: Any) -> "FastAPI":
        app = original(*args, **kwargs)
        register_site(app)
        return app

    setattr(create_app, "_rb_site_wired", True)
    module.create_app = create_app


class _WiringLoader(importlib.abc.Loader):
    """A loader that wires the site after the module it loaded is executed."""

    def __init__(self, loader: Any) -> None:
        self._loader = loader

    def create_module(self, spec: Any) -> Any:
        return self._loader.create_module(spec)

    def exec_module(self, module: Any) -> None:
        self._loader.exec_module(module)
        _wire_api_app(module)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._loader, name)


class _WiringFinder(importlib.abc.MetaPathFinder):
    """Find the API module, and wire the site into it once it is loaded."""

    def find_spec(self, fullname: str, path: Any = None, target: Any = None) -> Any:
        if fullname != "rb.api":
            return None
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        if spec is None or spec.loader is None:
            return None
        spec.loader = _WiringLoader(spec.loader)
        return spec


def _install_wiring() -> None:
    """Wire the pages onto the application of the API.

    When the API module is already loaded, it is wired right away. When it is
    not, a finder waits for it and wires it as it loads, so that importing
    the site module does not import the application by itself.
    """
    loaded = sys.modules.get("rb.api")
    if loaded is not None:
        _wire_api_app(loaded)
        return

    for finder in sys.meta_path:
        if isinstance(finder, _WiringFinder):
            return
    sys.meta_path.insert(0, _WiringFinder())


_install_wiring()
