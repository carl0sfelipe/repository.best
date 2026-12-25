"""The page where anybody suggests a repository, and the page where the owner
decides. The decision page exists only when an admin key is configured."""

import hashlib
import hmac
import os
import time
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence
from urllib.parse import parse_qs

from . import models, suggestions as queue, vault
from .i18n import category_label, t
from .templates import _date, _escape, _layout, _license_text, _repo_path, _thousands
from .models import DAILY_TOKENS

COOKIE = "rb_admin"
COOKIE_SECONDS = 60 * 60 * 24 * 60
KEY_FILE_ENV = "RB_ADMIN_KEY_FILE"
MIN_KEY = 20
MAX_BODY = 20_000
# Wrong keys accepted in ten minutes, from everybody together.
MAX_WRONG = 20

STYLE = """<style>
.sug textarea{border-color:var(--line);background:var(--surface);min-height:8rem}
.sug .flow{display:grid;gap:.6rem;padding:0;list-style:none;counter-reset:s}
.rev{margin:.8rem 0}.rev h3{margin:0;overflow-wrap:anywhere}.rev p{margin:.45rem 0}
.rev .row{display:flex;flex-wrap:wrap;gap:.6rem;align-items:end;margin-top:.8rem}
.rev label{display:grid;gap:.2rem;font-size:.82rem;color:var(--muted);flex:1 1 9rem}
.rev input,.login input{font:inherit;font-size:16px;color:var(--ink);background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:.55rem .7rem;width:100%;box-sizing:border-box}
.rev .btn{min-height:44px;flex:1 1 7rem;justify-content:center}
.rev ul{margin:.4rem 0;padding-left:1.1rem}
</style>"""


def admin_key() -> str:
    """The key of the owner, or nothing when the page is off."""
    path = os.environ.get(KEY_FILE_ENV)
    if not path or not Path(path).expanduser().is_file():
        return ""
    key = Path(path).expanduser().read_text(encoding="utf-8").strip()
    return key if len(key) >= MIN_KEY else ""


def ticket(key: str, until: int) -> str:
    """What the cookie holds: a date signed with the key, never the key."""
    return f"{until}.{hmac.new(key.encode(), f'review:{until}'.encode(), hashlib.sha256).hexdigest()}"


def valid(key: str, cookie: str) -> bool:
    until = cookie.partition(".")[0]
    return bool(key) and until.isascii() and until.isdigit() and len(until) < 12 and int(until) > time.time() and hmac.compare_digest(
        ticket(key, int(until)).encode(), cookie.encode())


def _states() -> dict[str, str]:
    return {
        queue.NEW: t("na fila da triagem"), queue.SORTED: t("esperando a decisão do dono"),
        queue.APPROVED: t("aprovado, coletando os números"), queue.LIVE: t("no catálogo"),
        queue.REFUSED: t("não entrou"), queue.CLOSED: t("não entrou"),
    }


