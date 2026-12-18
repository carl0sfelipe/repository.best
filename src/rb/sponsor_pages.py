"""The pages of the sponsored first version: the offer, the build, the repository."""

from typing import TYPE_CHECKING, Any, Callable, Sequence
from urllib.parse import quote, urlencode

from . import kit
from .i18n import t
from .intent import Part
from .sponsor import Account, Build, Denied, from_environment, pack, public_url
from .templates import _escape, _layout, render_error

if TYPE_CHECKING:  # pragma: no cover
    from fastapi import FastAPI

SESSION_COOKIE, STATE_COOKIE = "rb_session", "rb_state"


def offer_url(query: str) -> str:
    return "/sponsor?" + urlencode({"q": query})


def offer_card(query: str) -> str:
    """The invitation inside the answer to a search."""
    return (
        f'<div class="card sponsor"><span class="badge badge--ok">{t("patrocinado pelo llms.surf")}</span>'
        f'<h3>{t("Ainda não achamos isso pronto. Seja o mantenedor da primeira versão.")}</h3>'
        f'<p>{t("A fábrica de software do llms.surf escreve a primeira versão, o projeto fica na sua conta do GitHub, e os tokens são por nossa conta.")}</p>'
        f'<a class="btn" href="{_escape(offer_url(query))}" rel="nofollow">{t("Criar a primeira versão de graça")}</a></div>'
    )


def reason_text(code: str) -> str:
    return {
        "used": t("Você já usou a sua primeira versão patrocinada dos últimos 30 dias."),
        "attempts": t("Foram tentativas demais hoje. Tente de novo amanhã."),
        "budget": t("O patrocínio de hoje acabou. Ele volta às 21h, no horário de Brasília."),
        "busy": t("Há outros projetos sendo escritos agora. Tente de novo em alguns minutos."),
        "new-account": t("Para evitar abuso, a sua conta do GitHub precisa ter pelo menos 30 dias."),
        "other-account": t("Você entrou no GitHub com outra conta. Use a mesma conta que pediu o projeto."),
        "github": t("O GitHub não criou o repositório. O projeto continua guardado: tente de novo ou baixe o arquivo."),
        "login": t("A entrada pelo GitHub não terminou. Tente de novo."),
        "exists": t("Já existe um projeto pronto para isso, então não faz sentido criar outro."),
    }.get(code, t("Não deu certo agora. Tente de novo."))


def _account_bar(account: Account) -> str:
    return (
        f'<div class="note small">{t("Você entrou como {login}.", login=_escape("@" + account.login))} '
        f'{t("Guardamos o seu nome do GitHub e os projetos que você criou aqui.")} '
        f'<button class="linklike" type="button" data-post="/sponsor/forget" data-sure="{_escape(t("Apagar mesmo? O que já está no seu GitHub continua lá."))}">'
        f'{t("Sair e apagar os meus dados")}</button></div>')


