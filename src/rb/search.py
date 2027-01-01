"""Lexical scoring of the catalog against a natural-language intent."""

import math
import re
import unicodedata
from collections import Counter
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
        # The words around a request: how it is asked, and that it should cost nothing.
        "how", "what", "which", "where", "please", "help", "free", "looking", "find", "get", "way",
        "como", "faco", "qual", "onde", "existe", "tem", "favor", "ajuda", "gratis", "graca", "gratuito", "gratuita",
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


# Different words for the same act. Only acts: two things are seldom the same.
_SAME_ACT = {word: group.split()[0] for group in (
    "store save keep guardar salvar armazenar", "create generate criar gerar", "organize organise manage organizar gerenciar administrar",
    "monitor watch monitorar acompanhar vigiar", "convert transform converter transformar", "share compartilhar",
    "edit editar", "download baixar", "send enviar mandar", "translate traduzir", "schedule agendar") for word in group.split()}


def _stem(token: str) -> str:
    """One form for related words: the same act in other words, or the word
    without a common English suffix."""
    token = _SAME_ACT.get(token, token)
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
def _read(text: str) -> frozenset[str]:
    return frozenset(_stem(token) for token in tokenize(text))


# Two for each project. A cache smaller than the catalog reads all of it
# again in every search.
@lru_cache(maxsize=65_536)
def _token_set(text: str) -> frozenset[str]:
    return _read(text)


@lru_cache(maxsize=262_144)
def _same_start(asked: str, token: str) -> bool:
    if token.startswith(asked):
        return True
    shared = len(commonprefix((asked, token)))
    return shared >= PREFIX_LENGTH and shared >= SAME_WORD * max(len(asked), len(token))


@lru_cache(maxsize=8)
def _by_start(words: frozenset[str]) -> dict[str, tuple[str, ...]]:
    """The words of the catalog by their first letters: two words with a
    different start are never the same."""
    groups: dict[str, list[str]] = {}
    for word in words:
        groups.setdefault(word[:PREFIX_LENGTH], []).append(word)
    return {start: tuple(group) for start, group in groups.items()}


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


# Words spread over the texts of a project are weaker evidence than the same
# words said together: "ad", "free", "calendar" and "android" each somewhere in
# a music player do not make it a calendar. This much of the score depends on
# the single text that answers best.
TOGETHER = 0.3
# The most a single word can be worth, in bits: one rare word does not decide
# a request alone. The two were chosen with the labelled searches.
MOST_BITS = 6.0


@lru_cache(maxsize=16_384)
def _texts(name: str, saas: str, job: str, category: str, topics: tuple[str, ...], asks: tuple[str, ...], told: tuple[str, ...]) -> tuple[frozenset[str], ...]:
    """Each text of a project by itself, in the words of the search."""
    return tuple(_read(text) for text in (f"{name} {saas} {job} {category}", " ".join(topics), *asks, *told) if text)


def _texts_of(repo: dict) -> tuple[frozenset[str], ...]:
    told = tuple(str(repo.get(key) or "") for key in ("description", "descricao_curta", "summary_pt", "summary_en"))
    fields = (str(repo.get(key) or "") for key in ("full_name", "saas_replaced", "job", "category"))
    return _texts(*fields, tuple(map(str, repo.get("topics") or ())), tuple(map(str, repo.get("asks") or ())), told)


@lru_cache(maxsize=8)
def _vocabulary(catalog: Catalog) -> Counter:
    """In how many projects each word of the catalog appears."""
    return Counter(word for repo in catalog.repos for word in _token_set(_strong_text(repo)) | _token_set(_description_text(repo)))


def _one_slip(word: str) -> set[str]:
    """The words one typing error away: a letter missing, extra, changed or swapped."""
    cuts = [(word[:i], word[i:]) for i in range(len(word) + 1)]
    letters = "abcdefghijklmnopqrstuvwxyz"
    return ({a + b[1:] for a, b in cuts if b} | {a + b[1] + b[0] + b[2:] for a, b in cuts if len(b) > 1}
            | {a + c + b[1:] for a, b in cuts if b for c in letters} | {a + c + b for a, b in cuts for c in letters})