def render_suggest(message: str = "", results: Sequence[tuple[str, str]] = (), wrong: Sequence[str] = (), text: str = "") -> str:
    """The form, and what happened to the links that were just sent."""
    states = _states()
    lines = "".join(
        f'<li><a href="{_repo_path(repo)}">{_escape(repo)}</a>: {t("já está no catálogo")}</li>' if state == "known"
        else f"<li>{_escape(repo)}: {_escape(states[state])}</li>" for repo, state in results)
    lines += "".join(f'<li>{_escape(piece)}: {t("não é um endereço de repositório do GitHub")}</li>' for piece in wrong)
    note = ""
    if message or lines:
        note = f'<div class="note" role="status"><strong>{_escape(message)}</strong><ul>{lines}</ul></div>'
    body = f"""{STYLE}
<section class="sug">
<h1>{t("Sugira um projeto")}</h1>
<p class="lead">{t("Cole o link de um projeto open source que substitui um produto pago. Não precisa de conta.")}</p>
{note}
<form method="post" action="/suggest">
<label for="links"><strong>{t("Links do GitHub, um em cada linha")}</strong></label>
<textarea id="links" name="links" required maxlength="8000" spellcheck="false" autocapitalize="off" placeholder="https://github.com/owner/project">{_escape(text)}</textarea>
<button class="btn" type="submit">{t("Enviar sugestão")}</button>
</form>
</section>
<section class="sug">
<h2>{t("O que acontece depois")}</h2>
<ol>
<li>{t("Uma IA lê a página do projeto e diz o que ele faz e qual produto substitui. Ela usa um provedor externo e só recebe o que já é público no GitHub.")}</li>
<li>{t("Uma pessoa decide se ele entra.")}</li>
<li>{t("Os números e os gráficos são coletados no GitHub, e o projeto aparece na busca.")}</li>
</ol>
<p class="small muted">{t("Cada pessoa pode enviar até {count} links por dia.", count=queue.PER_VISITOR)}</p>
</section>
"""
    return _layout(t("Sugira um projeto - repository.best"), body,
                   description=t("Cole o link de um projeto open source que substitui um produto pago. Não precisa de conta."))


def render_login(wrong: bool = False) -> str:
    error = f'<p class="badge badge--danger" role="alert">{t("Chave errada.")}</p>' if wrong else ""
    return _layout("repository.best", f"""{STYLE}<section class="login"><h1>{t("Aprovar sugestões")}</h1>{error}
<form method="post" action="/review/login"><label for="key">{t("Chave do dono")}</label>
<input id="key" name="key" type="password" autocomplete="current-password" required>
<p><button class="btn" type="submit">{t("Entrar")}</button></p></form></section>""")


def _button(action: str, label: str, ghost: bool = False) -> str:
    return f'<button class="btn{" btn--ghost" if ghost else ""}" name="action" value="{action}">{label}</button>'


def _card(row: Mapping[str, Any]) -> str:
    """One sorted suggestion, with the two decisions."""
    facts, advice = row["facts"], row["advice"]
    verdict = {"add": ("ok", t("a IA recomenda")), "doubt": ("warn", t("a IA tem dúvida")),
               "refuse": ("danger", t("a IA não recomenda"))}[advice["verdict"]]
    warnings = "".join(f"<li>{_escape(line)}</li>" for line in advice["warnings"])
    times = f'<span class="badge">{t("sugerido {count} vezes", count=row["times"])}</span>' if row["times"] > 1 else ""
    origin = {queue.MACHINE: t("achado pela nossa busca"), queue.AGENT: t("sugerido por um agente")}.get(row["origin"], "")
    origin = f'<span class="badge">{origin}</span>' if origin else ""
    wanted = f'<p class="small">{t("Alguém pediu:")} {_escape(row["wanted"])}</p>' if row["wanted"] else ""
    return f"""<form class="card rev" method="post" action="/review">
<h3><a href="https://github.com/{_escape(facts["full_name"])}" target="_blank" rel="noopener">{_escape(facts["full_name"])}</a></h3>
<p>{_escape(advice["what"] or facts["description"])}</p>
<div class="meta"><span class="badge badge--{verdict[0]}">{verdict[1]}</span>
<span class="badge">{t("{stars} estrelas", stars=_thousands(facts["stars"]))}</span>
<span class="badge">{_escape(_license_text(facts["license_spdx"]))}</span>
<span class="badge">{t("última mudança em {date}", date=_escape(_date(facts["pushed_at"])))}</span>{times}{origin}</div>{wanted}
<p class="small">{_escape(advice["why"])}</p>{f'<ul class="small">{warnings}</ul>' if warnings else ""}
<input type="hidden" name="repo" value="{_escape(row["repo"])}">
<div class="row"><label>{t("Substitui")}<input name="replaces" value="{_escape(row["replaces"])}" maxlength="60"></label>
<label>{t("Categoria")}<input name="category" value="{_escape(row["category"])}" maxlength="24" list="cats" autocapitalize="off"></label></div>
<div class="row">{_button("approve", t("Aprovar"))}{_button("refuse", t("Recusar"), True)}</div></form>"""