def render_offer(query: str, parts: Sequence[Part], account: Account | None, blocked: str, mine: Sequence[Build]) -> str:
    """What the person gets, and the one button that starts it."""
    rows = "".join(
        f"<li><strong>{_escape(kit.need_of(part))}</strong>: "
        + (_escape(part.repos[0]) if part.repos else t("a parte que falta")) + "</li>" for part in parts)
    if account is None:
        action = (
            f'<form method="post" action="/sponsor/login"><input type="hidden" name="q" value="{_escape(query)}">'
            f'<button class="btn" type="submit">{t("Entrar com o GitHub")}</button></form>'
            f'<p class="small muted">{t("Entrar só lê o seu perfil público. Ainda não tem conta? O GitHub cria uma de graça no mesmo caminho, mas ela precisa ter 30 dias para usar o patrocínio.")}</p>')
    elif blocked:
        action = f'<p class="note">{_escape(reason_text(blocked))}</p><p><a href="/search?q={quote(query, safe="")}">{t("Voltar e copiar o plano para fazer com o seu agente")}</a></p>'
    else:
        action = (
            f'<form data-build><input type="hidden" name="q" value="{_escape(query)}">'
            f'<label for="details"><strong>{t("Quer dar algum detalhe? (opcional)")}</strong></label>'
            f'<textarea id="details" name="details" rows="3" maxlength="600" placeholder="{_escape(t("Exemplo: uso Windows, e o resumo deve chegar às 18h."))}"></textarea>'
            f'<p class="small muted">{t("A fábrica do llms.surf usa um provedor externo de IA, que recebe o pedido e os detalhes. Não escreva senhas nem dados pessoais.")}</p>'
            f'<button class="btn" type="submit">{t("Criar a minha primeira versão")}</button>'
            '<p class="small" role="alert" data-problem></p></form>')
    earlier = "".join(
        f'<li><a href="/build/{_escape(build.id)}">{_escape(build.name or build.query)}</a></li>' for build in mine)
    history = f'<section><h2>{t("Seus projetos")}</h2><ul>{earlier}</ul></section>' if earlier else ""
    body = (
        f'<section><span class="badge badge--ok">{t("patrocinado pelo llms.surf")}</span>'
        f'<h1>{t("Seja o mantenedor da primeira versão")}</h1><p class="lead">“{_escape(query)}”</p></section>'
        f'<section class="paths"><div class="card"><h2>{t("O que você recebe")}</h2><ul>'
        f'<li>{t("Um projeto de código aberto com um caminho que vai do começo ao fim, instruções e testes.")}</li>'
        f'<li>{t("O repositório na sua conta do GitHub. Você manda nele.")}</li>'
        f'<li>{t("Os tokens por conta do llms.surf: uma primeira versão por pessoa a cada 30 dias.")}</li></ul>'
        f'<p class="small muted">{t("É uma primeira versão escrita por IA. Ninguém executa o código antes de entregar, então leia e teste antes de confiar nela. A licença é MIT.")}</p>'
        f'<p class="small muted">{t("Para melhorar a nossa biblioteca aberta de receitas, guardamos o pedido, o plano e os erros que a conferência achou, sem o seu nome e sem os detalhes que você escreveu. Uma pessoa revisa antes de publicar. Se você apagar os seus dados, isso some também.")}</p></div>'
        f'<div class="card"><h2>{t("O que ele vai juntar")}</h2><ul>{rows}</ul>{action}</div></section>'
        f'{history}{f"<section>{_account_bar(account)}</section>" if account else ""}{SCRIPT}')
    return _layout(t("Primeira versão patrocinada - repository.best"), body)


def render_build(build: Build, account: Account, problem: str = "") -> str:
    """One build: being written, ready, or not possible."""
    again = f'<p><a class="btn btn--ghost" href="{_escape(offer_url(build.query))}">{t("Tentar de novo")}</a></p>'
    warn = f'<p class="note" role="alert">{_escape(reason_text(problem))}</p>' if problem else ""
    if build.status == "working":
        stages = (("plan", t("Fazendo o plano")), ("write", t("Escrevendo os arquivos")), ("review", t("Revisando o que escreveu")))
        now = [stage for stage, _ in stages].index(build.stage)
        rows = "".join(
            f'<li class="{"is-done" if n < now else "is-now" if n == now else ""}">{label}</li>' for n, (_, label) in enumerate(stages))
        main = (
            f'<h1>{t("Escrevendo a sua primeira versão")}</h1><p class="lead">“{_escape(build.query)}”</p>'
            f'<ol class="stages" role="status" data-watch="{_escape(build.stage)}">{rows}</ol>'
            f'<p class="small muted">{t("Leva alguns minutos. Você pode fechar esta página e voltar depois: o endereço é o mesmo.")}</p>')
    elif build.status == "refused":
        main = f'<h1>{t("Este projeto não vai ser criado")}</h1><p>{_escape(build.reason)}</p><p>{t("O seu patrocínio continua disponível para outra ideia.")}</p>'
    elif build.status == "failed":
        main = f'<h1>{t("A primeira versão não ficou boa")}</h1><p>{t("O que a IA escreveu não passou na nossa conferência, então não vamos entregar. O seu patrocínio não foi gasto.")}</p>{again}'
    else:
        files = "".join(
            f'<details class="brief"><summary><code>{_escape(path)}</code></summary><pre>{_escape(content)}</pre></details>'
            for path, content in sorted(build.files.items(), key=lambda item: (item[0] != "README.md", item[0])))
        download = f'<a class="btn btn--ghost" href="/build/{_escape(build.id)}.zip">{t("Baixar os arquivos")}</a>'
        if build.repo and build.repo != "...":
            url = f"https://github.com/{build.repo}"
            action = (
                f'<div class="card sponsor"><h2>{t("Está no ar, e é seu")}</h2>'
                f'<p><a href="{_escape(url)}">{_escape(build.repo)}</a></p><ol class="do">'
                f'<li><a class="btn" href="{_escape(url)}" target="_blank" rel="noopener">{t("Abrir o meu repositório")}</a></li>'
                f'<li><a class="btn btn--ghost" href="{_escape(kit.announce_url(build.query, build.repo))}" target="_blank" rel="noopener">{t("Avisar no mural que é você")}</a></li></ol>'
                f'<p class="small muted">{t("Já devolvemos ao GitHub a permissão que você deu.")}</p></div>')
        else:
            action = (
                f'<div class="card sponsor"><h2>{t("Pronto. Agora leve para o seu GitHub")}</h2>'
                f'<form method="post" action="/build/{_escape(build.id)}/publish"><button class="btn" type="submit">{t("Criar o repositório na minha conta")}</button> {download}</form>'
                f'<p class="small muted">{t("O GitHub vai pedir permissão para os seus repositórios públicos, porque não existe uma menor para isso. Usamos uma vez, para criar este, e devolvemos na hora. Se preferir não dar, baixe os arquivos.")}</p></div>')
        main = (
            f'<h1>{_escape(build.name)}</h1><p class="lead">{_escape(build.summary)}</p>{action}'
            f'<p class="note">{t("Escrito por IA e ainda não executado por ninguém. Siga o README, rode os testes e só depois confie nele.")}</p>'
            f'<h2>{t("Leia antes")}</h2>{files}')
    return _layout(t("Sua primeira versão - repository.best"), f"<section>{warn}{main}</section><section>{_account_bar(account)}</section>{SCRIPT}")


