"""The page where the owner sees who uses the site: `/stats`.

It exists only when the counter is on and there is a key (`RB_STATS_KEY_FILE`,
or the key of the review page). Whoever holds the key is not counted.
"""

import hmac
import os
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence
from urllib.parse import parse_qs, quote

from . import visits
from .i18n import t
from .numbers import number
from .suggest_pages import COOKIE as ADMIN_COOKIE, COOKIE_SECONDS, MAX_WRONG, MIN_KEY, STYLE as FORM_STYLE, admin_key, ticket, valid
from .templates import _escape, _layout, _repo_path

COOKIE = "rb_stats"
KEY_FILE_ENV = "RB_STATS_KEY_FILE"
PERIODS = (1, 7, 30)
REFRESH_SECONDS = 60

STYLE = """<style>
.st-top{display:flex;flex-wrap:wrap;gap:.6rem;align-items:center;justify-content:space-between}
.st-top nav{display:flex;gap:.4rem}.st-now{font-weight:600}.st-now b{color:var(--ok)}
.st-sums{display:grid;gap:.8rem;grid-template-columns:repeat(auto-fit,minmax(9.5rem,1fr));margin:1rem 0}
.st-sums .card{margin:0;padding:.9rem 1rem}.st-sums b{display:block;font-size:1.7rem;line-height:1.2;font-variant-numeric:tabular-nums}
.st-line{display:flex;align-items:flex-end;gap:3px;height:9rem;margin-top:.6rem}
.st-line div{flex:1 1 0;min-width:0;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;height:100%;font-size:.7rem;color:var(--muted)}
.st-line i{display:block;width:100%;background:var(--accent);border-radius:3px 3px 0 0;min-height:1px}
.st-axis{display:flex;justify-content:space-between;font-size:.75rem;color:var(--muted);margin-top:.3rem}
.st-grid{display:grid;gap:1rem;grid-template-columns:repeat(auto-fit,minmax(min(100%,21rem),1fr));align-items:start}
.st-grid .card{margin:0;min-width:0}.st-grid h2{font-size:1.05rem;margin:0 0 .2rem}
.st-t{width:100%;border-collapse:collapse;font-size:.88rem}.st-t td,.st-t th{padding:.38rem 0;border-top:1px solid var(--line);text-align:right;font-variant-numeric:tabular-nums;vertical-align:top}
.st-t th{font-weight:500;color:var(--muted);font-size:.76rem;border-top:0}.st-t td:first-child,.st-t th:first-child{text-align:left;overflow-wrap:anywhere;padding-right:.8rem}
.st-f{display:grid;gap:.5rem;margin-top:.6rem}.st-f div{background:var(--accent-soft);border-radius:8px;position:relative;overflow:hidden;padding:.55rem .75rem;display:flex;justify-content:space-between;gap:1rem}
.st-f i{position:absolute;inset:0 auto 0 0;background:var(--accent);opacity:.22}.st-f span{position:relative}
</style>"""


def stats_key() -> str:
    path = os.environ.get(KEY_FILE_ENV)
    if path and Path(path).expanduser().is_file():
        key = Path(path).expanduser().read_text(encoding="utf-8").strip()
        return key if len(key) >= MIN_KEY else ""
    return admin_key()


def is_owner(request: Any) -> bool:
    key = stats_key()
    return bool(key) and any(valid(key, request.cookies.get(name, "")) for name in (COOKIE, ADMIN_COOKIE))


def render_login(wrong: bool = False) -> str:
    error = f'<p class="badge badge--danger" role="alert">{t("Chave errada.")}</p>' if wrong else ""
    return _layout("repository.best", f"""{FORM_STYLE}<section class="login"><h1>{t("Visitas")}</h1>{error}
<form method="post" action="/stats/login"><label for="key">{t("Chave do dono")}</label>
<input id="key" name="key" type="password" autocomplete="current-password" required>
<p><button class="btn" type="submit">{t("Entrar")}</button></p></form></section>""")


def _length(seconds: float) -> str:
    return f"{int(seconds) // 60} min {int(seconds) % 60:02d} s" if seconds >= 60 else f"{int(seconds)} s"