def _small(row: Mapping[str, Any], action: str = "", label: str = "") -> str:
    button = _button(action, label, True) if action else ""
    reason = f'<p class="small muted">{_escape(row["reason"])}</p>' if row["reason"] else ""
    return (f'<form class="card rev" method="post" action="/review"><strong>{_escape(row["repo"])}</strong>{reason}'
            f'<input type="hidden" name="repo" value="{_escape(row["repo"])}">{f"<div class=row>{button}</div>" if button else ""}</form>')


def render_review(store: queue.Suggestions, categories: Sequence[str], message: str = "") -> str:
    """The desk of the owner: what waits, what is running, what is done."""
    waiting, counts = store.listed(queue.SORTED), store.counts()
    used, calls = store.spent()
    usd, _ = store.spent_usd()
    looking = "".join(
        f'<li>{_escape(gap["wanted"])} <span class="muted">{t("na fila") if gap["status"] == queue.NEW else t("achou {count}", count=gap["found"])}'
        f'{": " + _escape(gap["reason"]) if gap["reason"] else ""}</span></li>' for gap in store.gaps())
    looking = f'<section><h2>{t("Pedidos que o catálogo não atende")}</h2><ul class="small">{looking}</ul></section>' if looking else ""

    def section(title: str, status: str, action: str = "", label: str = "", stuck: bool = False) -> str:
        rows = store.listed(status, 30, newest=True)
        if not rows:
            return ""
        cards = "".join(
            _small(row, "retry", t("Tentar de novo")) if stuck and row["tries"] >= queue.MAX_TRIES
            else _small(row, action, label) for row in rows)
        return f"<section><h2>{title} ({counts.get(status, 0)})</h2>{cards}</section>"

    body = f"""{STYLE}
<section><h1>{t("Aprovar sugestões")}</h1>
{f'<div class="note" role="status">{_escape(message)}</div>' if message else ""}
<p class="small muted">{t("Triagem de hoje: {used} de {limit} tokens, em {calls} leituras.", used=_thousands(used), limit=_thousands(DAILY_TOKENS), calls=calls)} {t("Reserva no DeepSeek: US$ {spent} de US$ {ceiling}.", spent=f"{usd:.2f}", ceiling=f"{models.DEEPSEEK_DAILY_USD:.2f}")} <a href="/suggest">{t("Sugerir projetos")}</a></p>
<h2>{t("Esperando você")} ({counts.get(queue.SORTED, 0)})</h2>
{"".join(map(_card, waiting)) or f'<p class="muted">{t("Nada para decidir agora.")}</p>'}
<datalist id="cats">{"".join(f'<option value="{_escape(name)}">{_escape(category_label(name))}</option>' for name in categories)}</datalist>
</section>
{section(t("Coletando os números"), queue.APPROVED, stuck=True)}
{section(t("Na fila da triagem"), queue.NEW, stuck=True)}
{section(t("No catálogo"), queue.LIVE, "remove", t("Tirar do catálogo"))}
{section(t("Recusados por você"), queue.REFUSED, "reopen", t("Decidir de novo"))}
{section(t("Fechados pela conferência"), queue.CLOSED)}
{looking}
{_keys()}
"""
    return _layout(t("Aprovar sugestões"), body)