SCRIPT = """<script>
(function () {
  function post(url, body) {
    return fetch(url, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body || {})})
      .then(function (answer) { return answer.json(); });
  }
  document.addEventListener('submit', function (event) {
    var form = event.target;
    if (!form.matches('[data-build]')) { return; }
    event.preventDefault();
    var button = form.querySelector('button'), problem = form.querySelector('[data-problem]');
    button.disabled = true; problem.textContent = '';
    post('/api/build' + location.search.replace(/[?&]q=[^&]*/, '?'), {q: form.q.value, details: form.details.value}).then(function (data) {
      if (data.url) { location.href = data.url; return; }
      problem.textContent = data.problem; button.disabled = false;
    }).catch(function () { button.disabled = false; });
  });
  document.addEventListener('click', function (event) {
    var button = event.target.closest('[data-post]');
    if (!button || !confirm(button.getAttribute('data-sure'))) { return; }
    post(button.getAttribute('data-post')).then(function () { location.href = '/'; });
  });
  var watch = document.querySelector('[data-watch]');
  if (watch) {
    setInterval(function () {
      fetch('/api/build/' + location.pathname.split('/').pop()).then(function (answer) { return answer.json(); })
        .then(function (data) { if (data.stage !== watch.getAttribute('data-watch') || data.status !== 'working') { location.reload(); } })
        .catch(function () {});
    }, 4000);
  }
})();
</script>"""


