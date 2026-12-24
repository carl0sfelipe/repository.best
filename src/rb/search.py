"""Lexical scoring of the catalog against a natural-language intent."""

import re
import unicodedata
from datetime import datetime, timezone
from functools import lru_cache
from os.path import commonprefix

from .catalog import Catalog
from .verdict import Candidate, SearchResult, classify

# Words that carry no discriminating signal in an intent query. They are
# dropped from the query before scoring and from the repository text before
# matching, so both sides are tokenized with the same rule.
STOPWORDS = frozenset(
    {
        # Articles, conjunctions and prepositions.
        "a", "an", "the", "and", "or", "for", "with", "to", "of", "in", "on",
        "at", "by", "from", "as", "is", "are", "was", "were", "be", "been",
        "it", "its", "that", "this", "these", "those", "there", "here",
        "am", "has", "have", "had", "do", "does", "did", "will", "would",
        # Pronouns.
        "my", "our", "your", "me", "i", "we", "you", "they", "them", "their",
        # The intent boilerplate the directory exists to strip.
        "open", "source", "alternative", "self", "hosted", "like", "also",
        # Generic verbs and filler.
        "need", "want", "build", "use", "uses", "using", "can", "not", "no",
        "but", "if", "so", "then", "than", "some", "any", "all", "more",
        "most", "other", "such", "into", "out", "up", "down", "over",
        # Generic nouns that appear on half the catalog.
        "app", "apps", "tool", "tools", "software", "system", "platform",
        "solution", "best", "good", "new", "own", "team", "teams", "company",
        "way", "ways", "something", "anything", "everything",
        # The same, for a request written in Portuguese, without accents.
        "o", "os", "as", "um", "uma", "uns", "umas", "de", "da", "das", "dos",
        "em", "no", "na", "nos", "nas", "ao", "aos", "com", "sem", "por",
        "para", "pra", "pro", "que", "ou", "se", "eu", "meu", "minha", "meus",
        "minhas", "seu", "sua", "me", "isso", "esse", "essa", "este", "esta",
        "quero", "queria", "preciso", "gostaria", "fazer", "faz", "usar", "ter",
        "alternativa", "codigo", "aberto", "ferramenta", "programa",
        "aplicativo", "sistema", "melhor", "algo", "alguma", "algum", "coisa",
    }
)

# A token shorter than this carries no signal ("c", "x", "go" is kept).
MIN_TOKEN_LENGTH = 2

# Terms are matched against the repository text with a light stem, so that
# "monitoring" matches "monitor" and "automation" matches "automate".
STEM_SUFFIXES = ("ing", "ed", "ion", "s", "e")

# Weight of a term that only shows up in the free-text description, versus a
# term that shows up in a structured field (name, topics, replaced SaaS or
# category). Structured fields are curated labels, so a hit there is stronger
# evidence than the same word buried in a sentence.
DESCRIPTION_TERM_WEIGHT = 0.8

# Two tokens count as the same word when they share this many leading
# characters ("scrap"/"scraper", "vault"/"vaultwarden").
PREFIX_LENGTH = 5
# ...and at least this part of the longer of the two.
SAME_WORD = 0.75

# Recency: a repository pushed within this window is considered fresh and is
# not penalised; beyond it the score decays linearly down to STALE_FLOOR
# over STALE_SPAN_DAYS days.
FRESH_WINDOW_DAYS = 365
STALE_SPAN_DAYS = 730
STALE_FLOOR = 0.5

# An archived repository still answers the intent, but a maintained fork is
# the better recommendation, so its score is damped. It is never hidden.
ARCHIVED_FACTOR = 0.6

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def fold(text: str) -> str:
    """Lowercase `text` without its accents: "Vídeo" and "video" are one word."""
    plain = unicodedata.normalize("NFKD", text.lower())
    return "".join(char for char in plain if not unicodedata.combining(char))