@lru_cache(maxsize=4_096)
def _spelled(catalog: Catalog, term: str) -> str:
    """The word of the catalog somebody meant with a typing error. Short words
    stay as they are: one letter makes another word of them."""
    known = _vocabulary(catalog)
    stem = _stem(term)
    if len(term) < 6 or _said_as(catalog, stem):
        return term
    near = [word for word in _one_slip(term) | _one_slip(stem) if known[word] > 1]
    return max(near, key=lambda word: (known[word], word)) if near else term


@lru_cache(maxsize=16_384)
def _said_as(catalog: Catalog, stem: str) -> frozenset[str]:
    """The words of the catalog that are this one: itself, or one that shares
    a long start with it. "vault" is in "vaultwarden". Two words that only
    begin alike are not one: "greenhouse" is not "greensock", nor "analytics"
    "analysis". Looked up once for each word of a request."""
    known = _vocabulary(catalog)
    if len(stem) < PREFIX_LENGTH:
        return frozenset({stem}) if stem in known else frozenset()
    near = _by_start(frozenset(known)).get(stem[:PREFIX_LENGTH], ())
    return frozenset(word for word in near if word == stem or _same_start(stem, word))


@lru_cache(maxsize=4)
def _having(catalog: Catalog) -> dict[str, frozenset[int]]:
    """The places in the catalog of the projects that have each word."""
    places: dict[str, set[int]] = {}
    for index, repo in enumerate(catalog.repos):
        for word in _token_set(_strong_text(repo)) | _token_set(_description_text(repo)):
            places.setdefault(word, set()).add(index)
    return {word: frozenset(found) for word, found in places.items()}


@lru_cache(maxsize=16_384)
def _information(catalog: Catalog, term: str) -> float:
    """How much a word says, in bits: "ai" is in half of the catalog and says
    little, "calendar" says a lot, and a word nobody has says the most."""
    places = _having(catalog)
    having = len(frozenset().union(*(places[word] for word in _said_as(catalog, _stem(term)))))
    return min(MOST_BITS, math.log2((len(catalog.repos) + 1) / (having + 0.5)))