def _table(title: str, note: str, heads: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    """A small table. The cells arrive ready: whoever builds a row escapes it."""
    if not rows:
        return ""
    head = "".join(f'<th scope="col">{one}</th>' for one in heads)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    note = f'<p class="small muted">{note}</p>' if note else ""
    return (f'<section class="card"><h2>{title}</h2>{note}'
            f'<table class="st-t"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></section>')


def _search_link(query: str) -> str:
    return f'<a href="/search?q={quote(query, safe="")}">{_escape(query)}</a>'


def _project(name: str) -> str:
    return f'<a href="{_escape(_repo_path(name))}">{_escape(name)}</a>'


def _step(row: Mapping[str, Any]) -> str:
    """What one person did, in words."""
    detail = row["detail"]
    if row["name"] == "github":
        return t("abriu no GitHub: {what}", what=_escape(detail))
    if row["name"] == "copy":
        return t("copiou: {what}", what=_escape(detail))
    if row["name"] == "error":
        return t("viu um erro: {what}", what=_escape(detail))
    if row["path"] == "/search" and detail:
        return t("buscou: {what}", what=_search_link(detail))
    if row["path"] == "/compare" and detail:
        return t("comparou: {what}", what=_escape(detail))
    if visits.project_of(row["path"]):
        return t("viu o projeto: {what}", what=_escape(visits.project_of(row["path"])))
    return t("abriu a página: {what}", what=_escape(row["path"]))


def render_stats(seen: Mapping[str, Any]) -> str:
    sums, before, days = seen["sums"], seen["before"], seen["days"]
    answers = {"match": t("existe"), "fusion": t("fusão"), "gap": t("não existe"), "": ""}

    def change(key: str) -> str:
        """Against the same stretch of time, just before."""
        if not before:
            return ""
        old = before[key]
        if not old:
            return f'<span class="small muted">{t("antes: 0")}</span>'
        return f'<span class="small muted">{t("antes: {old}", old=_length(old) if key == "seconds" else number(int(old)))} ({(sums[key] - old) / old * 100:+.0f}%)</span>'

    cards = "".join(
        f'<div class="card"><span class="small muted">{label}</span><b>{_length(sums[key]) if key == "seconds" else number(int(sums[key]))}</b>{change(key)}</div>'
        for key, label in (("people", t("Pessoas")), ("visits", t("Visitas")), ("searches", t("Buscas")),
                           ("reached", t("Acharam algo")), ("seconds", t("Tempo por visita"))))
    top = max([slot["people"] for slot in seen["line"]] + [1])
    bars = "".join(f'<div title="{slot["label"]}: {slot["people"]}">{slot["people"] or ""}<i style="height:{slot["people"] / top * 85:.1f}%"></i></div>'
                   for slot in seen["line"])
    first, second, third = seen["funnel"]
    share = lambda part: f"{part / first * 100:.0f}%" if first else "0%"
    funnel = "".join(f'<div><i style="width:{part / first * 100 if first else 0:.1f}%"></i><span>{label}</span><span>{number(part)} · {share(part)}</span></div>'
                     for label, part in ((t("Entraram"), first), (t("Buscaram, abriram ou compararam um projeto"), second),
                                         (t("Foram ao GitHub ou copiaram o plano"), third)))
    chips = "".join(f'<a class="btn btn--sm{"" if days == one else " btn--ghost"}" href="/stats?days={one}"{" aria-current=page" if days == one else ""}>'
                    f'{t("Hoje") if one == 1 else t("{count} dias", count=one)}</a>' for one in PERIODS)
    agents = seen["agents"]
    tables = [
        _table(t("De onde vieram"), t("Ponha ?via=nome no fim do link que você divulga e o nome aparece aqui."),
               ("", t("visitas"), t("usaram"), t("acharam")),
               [(_escape(one["name"]) or t("direto ou desconhecido"), number(one["visits"]), number(one["looked"]), number(one["reached"])) for one in seen["sources"]]),
        _table(t("Pediram e não temos"), t("O que falta no catálogo."), ("", t("pessoas")),
               [(_search_link(one["query"]), number(one["people"])) for one in seen["missing"]]),
        _table(t("Respondemos e ninguém abriu"), t("A resposta pode estar errada. Confira."), ("", t("resposta"), t("pessoas")),
               [(_search_link(one["query"]), answers[one["answer"]], number(one["people"])) for one in seen["ignored"]]),
        _table(t("O que buscaram"), "", ("", t("resposta"), t("pessoas"), t("abriram")),
               [(_search_link(one["query"]), answers[one["answer"]], number(one["people"]), number(one["used"])) for one in seen["searches"]]),
        _table(t("Projetos"), "", ("", t("vistos"), t("foram ao GitHub")),
               [(_project(one["name"]), number(one["opened"]), number(one["out"])) for one in seen["projects"]]),
        _table(t("Comparações"), "", ("", t("vezes")), [(_escape(name), number(count)) for name, count in seen["compared"]]),
        _table(t("O que copiaram"), "", ("", t("vezes")), [(_escape(name), number(count)) for name, count in seen["copied"]]),
        _table(t("Páginas"), "", ("", t("vezes")), [(_escape(name), number(count)) for name, count in seen["pages"]]),
        _table(t("Países"), "", ("", t("pessoas")), [(_escape(name), number(count)) for name, count in seen["countries"]]),
        _table(t("Aparelhos"), "", ("", t("pessoas")),
               [({"mobile": t("celular"), "desktop": t("computador"), "tablet": "tablet"}.get(name, "?"), number(count)) for name, count in seen["devices"]]),
        _table(t("Agentes de IA"), t("Chamadas à API e ao MCP, de {count} origens.", count=agents["who"]), ("", t("vezes")),
               [(_escape(name), number(count)) for name, count in agents["paths"]]),
        _table(t("Erros na tela das pessoas"), t("Mande isto para quem conserta o site."), ("", t("vezes")),
               [(_escape(name), number(count)) for name, count in seen["errors"]]),
        _table(t("Agora há pouco"), "", ("", t("hora")),
               [(_step(row), datetime.fromtimestamp(row["at"], visits.ZONE).strftime("%H:%M" if days == 1 else "%d/%m %H:%M")) for row in seen["last"]]),
    ]
    empty = f'<p class="muted">{t("Ninguém ainda neste período.")}</p>' if not first else ""
    line = seen["line"]
    return _layout(t("Visitas"), f"""{STYLE}
<section><div class="st-top"><h1>{t("Visitas")}</h1><nav aria-label="{t("Período")}">{chips}</nav></div>
<p class="st-now">{t("Agora: {count} no site", count=f"<b>{seen['now']}</b>")}</p>
<div class="st-sums">{cards}</div>{empty}
<div class="card"><h2>{t("Pessoas por hora") if days == 1 else t("Pessoas por dia")}</h2>
<div class="st-line">{bars}</div><div class="st-axis"><span>{line[0]["label"]}</span><span>{line[-1]["label"]}</span></div></div>
<div class="card"><h2>{t("Funil")}</h2><div class="st-f">{funnel}</div></div></section>
<section class="st-grid">{"".join(tables)}</section>
<p class="small muted">{t("Horário de Brasília. Robôs, quem pede para não ser contado e você ficam de fora. Uma pessoa é contada de novo a cada dia, porque nada fica guardado sobre ela.")}</p>
""")


def register_stats(app: Any, render_page: Callable[..., Any], visitor_of: Callable[[Any], str]) -> None:
    """Add the counter and its page, when the server says where to write."""
    if not visits.enabled():
        return
    from fastapi import HTTPException, Request
    from fastapi.responses import HTMLResponse, RedirectResponse, Response
    from starlette.concurrency import run_in_threadpool

    store = visits.Visits(os.environ[visits.DB_PATH_ENV])
    app.state.visits = store
    app.add_middleware(visits.CountAgents, store=store)
    wrong_keys: list[float] = []

    async def body_of(request: Request, limit: int) -> bytes:
        """The body of a page of this site, and never a long one."""
        if request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
            raise HTTPException(status_code=403, detail="this belongs to the site")
        body = b""
        async for piece in request.stream():
            body += piece
            if len(body) > limit:
                raise HTTPException(status_code=413, detail="too much text")
        return body

    def private(response: Any) -> Any:
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Robots-Tag"] = "noindex"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        return response

    @app.post("/api/step", include_in_schema=False)
    async def step(request: Request) -> Any:
        """One step of a visit. The answer never says if it was counted."""
        said = visits.parse(await body_of(request, visits.MAX_BODY))
        if not visits.unwanted(request.headers) and not is_owner(request):
            try:
                await run_in_threadpool(
                    store.add, {**said, "name": said.get("name") if said.get("name") in visits.NAMES else ""},
                    address=visitor_of(request), agent=request.headers.get("user-agent", ""),
                    country=request.headers.get("cf-ipcountry", ""), own=request.headers.get("host", ""))
            except sqlite3.Error:
                pass  # A counter never shows an error to a reader.
        return Response(status_code=204)

    @app.get("/stats", response_class=HTMLResponse, include_in_schema=False)
    def stats(request: Request, days: int = 1) -> Any:
        if not stats_key():
            raise HTTPException(status_code=404)
        if not is_owner(request):
            return private(render_page(request, render_login))
        seen = visits.report(store, days if days in PERIODS else 1)
        response = private(render_page(request, lambda: render_stats(seen)))
        response.headers["Refresh"] = str(REFRESH_SECONDS)
        return response

    @app.post("/stats/login", include_in_schema=False)
    async def login(request: Request) -> Any:
        key, now = stats_key(), time.time()
        if not key:
            raise HTTPException(status_code=404)
        form = parse_qs((await body_of(request, visits.MAX_BODY)).decode("utf-8", "replace"), max_num_fields=5)
        wrong_keys[:] = [at for at in wrong_keys if at > now - 600]
        if len(wrong_keys) >= MAX_WRONG:
            raise HTTPException(status_code=429, detail="too many wrong keys: wait ten minutes")
        if not hmac.compare_digest(form.get("key", [""])[0].strip().encode(), key.encode()):
            wrong_keys.append(now)
            return private(render_page(request, lambda: render_login(True), 403))
        response = private(RedirectResponse("/stats", status_code=303))
        response.set_cookie(COOKIE, ticket(key, int(now) + COOKIE_SECONDS), max_age=COOKIE_SECONDS, path="/", httponly=True,
                            samesite="lax", secure=request.headers.get("x-forwarded-proto") == "https" or request.url.scheme == "https")
        return response