def register_sponsor(app: "FastAPI", find: Callable[[str, str], Any], page: Callable[..., Any], language_of: Callable[[Any], str]) -> bool:
    """Add the routes, when the owner set the keys. `find` answers a search
    without calling the model. Says whether the offer is on."""
    from fastapi import HTTPException, Request
    from fastapi.responses import JSONResponse, RedirectResponse, Response

    sponsor = from_environment()
    if sponsor is None:
        return False
    secure = public_url().startswith("https://")

    def keep(response: Any, name: str, value: str, seconds: int) -> None:
        response.set_cookie(name, value, max_age=seconds, path="/", httponly=True, samesite="lax", secure=secure)

    def who(request: Request) -> Account | None:
        return sponsor.account(request.cookies.get(SESSION_COOKIE))

    def same_site(request: Request) -> None:
        if request.headers.get("sec-fetch-site", "same-origin") != "same-origin":
            raise HTTPException(status_code=403, detail="this endpoint serves the pages of the site")

    def trouble(request: Request, code: str) -> Any:
        return page(request, lambda: render_error(t("Não foi desta vez"), reason_text(code)), status_code=400)

    def asked(text: Any) -> str:
        return " ".join(str(text or "").split())[:300]

    def to_github(query: str, build: str = "") -> Any:
        state, url = sponsor.begin(query, build)
        response = RedirectResponse(url, status_code=303)
        keep(response, STATE_COOKIE, state, 900)
        return response

    @app.get("/sponsor", include_in_schema=False)
    def offer(request: Request, q: str = "") -> Any:
        query = asked(q)
        if not query:
            return RedirectResponse("/", status_code=303)
        result = find(query, language_of(request))
        if result.verdict == "MATCH":
            return RedirectResponse("/search?q=" + quote(query, safe=""), status_code=303)
        account = who(request)
        blocked = sponsor.may_start(account) if account else ""
        parts = result.parts or (Part(query, query),)
        response = page(request, lambda: render_offer(query, parts, account, blocked, sponsor.builds(account) if account else ()))
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.post("/sponsor/login", include_in_schema=False)
    async def login(request: Request) -> Any:
        from urllib.parse import parse_qs

        same_site(request)
        body = (await request.body())[:4000].decode("utf-8", "replace")
        return to_github(asked(parse_qs(body).get("q", [""])[0]))

    @app.get("/sponsor/callback", include_in_schema=False)
    def callback(request: Request, state: str = "", code: str = "") -> Any:
        # The state must come back to the browser that left with it.
        if not state or not code or request.cookies.get(STATE_COOKIE) != state:
            return trouble(request, "login")
        import httpx

        try:
            token, query, build = sponsor.finish(state, code, who(request))
        except Denied as exc:
            return trouble(request, exc.code)
        except (httpx.HTTPError, KeyError, ValueError):
            return trouble(request, "login")
        response = RedirectResponse(f"/build/{build}" if build else offer_url(query), status_code=303)
        response.delete_cookie(STATE_COOKIE, path="/")
        if token:
            keep(response, SESSION_COOKIE, token, 30 * 86400)
        return response

    @app.post("/sponsor/forget", include_in_schema=False)
    def forget(request: Request) -> Any:
        same_site(request)
        account = who(request)
        if account:
            sponsor.forget(account)
        response = JSONResponse({"ok": True})
        response.delete_cookie(SESSION_COOKIE, path="/")
        return response

    @app.post("/api/build", include_in_schema=False)
    def start(request: Request, body: dict[str, Any]) -> dict[str, Any]:
        same_site(request)
        language, account, query = language_of(request), who(request), asked(body.get("q"))
        if account is None or not query:
            return {"problem": reason_text("login")}
        result = find(query, language)
        if result.verdict == "MATCH":
            return {"problem": reason_text("exists")}
        pieces = [f"- {part.en}: " + (", ".join(part.repos) if part.repos else "nobody does it, this is what to write")
                  for part in result.parts]
        try:
            build = sponsor.start(account, query, str(body.get("details") or ""), pieces, language)
        except Denied as exc:
            return {"problem": reason_text(exc.code)}
        return {"url": f"/build/{build}"}

    def mine(request: Request, build: str) -> tuple[Build, Account]:
        account = who(request)
        found = sponsor.build(build, account)
        if found is None or account is None:
            raise HTTPException(status_code=404, detail="unknown build")
        return found, account

    @app.get("/api/build/{build}", include_in_schema=False)
    def status(request: Request, build: str) -> dict[str, str]:
        found, _ = mine(request, build)
        return {"status": found.status, "stage": found.stage}

    @app.get("/build/{build}.zip", include_in_schema=False)
    def download(request: Request, build: str) -> Any:
        found, _ = mine(request, build)
        if found.status != "done":
            raise HTTPException(status_code=404, detail="not ready")
        return Response(pack(found), media_type="application/zip", headers={
            "Content-Disposition": f'attachment; filename="{found.name}.zip"', "Cache-Control": "no-store"})

    @app.get("/build/{build}", include_in_schema=False)
    def build_page(request: Request, build: str) -> Any:
        found, account = mine(request, build)
        response = page(request, lambda: render_build(found, account))
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.post("/build/{build}/publish", include_in_schema=False)
    def publish(request: Request, build: str) -> Any:
        same_site(request)
        found, _ = mine(request, build)
        if found.status != "done" or found.repo:
            return RedirectResponse(f"/build/{build}", status_code=303)
        return to_github(found.query, build)

    return True