def tokenize(text: str) -> list[str]:
    """Lowercase `text`, keep only letters and digits, drop stopwords and
    one-character tokens."""
    tokens = []
    for raw in _TOKEN_RE.findall(fold(text)):
        if len(raw) < MIN_TOKEN_LENGTH or raw in STOPWORDS:
            continue
        tokens.append(raw)
    return tokens


def _stem(token: str) -> str:
    """Strip a common English suffix so that related words collide."""
    for suffix in STEM_SUFFIXES:
        if len(token) > len(suffix) + 3 and token.endswith(suffix):
            return token[: -len(suffix)]
    return token


def _strong_text(repo: dict) -> str:
    """The structured fields of a repository: name, topics, replaced SaaS
    and category."""
    topics = " ".join(repo.get("topics") or ())
    return " ".join(
        [
            str(repo.get("full_name") or ""),
            topics,
            str(repo.get("saas_replaced") or ""),
            str(repo.get("job") or ""),
            str(repo.get("category") or ""),
        ]
    ).lower()


def _description_text(repo: dict) -> str:
    """The free-text description of a repository.

    The GitHub description is the English text of the project. The summaries
    in the two languages, and the ways people ask for it (`asks`), are
    searched at the same weight, so that a request in Portuguese or in plain
    words can meet the project.
    """
    parts = [
        *(str(repo.get(key) or "") for key in ("description", "descricao_curta", "summary_pt", "summary_en")),
        *map(str, repo.get("asks") or ()),
    ]
    return " ".join(part for part in parts if part).lower()


# The texts of the catalog are the same in every search: read each one once.
@lru_cache(maxsize=16_384)
def _token_set(text: str) -> frozenset[str]:
    return frozenset(_stem(token) for token in tokenize(text))


@lru_cache(maxsize=262_144)
def _same_start(asked: str, token: str) -> bool:
    if token.startswith(asked):
        return True
    shared = len(commonprefix((asked, token)))
    return shared >= PREFIX_LENGTH and shared >= SAME_WORD * max(len(asked), len(token))


def _matches(term_stem: str, tokens: frozenset[str]) -> bool:
    """True when `term_stem` equals one of `tokens` or shares a long prefix
    with one of them.

    "vault" finds "vaultwarden". Two words that only begin alike are not one:
    "greenhouse" does not find "greensock", nor "analytics" "analysis"."""
    if term_stem in tokens:
        return True
    if len(term_stem) < PREFIX_LENGTH:
        return False
    return any(_same_start(term_stem, token) for token in tokens)


def _recency_factor(repo: dict, reference: datetime) -> float:
    """Freshness of the last push, relative to the moment the catalog was
    fetched. A repo pushed within FRESH_WINDOW_DAYS scores 1.0; older repos
    decay linearly to STALE_FLOOR over STALE_SPAN_DAYS."""
    pushed_at = str(repo.get("pushed_at") or "")
    if not pushed_at:
        return STALE_FLOOR
    try:
        pushed = datetime.fromisoformat(pushed_at.replace("Z", "+00:00"))
    except ValueError:
        return STALE_FLOOR
    if pushed.tzinfo is None:
        pushed = pushed.replace(tzinfo=timezone.utc)
    age_days = (reference - pushed).days
    if age_days <= FRESH_WINDOW_DAYS:
        return 1.0
    decay = (age_days - FRESH_WINDOW_DAYS) / STALE_SPAN_DAYS
    return max(STALE_FLOOR, 1.0 - (1.0 - STALE_FLOOR) * decay)


def _reference_time(catalog: Catalog) -> datetime:
    """The instant the catalog was fetched, used as 'now' so that scores are
    reproducible instead of drifting with the wall clock."""
    try:
        reference = datetime.fromisoformat(catalog.fetched_at.replace("Z", "+00:00"))
    except ValueError:
        return datetime.now(timezone.utc)
    if reference.tzinfo is None:
        reference = reference.replace(tzinfo=timezone.utc)
    return reference