def _keys() -> str:
    """The keys of the service. A field is always empty: a key never comes back."""
    rows = ""
    for name, label, note in (
        ("github", t("Token do GitHub"), t("Só leitura. Usado para coletar os números e os gráficos.")),
        ("zai", t("Chave da Z.AI"), t("A primeira escolha na busca e na triagem, com o GLM 5.3 Flash.")),
        ("deepseek", t("Chave do DeepSeek"), t("A reserva: responde quando a Z.AI falha ou chega ao limite do dia.")),
    ):
        saved = vault.since(name)
        state = (f'<span class="badge badge--ok">{t("salva em {date}", date=_escape(_date(saved)))}</span>' if saved
                 else f'<span class="badge badge--warn">{t("falta")}</span>')
        rows += f"""<form class="card rev" method="post" action="/review/keys" autocomplete="off">
<strong>{label}</strong> {state}<p class="small muted">{note}</p><input type="hidden" name="name" value="{name}">
<div class="row"><label>{t("Colar uma chave nova")}<input name="key" type="password" autocomplete="off" required maxlength="220"></label>
<button class="btn">{t("Testar e salvar")}</button></div></form>"""
    return f'<section><h2>{t("Chaves")}</h2><p class="small muted">{t("Uma chave salva nunca aparece de novo. Para trocar, cole a nova.")}</p>{rows}</section>'


def save_key(form: Mapping[str, str]) -> str:
    """Save one key. Returns what to say about it, without the key."""
    name = form.get("name", "")
    if name not in vault.NAMES:
        return ""
    try:
        vault.save(name, form.get("key", ""))
    except vault.BadKey as error:
        if str(error) == "refused":
            return t("O GitHub não aceitou este token. A chave antiga continua valendo.")
        return t("Isto não parece um token do GitHub só de leitura: ele começa com github_pat_.") if name == "github" else t(
            "Isto não parece uma chave.")
    if name == "github":
        return t("O GitHub aceitou o token, e ele foi salvo.")
    problem = models.probe(name)
    return t("A chave foi salva, mas o teste falhou: {problem}", problem=problem) if problem else t(
        "A chave foi salva e respondeu ao teste.")


def decide(store: queue.Suggestions, form: Mapping[str, str]) -> str:
    """One decision of the owner. Returns what to say about it."""
    from .triage import _CATEGORY_RE, _line, is_piece

    repo, action = form.get("repo", ""), form.get("action", "")
    if action == "approve":
        replaces, category = _line(form.get("replaces"), 60), form.get("category", "").strip().lower()
        if is_piece(category):
            replaces = ""  # A piece replaces nothing by itself.
        if not _CATEGORY_RE.fullmatch(category) or (len(replaces) < 2 and not is_piece(category)):
            return t("Falta dizer o produto que ele substitui e a categoria.")
        done = store.move(repo, queue.SORTED, queue.APPROVED, replaces=replaces, category=category)
        return t("{repo} foi aprovado. A coleta começa agora.", repo=repo) if done else t("Isto já foi decidido.")
    moves = {
        "refuse": (queue.SORTED, queue.REFUSED, t("{repo} foi recusado.", repo=repo)),
        "remove": (queue.LIVE, queue.REFUSED, t("{repo} saiu do catálogo.", repo=repo)),
        "reopen": (queue.REFUSED, queue.SORTED, t("{repo} voltou para a lista.", repo=repo)),
    }
    if action == "retry":
        store.retry(repo)
        return t("{repo} vai ser tentado de novo.", repo=repo)
    if action not in moves:
        return ""
    before, after, said = moves[action]
    return said if store.move(repo, before, after) else t("Isto já foi decidido.")


