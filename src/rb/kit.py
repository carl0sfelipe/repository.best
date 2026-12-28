"""The text a person pastes into a coding agent to get started.

There are three: use a project that exists, solve it just for yourself, or
start an open source project. All of them work without the model; when the
model answered, its steps go in the middle.
"""

import re
from typing import Any, Mapping, Sequence
from urllib.parse import urlencode

from .i18n import get_language, t
from .intent import Part
from .search import fold, tokenize

REPOSITORY_URL = "https://github.com/carl0sfelipe/repository.best"


def need_of(part: Part) -> str:
    """The name of a part, in the language of the page."""
    return part.en if get_language() == "en" else part.pt


def _pieces(parts: Sequence[Part], repos: Mapping[str, Mapping[str, Any]]) -> list[str]:
    """What exists and what is missing, as two lists."""
    ready, missing = [], []
    for part in parts:
        if not part.repos:
            missing.append(f"- {need_of(part)}")
            continue
        links = []
        for name in part.repos[:2]:
            spdx = str((repos.get(name) or {}).get("license_spdx") or "")
            note = f", {spdx}" if spdx and spdx != "NOASSERTION" else ""
            links.append(f"{name} (https://github.com/{name}{note})")
        ready.append(f"- {need_of(part)}: " + f" {t('ou')} ".join(links))
    lines = []
    if ready:
        lines += [t("O que já existe em código aberto:"), *ready, ""]
    if missing:
        lines += [t("O que falta. Procure no GitHub antes de escrever do zero:"), *missing, ""]
    return lines


def brief(
    mode: str, query: str, parts: Sequence[Part], repos: Mapping[str, Mapping[str, Any]],
    steps: Sequence[str] = (), done: Sequence[str] = (), pieces: Sequence[str] = (),
) -> str:
    """The prompt of one mode: "use", "hack" or "project"."""
    if mode == "project":
        lines = [t("Quero começar um projeto de código aberto que faça isto: “{query}”.", query=query)]
    elif mode == "hack":
        lines = [t("Quero resolver isto só para mim, do jeito mais simples: “{query}”.", query=query)]
    else:
        lines = [t("Me ajude a instalar e usar um projeto pronto para isto: “{query}”.", query=query)]
    lines += ["", *_pieces(parts, repos)]
    if steps:
        lines += [t("Passos sugeridos:"), *(f"{n}. {step}" for n, step in enumerate(steps, 1)), ""]
    if done:
        lines += [t("Está pronto quando:"), *(f"- {check}" for check in done), ""]
    if pieces and mode != "use":
        lines += [t("Peças maduras que podem ajudar. Confira se servem antes de usar:"),
                  *(f"- {name} (https://github.com/{name})" for name in pieces), ""]
    lines.append(t("Regras:"))
    if mode == "project":
        lines += [
            t("- Antes de programar, me mostre o plano em até dez linhas e pergunte o que estiver em dúvida."),
            t("- Primeira versão: um único caminho que funciona do começo ao fim. Diga o que ficou de fora."),
            t("- Use os projetos acima como peças. Não copie código sem conferir a licença."),
            t("- Escreva um README com o problema, a instalação e um exemplo real, um arquivo LICENSE e testes do caminho principal."),
        ]
    else:
        lines += [
            t("- É para eu usar no meu computador. Não crie repositório, conta nem site."),
            t("- Use o que já está pronto e ligue as partes com um script curto."),
            t("- Antes de instalar, diga o que vai instalar e se algo custa dinheiro."),
            t("- Comece pelo menor teste que prova que funciona e me mostre o resultado."),
            t("- No fim, explique em três linhas como eu uso de novo."),
        ]
    lines.append(t("- Nunca peça minhas senhas na conversa nem coloque chaves no código: diga onde eu devo guardá-las."))
    return "\n".join(lines)