def _score(repo: dict, terms: list[str], reference: datetime) -> tuple[float, tuple[str, ...]]:
    """Score one repository against the query terms.

    The score is the fraction of the query terms the repository covers,
    multiplied by two dampening factors:

    * a term found in a structured field (name, topics, replaced SaaS,
      category) counts 1.0; a term found only in the description counts
      DESCRIPTION_TERM_WEIGHT;
    * the result is multiplied by the recency factor of the last push
      (1.0 while fresh, decaying to STALE_FLOOR for stale repositories);
    * an archived repository is multiplied by ARCHIVED_FACTOR. It stays in
      the results, it just ranks below a maintained equivalent.
    """
    if not terms:
        return 0.0, ()

    strong_tokens = _token_set(_strong_text(repo))
    description_tokens = _token_set(_description_text(repo))

    covered = 0.0
    matched_terms: list[str] = []
    for term in terms:
        term_stem = _stem(term)
        if _matches(term_stem, strong_tokens):
            covered += 1.0
            matched_terms.append(term)
        elif _matches(term_stem, description_tokens):
            covered += DESCRIPTION_TERM_WEIGHT
            matched_terms.append(term)

    coverage = covered / len(terms)
    score = coverage * _recency_factor(repo, reference)
    if repo.get("archived"):
        score *= ARCHIVED_FACTOR
    return score, tuple(matched_terms)


def _to_candidate(repo: dict, score: float, matched_terms: tuple[str, ...]) -> Candidate:
    return Candidate(
        full_name=str(repo.get("full_name") or ""),
        category=str(repo.get("category") or ""),
        saas_replaced=str(repo.get("saas_replaced") or ""),
        stars=int(repo.get("stars") or 0),
        license_spdx=repo.get("license_spdx"),
        pushed_at=str(repo.get("pushed_at") or ""),
        description=str(repo.get("description") or ""),
        topics=tuple(repo.get("topics") or ()),
        score=score,
        matched_terms=matched_terms,
        origem=str(repo.get("origem") or ""),
        data_catalogacao=str(repo.get("data_catalogacao") or ""),
        status_ativo=str(repo.get("status_ativo") or ""),
        descricao_curta=str(repo.get("descricao_curta") or ""),
        summary_pt=str(repo.get("summary_pt") or ""),
        summary_en=str(repo.get("summary_en") or ""),
        post_url=str(repo.get("post_url") or ""),
        job=str(repo.get("job") or ""),
    )


def candidate_for(repo: dict, score: float) -> Candidate:
    """A catalog repository as a candidate chosen for what it does, and not
    for the words it shares with the query."""
    return _to_candidate(repo, score, ())


# "alternative to X for Y", "X alternative", "alternativa ao X": the request
# names a product, and only a project that replaces it is an answer.
_NAMED_AFTER_RE = re.compile(
    r"\balternativ(?:e|es|a|as)\b(?:\s+(?:open[ -]source|livres?|gratis|gratuitas?|self[ -]hosted))*"
    r"\s+(?:to|for|ao|aos|a|do|da|de|para o|para a)\s+(?:the\s+)?(?P<name>.+?)"
    r"(?=\s+(?:for|with|that|to|in|on|para|com|que|em)\b|[,;.?!]|$)"
)
_NAMED_BEFORE_RE = re.compile(r"^(?P<name>.+?)\s+(?:open[ -]source\s+)?alternatives?\b")
_FILLER = frozenset({"free", "gratis", "gratuita", "livre", "selfhosted", "opensource", "real", "cheap"})
_SENTENCE_RE = re.compile(r"[.!?\u2022|]\s+|\n")

# How strong the evidence "this project replaces that product" is, and how
# much is left of a project that only shares words with the request.
REPLACES_SCORE = 0.9
MENTION_FACTOR = 0.4


def product_named(query: str) -> tuple[str, ...]:
    """The words of the product the request wants to replace, or nothing."""
    text = fold(query)
    found = _NAMED_AFTER_RE.search(text) or _NAMED_BEFORE_RE.search(text)
    if not found:
        return ()
    return tuple(word for word in tokenize(found["name"]) if word not in _FILLER)


