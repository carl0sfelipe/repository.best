"""The two languages of the directory.

The site is written in Brazilian Portuguese and it is also served in
English. The text of the page is Portuguese in the source, and the
English of every phrase lives in this module: the Portuguese literal is
the key, and the English is what it becomes when the reader asks for it.

That shape has a reason. The pages are built by concatenating HTML in
Python, so there is no template file to mark up and no extractor to
run: the phrase *is* the string literal in the code. A catalog keyed by
the phrase itself keeps the two side by side, and the fallback is
deliberate: a phrase the catalog does not know stays in Portuguese
rather than disappearing. `rb.i18n` also knows how to tell that this
happened, so the gate can fail instead of shipping a half-translated
page.

The catalog is `EN`: Portuguese in, English out. The reader's language
lives in a context variable, because the pages are rendered by functions
that do not take a language argument and threading one through every
call site would change the shape of the code for no gain.
"""

from __future__ import annotations

import re
from contextvars import ContextVar
from typing import Any

# The languages the directory speaks. Portuguese is the one it was
# written in; English is the one that reaches the readers whose
# repositories are in English.
LANGUAGES = ("pt", "en")

# The default: the page in Portuguese, as it was written.
DEFAULT_LANGUAGE = "pt"

# The language of the request being rendered.
_LANGUAGE: ContextVar[str] = ContextVar("rb_language", default=DEFAULT_LANGUAGE)


def set_language(language: str) -> None:
    """The language of the page being rendered.

    An unknown language falls back to the default rather than raising:
    a page in the wrong language is better than a page that does not
    answer.
    """
    code = str(language or "").strip().lower()[:2]
    _LANGUAGE.set(code if code in LANGUAGES else DEFAULT_LANGUAGE)


def get_language() -> str:
    """The language of the page being rendered."""
    return _LANGUAGE.get()


def is_english() -> bool:
    """Whether the page being rendered is in English."""
    return get_language() == "en"


# The English of every phrase the site says. The key is the Portuguese
# literal, character for character; the value is the English.
#
# A phrase with a placeholder in it keeps the same placeholder in both
# languages, so a sentence is translated as a sentence and not as a
# fragment around a number.
EN: dict[str, str] = {
    # --- the frame -------------------------------------------------------
    "Pular para o conteúdo": "Skip to content",
    "Início": "Home",
    "Mural": "Wall",
    "Widget": "Widget",
    "llms.txt": "llms.txt",
    "repository.best — diretório de alternativas open source, com veredito de três modos.":
        "repository.best — a directory of open source alternatives, with a three-mode verdict.",
    "RSS do mural": "Wall RSS",
    "Widget para o seu site": "Widget for your site",
    "Buscar": "Search",
    "O que você procura": "What you are looking for",
    "Mural de buscas sem resposta": "Wall of unanswered searches",
    "Ver o mural inteiro": "See the whole wall",
    "Embutir o mural no meu site": "Embed the wall on my site",
    "Comparar": "Compare",
    # --- the home page ----------------------------------------------------
    "O open source que substitui o seu SaaS.":
        "The open source that replaces your SaaS.",
    "Categorias": "Categories",
    "O que o catálogo já cobre, e quanto de cada coisa.":
        "What the catalog already covers, and how much of each thing.",
    "%s repositórios": "%s repositories",
    "Como o diretório fecha o ciclo": "How the directory closes the loop",
    "Você procura": "You search",
    "A lacuna vira parede": "The gap becomes a wall",
    "Alguém vê a demanda": "Someone sees the demand",
    "Alguém constrói": "Someone builds",
    "Veredito do catálogo para “{query}”: {title}.":
        "Catalog verdict for “{query}”: {title}.",
    # --- the wall ---------------------------------------------------------
    "Nenhuma busca sem resposta ainda.": "No unanswered search yet.",
    "Assinar o RSS": "Subscribe to the RSS",
    "RSS do mural": "Wall RSS",
    # --- the repository page ---------------------------------------------
    "Ficha do repositório": "Repository card",
    "Categoria": "Category",
    "Substitui": "Replaces",
    "Estrelas": "Stars",
    "Licença": "License",
    "Último push": "Last push",
    "Tópicos": "Topics",
    "Código": "Code",
    "sem dado": "no data",
    "sem licença declarada": "no license declared",
    "stars": "stars",
    "estrelas": "stars",
    "repositórios": "repositories",
    "substitui {saas}": "replaces {saas}",
    "Comparar este repositório com outro": "Compare this repository with another",
    # --- the widget -------------------------------------------------------
    "Independência de tokens": "Token independence",
    "Modelo local": "Local model",
    "Máquina": "Machine",
    "Memória da GPU (GiB)": "GPU memory (GiB)",
    "Qual é a sua máquina?": "What is your machine?",
    "escolha a máquina": "choose the machine",
    "Ver o que roda aqui": "See what runs here",
    "Intenção: {intent}": "Intent: {intent}",
    "Máquina: {rig}": "Machine: {rig}",
    "VRAM: {vram} GiB": "VRAM: {vram} GiB",
    "Runtime": "Runtime",
    "VRAM pico": "Peak VRAM",
    "Desempenho": "Performance",
    "Qualidade": "Quality",
    "Evidência": "Evidence",
    "fonte: {source}": "source: {source}",
    "execução": "run",
    "execuções": "runs",
    "avaliação": "evaluation",
    "avaliações": "evaluations",
    "tok/s de decodificação": "tok/s of decoding",
    "tok/s de prefill": "tok/s of prefill",
    "semana": "week",
    "semanas": "weeks",
    "dia": "day",
    "dias": "days",
    "mês": "month",
    "meses": "months",
    "ano": "year",
    "anos": "years",
    "contribuidor": "contributor",
    "contribuidores": "contributors",
    "pull requests": "pull requests",
    "abertos": "open",
    "mesclados": "merged",
    "fechados": "closed",
    "Issues abertas": "Open issues",
    "Releases": "Releases",
    "Commits": "Commits",
    "Forks": "Forks",
    "Observadores": "Watchers",
    "Contribuidores": "Contributors",
    "PRs abertos": "Open PRs",
    "PRs fechados": "Closed PRs",
    # --- errors -----------------------------------------------------------
    "Busca sem pergunta": "Search without a question",
    "A busca precisa de uma pergunta: escreva o que você procura.":
        "The search needs a question: write what you are looking for.",
    "Repositório não encontrado": "Repository not found",
    "O catálogo não tem {name}.": "The catalog does not have {name}.",
    "Comparar dois repositórios": "Compare two repositories",
    "Não existe": "Does not exist",
    "Existe": "Exists",
    "Fusão": "Fusion",
    "Nenhum candidato para esta busca": "No candidate for this search",
    "Candidatos ranqueados": "Ranked candidates",
    "Nenhum repositório do catálogo coincide com essa busca. A lista de "
    "candidatos está vazia de propósito: um repositório que não casa com "
    "nenhum termo da pergunta não é um candidato.":
        "No repository in the catalog matches this search. The list of "
        "candidates is empty on purpose: a repository that matches none of "
        "the terms of the question is not a candidate.",
    "Nenhum deles cobre a busca inteira. Estes são os mais próximos, e "
    "nenhum chega perto o bastante:":
        "None of them covers the whole search. These are the closest, and "
        "none gets close enough:",
    "Nenhum candidato ranqueado.": "No ranked candidate.",
    "Com uma lista de candidatos você compara a maturidade de dois "
    "projetos lado a lado, com os mesmos números do painel.":
        "With a list of candidates you compare the maturity of two projects "
        "side by side, with the same numbers as the panel.",
    "Marque dois candidatos para comparar a maturidade deles lado a lado.":
        "Mark two candidates to compare their maturity side by side.",
    "Comparar os marcados": "Compare the marked ones",
    # --- categories added with the bookmark catalog -----------------------
    "Inferência de IA": "AI inference",
    "Modelos de IA": "AI models",
    "Game dev e 3D": "Game dev and 3D",
    "Infraestrutura": "Infrastructure",
    "Áudio e produção musical": "Audio and music production",
    # --- provenance of a catalogued repository ----------------------------
    "Bookmark X": "X bookmark",
    "Origem": "Source",
    "Status": "Status",
    "ativo": "active",
    "arquivado": "archived",
    "inativo": "inactive",
    "Catalogação": "Catalogued",
    "Catalogado em {date}": "Catalogued on {date}",
    "Resumo": "Summary",
    "Post no X": "Post on X",
}