def register_suggestions(app: Any, store: queue.Suggestions, render_page: Callable[..., Any],
                         use_language: Callable[[Any], str], visitor_of: Callable[[Any], str]) -> None:
    """The routes of the two pages."""
    from fastapi import HTTPException, Request
    from fastapi.responses import HTMLResponse, RedirectResponse
    from starlette.concurrency import run_in_threadpool

    from .mcp_server import load_catalog

    wrong_keys: list[float] = []

    async def form_of(request: Request) -> dict[str, str]:
        """A form of this site. Another site cannot send it in our name."""
        if request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
            raise HTTPException(status_code=403, detail="this form belongs to the site")
        body = b""
        async for piece in request.stream():
            body += piece
            if len(body) > MAX_BODY:
                raise HTTPException(status_code=413, detail="too much text")
        return {key: values[0] for key, values in parse_qs(body.decode("utf-8", "replace"), max_num_fields=20).items()}

    def private(response: Any) -> Any:
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Robots-Tag"] = "noindex"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        return response

    def allowed(request: Request) -> bool:
        key = admin_key()
        if not key:
            raise HTTPException(status_code=404)
        return valid(key, request.cookies.get(COOKIE, ""))

    @app.get("/suggest", response_class=HTMLResponse, include_in_schema=False)
    def suggest_page(request: Request) -> Any:
        """The form for anybody who knows a project."""
        return render_page(request, render_suggest)

    @app.post("/suggest", response_class=HTMLResponse, include_in_schema=False)
    async def suggest(request: Request) -> Any:
        text = (await form_of(request)).get("links", "")

        def work() -> Any:
            use_language(request)
            repos, wrong = queue.parse_links(text)
            if len(repos) > queue.MAX_LINKS:
                return render_page(request, lambda: render_suggest(
                    t("São links demais. Envie até {count} de cada vez.", count=queue.MAX_LINKS), text=text), 400)
            if not repos:
                return render_page(request, lambda: render_suggest(
                    t("Nenhum link de repositório foi encontrado."), wrong=wrong[:10], text=text), 400)
            known = {str(repo["full_name"]).lower(): str(repo["full_name"]) for repo in load_catalog().repos}
            fresh = [repo for repo in repos if repo.lower() not in known]
            try:
                store.add(fresh, visitor_of(request), trusted=valid(admin_key(), request.cookies.get(COOKIE, "")))
            except queue.TooMany:
                return render_page(request, lambda: render_suggest(
                    t("O limite de sugestões de hoje acabou. Volte amanhã."), text=text), 429)
            results = [(known[repo.lower()], "known") if repo.lower() in known
                       else (repo, (store.get(repo) or {"status": queue.NEW})["status"]) for repo in repos]
            return render_page(request, lambda: render_suggest(t("Recebido. Obrigado!"), results, wrong[:10]))

        return await run_in_threadpool(work)

    @app.get("/review", response_class=HTMLResponse, include_in_schema=False)
    def review_page(request: Request) -> Any:
        if not allowed(request):
            return private(render_page(request, render_login))
        categories = sorted({str(repo.get("category")) for repo in load_catalog().repos})
        return private(render_page(request, lambda: render_review(store, categories)))

    @app.post("/review/keys", response_class=HTMLResponse, include_in_schema=False)
    @app.post("/review", response_class=HTMLResponse, include_in_schema=False)
    async def review(request: Request) -> Any:
        if not allowed(request):
            return private(RedirectResponse("/review", status_code=303))
        form = await form_of(request)

        def work() -> Any:
            use_language(request)
            said = save_key(form) if request.url.path.endswith("/keys") else decide(store, form)
            categories = sorted({str(repo.get("category")) for repo in load_catalog().repos})
            return private(render_page(request, lambda: render_review(store, categories, said)))

        return await run_in_threadpool(work)

    @app.post("/review/login", include_in_schema=False)
    async def login(request: Request) -> Any:
        allowed(request)
        form, key, now = await form_of(request), admin_key(), time.time()
        wrong_keys[:] = [at for at in wrong_keys if at > now - 600]
        if len(wrong_keys) >= MAX_WRONG:
            raise HTTPException(status_code=429, detail="too many wrong keys: wait ten minutes")
        if not hmac.compare_digest(form.get("key", "").strip().encode(), key.encode()):
            wrong_keys.append(now)
            return private(render_page(request, lambda: render_login(True), 403))
        response = private(RedirectResponse("/review", status_code=303))
        response.set_cookie(COOKIE, ticket(key, int(now) + COOKIE_SECONDS), max_age=COOKIE_SECONDS, path="/",
                            httponly=True, samesite="strict", secure=request.headers.get("x-forwarded-proto") == "https"
                            or request.url.scheme == "https")
        return response