def _score(repo: dict, terms: list[str], reference: datetime, bits: dict[str, float], forms: dict[str, frozenset[str]]) -> tuple[float, tuple[str, ...]]:
    """Score one repository against the query terms.

    The score is the part of the information of the query the repository
    covers (`bits` says how much each term is worth, and `forms` the words of
    the catalog that are the term), where:

    * a term found in a structured field (name, topics, replaced SaaS,
      category) counts 1.0; a term found only in the description counts
      DESCRIPTION_TERM_WEIGHT;
    * terms found together in one text count more than spread (TOGETHER);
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
        if not forms[term].isdisjoint(strong_tokens):
            covered += bits[term]
            matched_terms.append(term)
        elif not forms[term].isdisjoint(description_tokens):
            covered += DESCRIPTION_TERM_WEIGHT * bits[term]
            matched_terms.append(term)
    if not matched_terms:
        return 0.0, ()

    total = sum(bits[term] for term in terms)
    together = max(sum(bits[term] for term in matched_terms if not forms[term].isdisjoint(text)) for text in _texts_of(repo)) / total
    score = covered / total * (1 - TOGETHER + TOGETHER * together) * _recency_factor(repo, reference)
    if repo.get("archived"):
        score *= ARCHIVED_FACTOR
    return score, tuple(matched_terms)


def said_together(catalog: Catalog, repo: dict, query: str) -> float:
    """The part of a request that the best single text of a project says."""
    terms = [_spelled(catalog, term) for term in tokenize(query)]
    bits = {term: _information(catalog, term) for term in terms}
    forms = {term: _said_as(catalog, _stem(term)) for term in terms}
    total = sum(bits.values())
    return max(sum(bits[term] for term in bits if not forms[term].isdisjoint(text)) for text in _texts_of(repo)) / total if total else 0.0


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
        language=str(repo.get("language") or ""),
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
# A name is a name, and not a common word, when this few projects have it.
RARE_NAME = 4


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


def is_named(repo: dict, query: str) -> bool:
    """True when the whole request is the name of the project: "remotion",
    "claude mem" for claude-mem, or "owner/name"."""
    said = "-".join(fold(query).split())
    full_name = str(repo.get("full_name") or "").lower()
    return bool(said) and said in (full_name, full_name.rpartition("/")[2])


def says(repo: dict, word: str) -> bool:
    """True when the project has this very word, and not one with the same
    stem: "remotion" and "remote" share a stem and nothing else."""
    return word in _TOKEN_RE.findall(fold(f"{_strong_text(repo)} {_description_text(repo)}"))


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

    A project whose name is the whole request comes before every other one.

    Ties on the score are broken by popularity (stars, descending), and only
    then alphabetically by full name. The query "heroku alternative to deploy
    docker apps" matches two PaaS repositories with the same score of 1.000,
    and the alphabetical tie-break would put the less used one first.

    Returns a `SearchResult` whose `candidates` are the repositories that
    matched at least one term of the query, sorted by score, best first. A
    repository that matched nothing is not a candidate: it would show up in
    the list with score 0.000, saying nothing about the question.
    """
    exact = {str(repo.get("full_name")) for repo in catalog.repos if is_named(repo, query)}
    if exact and "/" in query:
        query = query.rpartition("/")[2]
    reference = _reference_time(catalog)
    product = product_named(query)
    terms = [term if term in product else _spelled(catalog, term) for term in tokenize(query)]
    replacing: set[str] = set()
    for loose in (False, True):
        if product and not replacing:
            replacing = {str(repo.get("full_name")) for repo in catalog.repos if replaces(repo, product, loose)}
    if product and not replacing:
        # Nobody replaces it. The name says nothing about the projects that
        # only mention it, so what is left of the request decides.
        terms = [term for term in terms if term not in product]

    bits = {term: _information(catalog, term) for term in terms}
    forms = {term: _said_as(catalog, _stem(term)) for term in terms}
    ranked = [(repo, *_score(repo, terms, reference, bits, forms)) for repo in catalog.repos]
    # "control my aquarium": no project knows the second word, so whoever has
    # only the first one is not an answer, however short the request is.
    known = {term for _, _, matched in ranked for term in matched}
    lonely = len(known) < len(set(terms))
    # "ardour for mixing audio": somebody who writes the name of a project
    # wants to see it. A name that is a common word says nothing.
    named = {term for term in terms if len(_having(catalog).get(_stem(term), ())) <= RARE_NAME}
    scored = []
    for repo, score, matched_terms in ranked:
        if exact and str(repo.get("full_name")) in exact:
            score = max(score, 1.0)
        elif exact and len(terms) == 1 and matched_terms and not says(repo, terms[0]):
            score *= MENTION_FACTOR
        if str(repo.get("full_name")).lower().rpartition("/")[2] in named:
            score = max(score, REPLACES_SCORE)
        if lonely and len(matched_terms) == 1:
            score *= MENTION_FACTOR
        if str(repo.get("full_name")) in replacing:
            fresh = _recency_factor(repo, reference) * (ARCHIVED_FACTOR if repo.get("archived") else 1.0)
            score = max(score, REPLACES_SCORE * fresh)
            matched_terms = tuple(term for term in terms if term in product or term in matched_terms)
        elif replacing:
            score *= MENTION_FACTOR
        scored.append(_to_candidate(repo, score, matched_terms))

    scored.sort(key=lambda c: (c.full_name not in exact, -c.score, -c.stars, c.full_name))
    result = classify(query, scored, match_threshold, fusion_threshold, terms)
    return SearchResult(
        query=result.query,
        verdict=result.verdict,
        primary=result.primary,
        fusion=result.fusion,
        candidates=tuple(result.candidates[:limit]),
        threshold_used=result.threshold_used,
    )