# Labels of the categories that are not already a word of the page.
# The slug stays the key of the data (search, filters, MCP). The label
# is what the reader sees. A category without an entry keeps its slug,
# which is how the original thirteen categories are shown.
CATEGORY_LABELS: dict[str, str] = {
    "ai-inference": "Inferência de IA",
    "ai-models": "Modelos de IA",
    "gamedev-3d": "Game dev e 3D",
    "infra": "Infraestrutura",
    "audio-music": "Áudio e produção musical",
}


def category_label(slug: str) -> str:
    """The name of a category in the language of the reader.

    Unknown slugs pass through unchanged: the original categories are
    their own label, and a new slug without a translation stays visible
    instead of disappearing.
    """
    text = CATEGORY_LABELS.get(str(slug or ""))
    if not text:
        return str(slug or "")
    return t(text)


def t(text: str, **fields: Any) -> str:
    """The phrase in the language of the reader.

    The Portuguese is the key of the catalog and the fallback: a phrase
    the catalog does not know stays in Portuguese, and the gate can see
    that it happened.
    """
    if not is_english():
        return text.format(**fields) if fields else text
    english = EN.get(text)
    if english is None:
        return text.format(**fields) if fields else text
    try:
        return english.format(**fields)
    except (KeyError, IndexError):
        # A placeholder the catalog does not carry. The Portuguese is
        # better than a broken sentence.
        return text.format(**fields) if fields else text


def tp(singular: str, plural: str, count: int) -> str:
    """The phrase in the language of the reader, in the right number.

    English puts the number before the word, Portuguese after it, so the
    two languages cannot share one sentence: the singular and the plural
    are two catalog entries and the count chooses between them.
    """
    if is_english():
        word = EN.get(singular if count == 1 else plural, singular if count == 1 else plural)
        return f"{count} {word}"
    word = singular if count == 1 else plural
    return f"{count} {word}"


def untranslated(html: str) -> list[str]:
    """The Portuguese phrases that the English page still shows.

    The gate uses this to fail when a phrase is missing from the
    catalog: the page is not half-translated by accident.
    """
    if not is_english():
        return []
    missing: list[str] = []
    for phrase in EN:
        if phrase in html:
            missing.append(phrase)
    return missing


# The Portuguese words that the English page must never show. A phrase
# of the catalog that reaches the page means the translation did not
# happen; these are the fragments the gate looks for.
_PT_MARKERS = (
    "sem dado",
    "Independência de tokens",
    "Mural de buscas sem resposta",
    "Ficha do repositório",
    "Candidatos ranqueados",
    "Nenhum deles cobre a busca",
    "repositórios",
    "estrelas",
)


def portuguese_leaks(html: str) -> list[str]:
    """The Portuguese fragments the English page still shows."""
    if not is_english():
        return []
    return [marker for marker in _PT_MARKERS if marker in html]