@lru_cache(maxsize=16_384)
def _claims(listed: str, topics: tuple[str, ...], description: str) -> tuple[frozenset[str], tuple[frozenset[str], ...]]:
    """What a project says it replaces: the words of the product the catalog
    lists, and the words of each topic or sentence that says "alternative"."""
    tagged = (frozenset(_TOKEN_RE.findall(fold(topic))) for topic in topics)
    told = (sentence for sentence in _SENTENCE_RE.split(fold(description)) if "alternative" in sentence)
    return frozenset(tokenize(listed)), (
        *(words for words in tagged if "alternative" in words), *(frozenset(tokenize(sentence)) for sentence in told))


def replaces(repo: dict, product: tuple[str, ...], loose: bool = False) -> bool:
    """True when the catalog, the project itself or its topics say that the
    repository is an alternative to the product.

    A topic such as "slack" is not enough: it is also what a project that
    only sends messages to Slack has. `loose` also accepts a product named
    with more words than the catalog uses: "Datadog logs" is Datadog, but
    "OpenAI Operator" is not OpenAI when somebody replaces Operator itself.
    """
    asked = set(product)
    listed, claims = _claims(
        str(repo.get("saas_replaced") or ""), tuple(map(str, repo.get("topics") or ())), str(repo.get("description") or ""))
    if listed and (asked <= listed or (loose and listed <= asked)):
        return True
    return any(asked <= words for words in claims)


def search_intents(
    catalog: Catalog,
    query: str,
    match_threshold: float,
    fusion_threshold: float,
    limit: int = 10,
) -> SearchResult:
    """Score every catalog repo against `query`, then classify.

    Scoring is lexical and deterministic: tokenize the query, drop stopwords,
    and count how many query terms the repo's text contains (name, description,
    topics, saas_replaced, category). A repo that was archived or whose last
    push is older than the staleness window scores lower but is never hidden.

    Ties on the score are broken by popularity (stars, descending), and only
    then alphabetically by full name. The query "heroku alternative to deploy
    docker apps" matches two PaaS repositories with the same score of 1.000,
    and the alphabetical tie-break would put the less used one first.

    Returns a `SearchResult` whose `candidates` are the repositories that
    matched at least one term of the query, sorted by score, best first. A
    repository that matched nothing is not a candidate: it would show up in
    the list with score 0.000, saying nothing about the question.
    """
    terms = tokenize(query)
    reference = _reference_time(catalog)
    product = product_named(query)
    replacing: set[str] = set()
    for loose in (False, True):
        if product and not replacing:
            replacing = {str(repo.get("full_name")) for repo in catalog.repos if replaces(repo, product, loose)}
    if product and not replacing:
        # Nobody replaces it. The name says nothing about the projects that
        # only mention it, so what is left of the request decides.
        terms = [term for term in terms if term not in product]

    ranked = [(repo, *_score(repo, terms, reference)) for repo in catalog.repos]
    # "control my aquarium": no project knows the second word, so whoever has
    # only the first one is not an answer, however short the request is.
    known = {term for _, _, matched in ranked for term in matched}
    lonely = len(known) < len(set(terms))
    scored = []
    for repo, score, matched_terms in ranked:
        if lonely and len(matched_terms) == 1:
            score *= MENTION_FACTOR
        if str(repo.get("full_name")) in replacing:
            fresh = _recency_factor(repo, reference) * (ARCHIVED_FACTOR if repo.get("archived") else 1.0)
            score = max(score, REPLACES_SCORE * fresh)
            matched_terms = tuple(term for term in terms if term in product or term in matched_terms)
        elif replacing:
            score *= MENTION_FACTOR
        scored.append(_to_candidate(repo, score, matched_terms))

    scored.sort(key=lambda c: (-c.score, -c.stars, c.full_name))
    result = classify(query, scored, match_threshold, fusion_threshold, terms)
    return SearchResult(
        query=result.query,
        verdict=result.verdict,
        primary=result.primary,
        fusion=result.fusion,
        candidates=tuple(result.candidates[:limit]),
        threshold_used=result.threshold_used,
    )
