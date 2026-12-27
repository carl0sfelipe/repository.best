"""The door for coding agents: how to connect, and what they can ask.

The home shows the commands; /agents has the whole page.
"""

import json
from typing import Any, Mapping

from .i18n import t
from .templates import _escape, _layout, og_image_url

NAME = "repository-best"

TOOLS = (
    ("search_repositories(query, limit)", "Acha projetos por intenção, por produto pago ou por nome. Responde MATCH, FUSION ou GAP."),
    ("get_repository_health(repo)", "O raio-X completo de um projeto: ritmo, fila, tempo até o merge, concentração e licença."),
    ("compare_repositories(repos)", "Dois ou três projetos lado a lado, quem lidera cada número e o link da página."),
    ("list_fusions(query)", "Receitas para juntar projetos quando um só não resolve."),
    ("list_pre_fusions(query)", "Estudos prontos que dizem se vale usar, completar, juntar ou criar do zero."),
    ("list_unanswered(limit)", "O que as pessoas procuraram e ainda não existe aqui."),
    ("suggest_repository(repository)", "Põe um projeto na fila de revisão do catálogo."),
)

ASKS = (
    "Preciso de uma alternativa ao Notion para o meu servidor. Consulte o repository.best, compare as duas melhores e diga qual você escolheria e por quê.",
    "Antes de escrever esta parte do zero, procure no repository.best um projeto aberto que já faça isso.",
    "Veja no repository.best a saúde dos projetos de que este código depende e avise quais estão parando.",
)


def commands(base_url: str) -> tuple[tuple[str, str, str], ...]:
    """How to connect each client: its name, where it goes, and the text."""
    url = f"{base_url}/mcp"
    return (
        ("Claude Code", t("No terminal"), f"claude mcp add --scope user --transport http {NAME} {url}"),
        ("Codex", t("No terminal"), f"codex mcp add {NAME} --url {url}"),
        ("Cursor", t("Em ~/.cursor/mcp.json, ou no JSON de outro cliente MCP"),
         json.dumps({"mcpServers": {NAME: {"url": url}}}, indent=2)),
    )


def _box(title: str, where: str, text: str) -> str:
    return (
        f'<div class="card connect"><h3>{_escape(title)}</h3><p class="small muted">{_escape(where)}</p><pre{" class=\"lines\"" if chr(10) in text else ""}><code>{_escape(text)}</code></pre>'
        f'<button class="btn btn--sm" type="button" data-copy="{_escape(text)}" data-toast="{_escape(t("Comando copiado"))}" '
        f'aria-label="{_escape(t("Copiar para {name}", name=title))}">{t("Copiar")}</button></div>')


def connect(base_url: str) -> str:
    """The commands, one for each client, and the plain addresses."""
    return (
        f'<div class="connects">{"".join(_box(*one) for one in commands(base_url))}</div>'
        f'<p class="small muted">{t("Sem conta e sem chave. Para ler sem MCP:")} <a href="/llms.txt">llms.txt</a> {t("e")} <a href="/docs">{t("API com documentação")}</a>.</p>')


def pillars() -> str:
    """The three reasons to ask here and not from memory."""
    three = (
        (t("Dados depois do corte do treino"), t("Estrelas e commits das últimas semanas, lidos do GitHub. Cada raio-X diz o dia em que foi medido.")),
        (t("Raio-X de engenharia"), t("Ritmo de commits, fila de pull requests, tempo até o merge e quanto o projeto depende de uma pessoa só.")),
        (t("Fusões"), t("Quando nenhum projeto resolve sozinho, o catálogo mostra as peças para combinar.")),
    )
    return '<div class="connects">' + "".join(
        f'<div class="card pillar"><h3>{title}</h3><p class="muted">{text}</p></div>' for title, text in three) + "</div>"


def home_section(base_url: str) -> str:
    return f"""
<section id="agents">
<div class="section-head"><h2>{t("Ligue no seu agente")}</h2><a href="/agents">{t("Ver as ferramentas")}</a></div>
{connect(base_url)}
{pillars()}
</section>
"""


def _check() -> str:
    """How to see that it is connected."""
    return "".join(
        f'<div class="card connect"><h3>{client}</h3><pre><code>{command}</code></pre>'
        f'<button class="btn btn--ghost btn--sm" type="button" data-copy="{command}" data-toast="{_escape(t("Comando copiado"))}">{t("Copiar")}</button></div>'
        for client, command in (("Claude Code", "claude mcp list"), ("Codex", "codex mcp list")))


def render_agents(base_url: str, example: Mapping[str, Any] | None = None) -> str:
    """The page of the MCP server. `example` is a real answer of the tool."""
    sample = ""
    if example:
        sample = (
            f'<h3 class="sample">{t("O que o seu agente recebe")}</h3>'
            f'<p class="small muted">{t("Resposta de get_repository_health, com os campos principais. A data da medição vem junto:")}</p>'
            f"<pre><code>{_escape(json.dumps(example, indent=2, ensure_ascii=False))}</code></pre>")
    tools = "".join(f"<dt><code>{_escape(name)}</code></dt><dd>{_escape(t(what))}</dd>" for name, what in TOOLS)
    asks = "".join(
        f'<div class="card connect"><p>{_escape(t(ask))}</p><button class="btn btn--ghost btn--sm" type="button" data-copy="{_escape(t(ask))}" '
        f'data-toast="{_escape(t("Texto copiado"))}">{t("Copiar")}</button></div>' for ask in ASKS)
    config = f'[mcp_servers.{NAME}]\nurl = "{base_url}/mcp"'
    title = t("Para agentes de código")
    lead = t("Seu agente escolhe projetos pelo que leu até o corte do treino. Aqui ele confere se o projeto ainda anda, se responde a quem contribui e se depende de uma pessoa só.")
    body = f"""
<section>
<h1>{title}</h1>
<p class="lead">{lead}</p>
{connect(base_url)}
<details class="brief"><summary>{t("Codex pelo config.toml")}</summary><pre>{_escape(config)}</pre></details>
</section>
<section>
<h2>{t("Testar a conexão em 5 segundos")}</h2>
<p class="muted">{t("Rode o comando do seu cliente. O nome {name} precisa aparecer na lista.", name=NAME)}</p>
<div class="connects">{_check()}</div>
{sample}
</section>
<section>{pillars()}</section>
<section>
<h2>{t("As ferramentas")}</h2>
<div class="card"><dl class="tools">{tools}</dl></div>
<p class="small muted">{t("Número que não foi medido vem como null, nunca como zero. Não há nota final: quem escolhe é o seu agente, com você.")}</p>
</section>
<section>
<h2>{t("Peça assim")}</h2>
<div class="connects">{asks}</div>
</section>
"""
    return _layout(
        f"{title} - repository.best", body, description=lead,
        og_url=f"{base_url}/agents", og_image=og_image_url(base_url))