def fusion_brief(intent: str, repos: Sequence[str], how: str, status: str, template: str = "") -> str:
    """The prompt that joins the two projects of a fusion."""
    lines = [t("Quero juntar dois projetos de código aberto para isto: “{intent}”.", intent=intent), "",
             t("Os projetos:"), *(f"- {name} (https://github.com/{name})" for name in repos), "",
             t("Como eles se ligam:"), how, ""]
    if template:
        lines += [t("Comece por este modelo: {url}", url=template), ""]
    if status == "idea":
        lines += [t("Ninguém testou esta união ainda. Confira no README de cada projeto antes de instalar e me avise se algo não bater."), ""]
    lines += [t("Regras:"),
              t("- Antes de instalar, diga o que vai instalar e se algo custa dinheiro."),
              t("- Confira a licença dos dois projetos para o uso que eu quero."),
              t("- Comece pelo menor teste que prova que funciona e me mostre o resultado."),
              t("- Nunca peça minhas senhas na conversa nem coloque chaves no código: diga onde eu devo guardá-las.")]
    return "\n".join(lines)


def _known(one: Mapping[str, Any]) -> str:
    """What the catalog measured of a project, in one line."""
    said = [
        (t("licença"), one.get("license")), (t("estrelas"), one.get("stars")), (t("contribuidores"), one.get("contributors")),
        (t("parte de quem mais contribui"), None if one.get("top_contributor_share_pct") is None else f'{one["top_contributor_share_pct"]}%'),
        (t("commits em 4 semanas"), one.get("commits_last_4_weeks")), (t("última versão"), str(one.get("last_release_at") or "")[:10]),
        (t("medido em"), str(one.get("measured_at") or "")[:10]),
    ]
    return ", ".join(f"{name}: {value}" for name, value in said if value not in (None, ""))


def prefusion_brief(question: str, repos: Sequence[str], health: Sequence[Mapping[str, Any]] = ()) -> str:
    """The request for an agent that studies projects before anybody writes code.

    What the catalog knows goes inside, so that the agent reads only what is
    missing, and the reading has a limit."""
    known = {str(one["repo"]): _known(one) for one in health if one.get("repo")}
    lines = [t("Não escreva código. Quero decidir antes de construir isto: “{question}”.", question=question), "",
             t("Projetos para estudar:")]
    for name in repos:
        lines.append(f"- {name} (https://github.com/{name})")
        if known.get(name):
            lines.append("  " + t("Já medido, não procure de novo: {facts}.", facts=known[name]))
    lines += [
        "", t("Leia só isto, nesta ordem, e pare quando tiver a resposta:"),
        t("1. O README e a licença de cada projeto."),
        t("2. As issues abertas sobre o que eu pedi: no máximo 5 por projeto."),
        t("3. As notas da última versão."), "",
        t("Responda com:"),
        t("- O veredito, um só: usar um pronto, usar um e completar, juntar, ou criar do zero. Prefira o que dá menos trabalho."),
        t("- De 2 a 10 pontos a favor e contra de cada projeto, cada um com o link de onde você leu."),
        t("- O que as licenças permitem se eu quiser vender."),
        t("- O teste mais barato que derruba ou confirma o veredito."),
        t("- O que você não conseguiu verificar. Não invente."), "",
        t("Para publicar o estudo: https://github.com/carl0sfelipe/repository.best, pasta data/contrib/prefusions. O formato está no AGENTS.md."),
    ]
    return "\n".join(lines)


def project_name(query: str) -> str:
    """A name for the repository, from the words that matter."""
    words = [re.sub(r"[^a-z0-9]", "", word) for word in tokenize(fold(query))]
    return "-".join([word for word in words if word][:4])[:60].strip("-") or "new-project"


def new_repository_url(query: str) -> str:
    """GitHub's own form for a new repository, already filled in."""
    return "https://github.com/new?" + urlencode(
        {"name": project_name(query), "description": query[:200], "visibility": "public"})


def announce_url(query: str, repo: str = "") -> str:
    """The form that tells the wall somebody is building this."""
    return f"{REPOSITORY_URL}/issues/new?" + urlencode(
        {"template": "build.yml", "title": f"[build] {query[:80]}", "intent": query[:140],
         **({"repository": repo} if repo else {})})


def suggest_url() -> str:
    """The form that puts a repository in the catalog."""
    return f"{REPOSITORY_URL}/issues/new?" + urlencode({"template": "repository.yml", "title": "[repo] "})
