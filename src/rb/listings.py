"""The pages that list projects: one for each product they replace, and one
for each category.

A person who arrives from a search engine asked for "open source alternatives
to Notion". The answer is a list, and not a search box.
"""

from typing import Any, Mapping, Sequence

from .catalog import Catalog
from .i18n import category_label, t
from .search import fold, replaces, tokenize
from .templates import _escape, _layout, _repo_row, _search_form, _share_links, json_ld, og_image_url
from .wall import _TOKEN_RE

# The products of the home page: the ones most people pay for. A product
# leaves the page by itself when the catalog has nothing for it.
FEATURED = (
    "Notion", "Slack", "ChatGPT", "Figma", "Google Photos", "Jira", "Zapier", "Adobe Photoshop",
    "Airtable", "Shopify", "Datadog", "1Password",
)


def slug_of(product: str) -> str:
    """The address of a product: "Google Photos" is google-photos."""
    return "-".join(_TOKEN_RE.findall(fold(product)))


def _short(repo: Mapping[str, Any]) -> str:
    """The name people know: nextcloud/server is Nextcloud, not "server"."""
    owner, _, name = str(repo["full_name"]).partition("/")
    return owner if name in ("core", "server") else name


def _by_stars(repos: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    return sorted(repos, key=lambda repo: (bool(repo.get("archived")), -int(repo.get("stars") or 0)))


# The list of one catalog, kept: a catalog does not change while it is served.
_KEPT: dict[int, tuple[Catalog, dict[str, tuple[str, tuple[Mapping[str, Any], ...]]]]] = {}


def products(catalog: Catalog) -> dict[str, tuple[str, tuple[Mapping[str, Any], ...]]]:
    """Every replaced product: its slug, its name and who replaces it."""
    kept = _KEPT.get(id(catalog))
    if kept and kept[0] is catalog:
        return kept[1]
    found: dict[str, tuple[str, tuple[Mapping[str, Any], ...]]] = {}
    for name in sorted({str(repo.get("saas_replaced") or "") for repo in catalog.repos} - {""}, key=str.casefold):
        words = tuple(tokenize(name))
        listed = [repo for repo in catalog.repos
                  if repo.get("saas_replaced") == name or (words and replaces(repo, words))]
        found[slug_of(name)] = (name, tuple(_by_stars(listed)))
    _KEPT.clear()
    _KEPT[id(catalog)] = (catalog, found)
    return found


def in_category(catalog: Catalog, slug: str) -> list[Mapping[str, Any]]:
    """The projects of a category, the most starred first."""
    return _by_stars([repo for repo in catalog.repos if repo.get("category") == slug])


def related(catalog: Catalog, repo: Mapping[str, Any], limit: int = 4) -> list[Mapping[str, Any]]:
    """Who else replaces the same product; the category fills what is left."""
    entry = products(catalog).get(slug_of(str(repo.get("saas_replaced") or "")))
    near = [*(entry[1] if entry else ()), *in_category(catalog, str(repo.get("category") or ""))]
    names: dict[str, Mapping[str, Any]] = {str(one["full_name"]): one for one in near}
    names.pop(str(repo.get("full_name")), None)
    job = str(repo.get("job") or "")
    # Beside a piece, the ones that do the same job come first.
    return sorted(names.values(), key=lambda one: not (job and one.get("job") == job))[:limit]


def _count(number: int) -> str:
    return t("1 projeto") if number == 1 else t("{count} projetos", count=number)


def _listing(
    title: str, lead: str, page_title: str, path: str, repos: Sequence[Mapping[str, Any]],
    summaries: Mapping[str, Mapping[str, Any]], base_url: str, after: str = "",
) -> str:
    rows = "".join(_repo_row(repo, summaries.get(str(repo["full_name"])), len(repos) > 1) for repo in repos)
    compare = (
        f'<div class="compare-bar"><span class="small muted">{t("Marque dois projetos para comparar os números deles lado a lado.")}</span>'
        f'<button type="button" class="btn btn--ghost" data-compare-go disabled>{t("Comparar os marcados")}</button></div>'
        if len(repos) > 1 else "")
    body = (
        f'<section><p class="crumbs"><a href="/">{t("Início")}</a> / <a href="/alternatives">{t("Alternativas")}</a></p>'
        f'<h1>{_escape(title)}</h1><p class="lead">{_escape(lead)}</p>'
        f'<div class="cand-list">{rows}</div>{compare}</section>{after}'
        f'<section><h2>{t("Não achou?")}</h2><p class="muted">{t("Diga o que você precisa fazer, com as suas palavras.")}</p>{_search_form()}</section>'
        f'<section>{_share_links(base_url + path, page_title)}</section>')
    data = {
        "@context": "https://schema.org", "@type": "ItemList", "name": page_title,
        "numberOfItems": len(repos),
        "itemListElement": [
            {"@type": "ListItem", "position": number, "name": repo["full_name"],
             "url": f'{base_url}/repos/{repo["full_name"]}'}
            for number, repo in enumerate(repos, 1)],
    }
    return _layout(
        f"{page_title} - repository.best", body + json_ld(data), description=lead,
        og_url=base_url + path, og_image=og_image_url(base_url))


def render_product(
    slug: str, name: str, repos: Sequence[Mapping[str, Any]],
    summaries: Mapping[str, Mapping[str, Any]], base_url: str,
) -> str:
    """Who replaces one product."""
    title = (t("Alternativa open source ao {name}", name=name) if len(repos) == 1
             else t("{count} alternativas open source ao {name}", count=len(repos), name=name))
    lead = t("Projetos abertos que substituem o {name}, com licença, estrelas e atividade lidas do GitHub.", name=name)
    return _listing(title, lead, title, f"/alternatives/{slug}", repos, summaries, base_url)


def render_category(
    slug: str, repos: Sequence[Mapping[str, Any]],
    summaries: Mapping[str, Mapping[str, Any]], base_url: str,
) -> str:
    """The projects of one category."""
    label = category_label(slug)
    names = list(dict.fromkeys(str(repo["saas_replaced"]) for repo in repos if repo.get("saas_replaced")))
    lead = (t("{count} que substituem {names}.", count=_count(len(repos)), names=", ".join(names[:5])) if names
            else t("{count} para juntar com outros e criar produtos novos.", count=_count(len(repos))))
    return _listing(
        label, lead, t("{label}: projetos open source", label=label), f"/categories/{slug}", repos, summaries, base_url)


def product_cards(catalog: Catalog, names: Sequence[str]) -> str:
    """The replaced products as small cards, with the first projects of each."""
    every = products(catalog)
    cards = []
    for slug in map(slug_of, names):
        if slug in every:
            name, repos = every[slug]
            some = ", ".join(_short(repo) for repo in repos[:3])
            cards.append(
                f'<a class="card pick-card" href="/alternatives/{slug}"><strong>{_escape(name)}</strong>'
                f'<span class="small muted">{_escape(some)}</span></a>')
    return f'<div class="grid">{"".join(cards)}</div>'


def category_cards(catalog: Catalog, categories: Sequence[tuple[str, int]]) -> str:
    """The categories as cards, with the best known projects of each."""
    cards = []
    for slug, count in categories:
        some = ", ".join(_short(repo) for repo in in_category(catalog, slug)[:3])
        cards.append(
            f'<a class="card pick-card" href="/categories/{_escape(slug)}"><strong>{_escape(category_label(slug))}'
            f'&nbsp;<span class="n">{count}</span></strong><span class="small muted">{_escape(some)}</span></a>')
    return f'<div class="grid">{"".join(cards)}</div>'


def render_pieces(catalog: Catalog, categories: Sequence[tuple[str, int]], base_url: str) -> str:
    """The pieces, by what they are for."""
    title = t("Peças open source para criar produtos")
    lead = t("Bibliotecas, modelos, motores e SDKs maduros. Sozinhos não são um produto; juntos, viram um.")
    body = (
        f'<section><h1>{title}</h1><p class="lead">{lead}</p>{_search_form()}</section>'
        f'<section>{category_cards(catalog, categories)}</section>'
        f'<section><p><a class="btn" href="/fusions">{t("Ver todas as fusões")}</a></p></section>')
    return _layout(
        f"{title} - repository.best", body, description=lead,
        og_url=f"{base_url}/pieces", og_image=og_image_url(base_url))


def render_index(catalog: Catalog, categories: Sequence[tuple[str, int]], base_url: str) -> str:
    """Every product somebody can stop paying for."""
    every = products(catalog)
    links = "".join(
        f'<li><a href="/alternatives/{slug}">{_escape(name)}</a>{f' <span class="small muted">{len(repos)}</span>' if len(repos) > 1 else ""}</li>'
        for slug, (name, repos) in every.items())
    title = t("Alternativas open source, produto por produto")
    lead = t("Escolha o produto que você usa hoje e veja os projetos abertos que fazem o mesmo trabalho.")
    body = (
        f'<section><h1>{title}</h1><p class="lead">{lead}</p>{_search_form()}</section>'
        f'<section><h2>{t("Substitua")}</h2><ul class="index">{links}</ul></section>'
        f'<section><h2>{t("Por categoria")}</h2>{category_cards(catalog, categories)}</section>')
    return _layout(
        f"{title} - repository.best", body, description=lead,
        og_url=f"{base_url}/alternatives", og_image=og_image_url(base_url))
