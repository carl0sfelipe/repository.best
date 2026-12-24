#!/usr/bin/env bash
# oracle.sh — the gate for the repository.best MVP.
#
# Usage: bash bin/oracle.sh [stage]
#   stage "core" (default) — catalog + search engine + verdict + calibration + tests
#   stage "api"            — core, plus the HTTP API answers
#   stage "all"            — api, plus the MCP server and the site
#
# Exit 0 = the work exists and behaves as specified.
# Exit 1 = the work is missing (the expected state before the dispatch).
#
# Every check below proves a PROPERTY, not the existence of a file. A file that
# exists but holds the wrong thing must fail here.
set -uo pipefail
cd "$(dirname "$0")/.."

STAGE="${1:-core}"
case "$STAGE" in
  core|api|all|i18n) ;;
  *) echo "unknown stage: $STAGE (core|api|all|i18n)" >&2; exit 3 ;;
esac

fail() { echo "FAIL: $*" >&2; exit 1; }
ok()   { echo "ok: $*"; }

# ── 1. the catalog is loaded from REAL data ──────────────────────────────────
test -f data/seed/repos.json || fail "data/seed/repos.json missing"
python3 - <<'PY' || exit 1
import json, sys, pathlib
d = json.loads(pathlib.Path("data/seed/repos.json").read_text())
repos = d.get("repos") or []
if len(repos) < 40:
    print(f"FAIL: catalog has {len(repos)} repos, expected at least 40", file=sys.stderr)
    sys.exit(1)
for r in repos:
    if not r.get("full_name") or "/" not in r["full_name"]:
        print(f"FAIL: repo without full_name: {r}", file=sys.stderr)
        sys.exit(1)
    if not isinstance(r.get("stars"), int):
        print(f"FAIL: repo without integer stars: {r.get('full_name')}", file=sys.stderr)
        sys.exit(1)
    if not r.get("pushed_at"):
        print(f"FAIL: repo without pushed_at: {r.get('full_name')}", file=sys.stderr)
        sys.exit(1)
    if "archived" not in r:
        print(f"FAIL: repo without archived flag: {r.get('full_name')}", file=sys.stderr)
        sys.exit(1)
print(f"ok: catalog has {len(repos)} real repos with required fields")
PY

# ── 2. the search engine answers the three verdicts ─────────────────────────
test -f src/rb/search.py || fail "src/rb/search.py missing"
test -f src/rb/verdict.py || fail "src/rb/verdict.py missing"

# ── 3. the labeled evaluation set exists and is well formed ─────────────────
test -f data/eval/labeled-queries.json || fail "data/eval/labeled-queries.json missing"
test -f data/eval/calibration.json || fail "data/eval/calibration.json missing (thresholds not calibrated)"

# ── 4. the calibration is measured, not asserted ────────────────────────────
python3 - <<'PY' || exit 1
import json, sys, pathlib
c = json.loads(pathlib.Path("data/eval/calibration.json").read_text())
for key in ("match_threshold", "fusion_threshold", "accuracy", "measured_at", "queries_total"):
    if key not in c:
        print(f"FAIL: calibration.json missing key {key}", file=sys.stderr)
        sys.exit(1)
if not (0.0 < c["match_threshold"] < 1.0):
    print(f"FAIL: match_threshold out of range: {c['match_threshold']}", file=sys.stderr)
    sys.exit(1)
if c["queries_total"] < 20:
    print(f"FAIL: calibration measured on {c['queries_total']} queries, expected >= 20", file=sys.stderr)
    sys.exit(1)
print(f"ok: calibration measured on {c['queries_total']} queries, "
      f"accuracy {c['accuracy']:.3f}, thresholds {c['match_threshold']}/{c['fusion_threshold']}")
PY

# ── 4b. the calibration test file exists ────────────────────────────────────
test -f tests/test_calibration.py || fail "tests/test_calibration.py missing"

# ── 5. the python interpreter to test with ──────────────────────────────────
if [ -x .venv/bin/python ]; then
  PY=.venv/bin/python
elif command -v python3 >/dev/null 2>&1; then
  PY=python3
else
  fail "no python interpreter"
fi

# ── 4c. among equally-scoring candidates, the more popular one ranks first ──
"$PY" - <<'PYRANK' || exit 1
import json, sys, pathlib
sys.path.insert(0, "src")
from rb.catalog import Catalog
from rb.search import search_intents

calibration = json.loads(pathlib.Path("data/eval/calibration.json").read_text())
catalog = Catalog.load(pathlib.Path("data/seed/repos.json"))
result = search_intents(
    catalog,
    "heroku alternative to deploy docker apps",
    calibration["match_threshold"],
    calibration["fusion_threshold"],
)
cands = result.candidates
for a, b in zip(cands, cands[1:]):
    if abs(a.score - b.score) < 1e-9 and a.stars < b.stars:
        print(f"FAIL: {a.full_name} ({a.stars} stars) ranks above "
              f"{b.full_name} ({b.stars} stars) at the same score", file=sys.stderr)
        sys.exit(1)
print("ok: equal scores are ordered by popularity")
PYRANK

# ── 4d. a search that matches nothing has no ranked candidate ──────────────
"$PY" - <<'PYGAP' || exit 1
import json, sys, pathlib
sys.path.insert(0, "src")
from rb.catalog import Catalog
from rb.search import search_intents

calibration = json.loads(pathlib.Path("data/eval/calibration.json").read_text())
catalog = Catalog.load(pathlib.Path("data/seed/repos.json"))
result = search_intents(
    catalog,
    "zzz xylophone unicorn 99",
    calibration["match_threshold"],
    calibration["fusion_threshold"],
)
if result.verdict != "GAP":
    print(f"FAIL: verdict is {result.verdict!r}, expected GAP", file=sys.stderr)
    sys.exit(1)
if result.candidates:
    print(f"FAIL: a search that matched nothing has {len(result.candidates)} "
          "candidates", file=sys.stderr)
    sys.exit(1)
for candidate in result.candidates:
    if candidate.score <= 0:
        print(f"FAIL: {candidate.full_name} is ranked with score "
              f"{candidate.score}", file=sys.stderr)
        sys.exit(1)
print("ok: a search that matches nothing has no ranked candidate")
PYGAP

# ── 4e. the pair of a fusion answers two different halves ──────────────────
"$PY" - <<'PYFUSION' || exit 1
import json, sys, pathlib
sys.path.insert(0, "src")
from rb.catalog import Catalog
from rb.intent import answer

calibration = json.loads(pathlib.Path("data/eval/calibration.json").read_text())
catalog = Catalog.load(pathlib.Path("data/seed/repos.json"))
# The answer of the site, the API and the MCP server.
result = answer(
    catalog,
    "record a demo of my app and track who watched the analytics",
    calibration["match_threshold"],
    calibration["fusion_threshold"],
)
if result.verdict != "FUSION" or not result.fusion:
    print(f"FAIL: verdict is {result.verdict!r}, expected FUSION", file=sys.stderr)
    sys.exit(1)
names = {candidate.full_name for candidate in result.fusion}
# Two projects of the catalog record a screen; either is the right half.
if not {"CapSoftware/Cap", "obsproject/obs-studio"} & names:
    print(f"FAIL: the fusion pair {sorted(names)} dropped the complementary "
          "half of the question", file=sys.stderr)
    sys.exit(1)
if {"plausible/analytics", "PostHog/posthog"} <= names:
    print(f"FAIL: the fusion pair {sorted(names)} is two repositories of the "
          "same category answering the same half", file=sys.stderr)
    sys.exit(1)
print(f"ok: the fusion pair is complementary ({', '.join(sorted(names))})")
PYFUSION

# ── 6. the tests pass ───────────────────────────────────────────────────────
"$PY" -m pytest tests -q 2>&1 | tail -5
rc=${PIPESTATUS[0]}
[ "$rc" -eq 0 ] || fail "pytest failed (rc=$rc)"

# ── 7. the HTTP API answers ─────────────────────────────────────────────────
if [ "$STAGE" = "api" ] || [ "$STAGE" = "all" ]; then
  test -f src/rb/api.py || fail "src/rb/api.py missing"
  "$PY" - <<'PYAPI' || exit 1
import sys
try:
    from fastapi.testclient import TestClient
except Exception as exc:
    print(f"FAIL: cannot import fastapi TestClient: {exc}", file=sys.stderr)
    sys.exit(1)
from rb.api import create_app
client = TestClient(create_app())
r = client.get("/api/search", params={"q": "alternative to datadog for logs"})
if r.status_code != 200:
    print(f"FAIL: /api/search returned {r.status_code}", file=sys.stderr)
    sys.exit(1)
body = r.json()
if body.get("verdict") not in ("MATCH", "FUSION", "GAP"):
    print(f"FAIL: verdict is {body.get('verdict')!r}", file=sys.stderr)
    sys.exit(1)
r = client.get("/api/unanswered")
if r.status_code != 200 or not isinstance(r.json(), list):
    print(f"FAIL: /api/unanswered returned {r.status_code}", file=sys.stderr)
    sys.exit(1)
r = client.get("/api/repos/coollabsio/coolify")
if r.status_code != 200:
    print(f"FAIL: /api/repos/<name> returned {r.status_code}", file=sys.stderr)
    sys.exit(1)
print("ok: HTTP API answers with the right shapes")
PYAPI
fi

# ── 8. the site and the agent-facing contract ───────────────────────────────
if [ "$STAGE" = "all" ]; then
  test -f src/rb/site.py || fail "src/rb/site.py missing"
  test -f src/rb/bestmodel.py || fail "src/rb/bestmodel.py missing"
  test -f src/rb/templates.py || fail "src/rb/templates.py missing"
  test -f llms.txt || fail "llms.txt missing"
  "$PY" - <<'PYSITE' || exit 1
import sys
try:
    from fastapi.testclient import TestClient
except Exception as exc:
    print(f"FAIL: cannot import fastapi TestClient: {exc}", file=sys.stderr)
    sys.exit(1)
from rb.api import create_app
with TestClient(create_app()) as client:
    r = client.get("/")
    if r.status_code != 200 or "repository.best" not in r.text:
        print(f"FAIL: / returned {r.status_code}", file=sys.stderr)
        sys.exit(1)
    r = client.get("/search", params={"q": "alternative to datadog for logs"})
    if r.status_code != 200:
        print(f"FAIL: /search returned {r.status_code}", file=sys.stderr)
        sys.exit(1)
    r = client.get("/repos/coollabsio/coolify")
    if r.status_code != 200 or "coolify" not in r.text:
        print(f"FAIL: /repos/<name> returned {r.status_code}", file=sys.stderr)
        sys.exit(1)
    r = client.get("/unanswered")
    if r.status_code != 200:
        print(f"FAIL: /unanswered returned {r.status_code}", file=sys.stderr)
        sys.exit(1)
    r = client.get("/llms.txt")
    if r.status_code != 200 or "model-pick-v1" not in r.text:
        print(f"FAIL: /llms.txt returned {r.status_code}", file=sys.stderr)
        sys.exit(1)
print("ok: the site serves every page and the agent contract")
PYSITE

  # A search the catalog does not cover says so, instead of listing
  # repositories that matched nothing. The wall of the check is a throwaway
  # database: the oracle does not write in the tracked one.
  WALL_DIR="$(mktemp -d)"
  RB_WALL_DB_PATH="$WALL_DIR/wall.sqlite3" "$PY" - <<'PYGAPSITE' || exit 1
import sys
try:
    from fastapi.testclient import TestClient
except Exception as exc:
    print(f"FAIL: cannot import fastapi TestClient: {exc}", file=sys.stderr)
    sys.exit(1)
from rb.api import create_app
with TestClient(create_app()) as client:
    r = client.get("/search", params={"q": "zzz xylophone unicorn 99"})
    if r.status_code != 200:
        print(f"FAIL: /search returned {r.status_code}", file=sys.stderr)
        sys.exit(1)
    if "Nenhum repositório do catálogo coincide" not in r.text:
        print("FAIL: the GAP page does not say that no candidate matched",
              file=sys.stderr)
        sys.exit(1)
    # O outro GAP: a busca não é coberta, mas há vizinhos. A página tem de
    # dizer que nenhum deles cobre — senão "Não existe" em cima de "Candidatos
    # ranqueados" se lê como se a lista fosse a resposta.
    near = client.get("/search", params={"q": "controlar meu aquário"})
    if near.status_code != 200:
        print(f"FAIL: /search returned {near.status_code}", file=sys.stderr)
        sys.exit(1)
    if "Não existe" not in near.text:
        print("FAIL: the near-miss search is not a GAP", file=sys.stderr)
        sys.exit(1)
    if "Nenhum deles cobre a busca inteira" not in near.text:
        print("FAIL: the GAP page with near candidates does not say that "
              "none of them covers the search", file=sys.stderr)
        sys.exit(1)
print("ok: the GAP page says that no candidate matched")
PYGAPSITE
  rm -rf "$WALL_DIR"

  # The widget of the bestmodel appears only on the repositories that run a
  # model, and the maturity panel appears only where there is a collection.
  MATURITY_DIR="$(mktemp -d)"
  RB_MATURITY_DB="$MATURITY_DIR/maturity.sqlite3" "$PY" - <<'PYWIDGET' || exit 1
import json, os, pathlib, sys
sys.path.insert(0, "src")
try:
    from fastapi.testclient import TestClient
except Exception as exc:
    print(f"FAIL: cannot import fastapi TestClient: {exc}", file=sys.stderr)
    sys.exit(1)

# The curated list is a judgement about the catalog: every repository on it
# has to be a repository of the catalog, with a reason and valid intents.
config = json.loads(pathlib.Path("data/model-widget.json").read_text(encoding="utf-8"))
catalog = json.loads(pathlib.Path("data/seed/repos.json").read_text(encoding="utf-8"))
known = {repo["full_name"] for repo in catalog["repos"]}
for full_name, entry in (config.get("repos") or {}).items():
    if full_name not in known:
        print(f"FAIL: the curated list has {full_name}, which the catalog "
              "does not have", file=sys.stderr)
        sys.exit(1)
    if not (entry.get("reason") or "").strip():
        print(f"FAIL: the curated entry of {full_name} has no reason",
              file=sys.stderr)
        sys.exit(1)
    for intent in entry.get("intents") or []:
        if intent not in ("audio", "chat", "image.generate", "vision"):
            print(f"FAIL: {full_name} has an unknown intent {intent!r}",
                  file=sys.stderr)
            sys.exit(1)

from rb.api import create_app
MACHINE = {"gpu": "rtx-3090-24gb", "vram": 24}
with TestClient(create_app()) as client:
    # The section of the local model asks the question of the token
    # independence before it asks the source anything.
    bare = client.get("/repos/anomalyco/opencode")
    if bare.status_code != 200:
        print(f"FAIL: /repos/anomalyco/opencode returned {bare.status_code}",
              file=sys.stderr)
        sys.exit(1)
    for wanted in ("Independência de tokens", "camada de tokens",
                   "rodar este projeto localmente", 'name="gpu"'):
        if wanted not in bare.text:
            print(f"FAIL: the local section does not show {wanted!r}",
                  file=sys.stderr)
            sys.exit(1)
    if "VRAM pico" in bare.text:
        print("FAIL: the widget answered before the reader named a machine",
              file=sys.stderr)
        sys.exit(1)
    harness = client.get("/repos/anomalyco/opencode", params=MACHINE)
    if harness.status_code != 200:
        print(f"FAIL: /repos/anomalyco/opencode returned {harness.status_code}",
              file=sys.stderr)
        sys.exit(1)
    if "Modelo local no agente de código" not in harness.text:
        print("FAIL: the widget is not on the repository that runs a model",
              file=sys.stderr)
        sys.exit(1)
    other = client.get("/repos/coollabsio/coolify", params=MACHINE)
    if other.status_code != 200:
        print(f"FAIL: /repos/coollabsio/coolify returned {other.status_code}",
              file=sys.stderr)
        sys.exit(1)
    if "VRAM pico" in other.text or "Modelo local no agente de código" in other.text:
        print("FAIL: the widget is on a repository that does not run a model",
              file=sys.stderr)
        sys.exit(1)
    if "Maturidade do projeto" in other.text:
        print("FAIL: a repository without a collection shows a panel of zeros",
              file=sys.stderr)
        sys.exit(1)
print("ok: the widget is only where it makes sense")
PYWIDGET

  # With a collection, the page shows the measured numbers of the project.
  RB_MATURITY_DB="$MATURITY_DIR/maturity.sqlite3" "$PY" - <<'PYMATURITY' || exit 1
import os, sys
sys.path.insert(0, "src")
try:
    from fastapi.testclient import TestClient
except Exception as exc:
    print(f"FAIL: cannot import fastapi TestClient: {exc}", file=sys.stderr)
    sys.exit(1)
from rb.maturity import Maturity, MaturityStore
from rb.api import create_app

store = MaturityStore(os.environ["RB_MATURITY_DB"])
store.save(
    Maturity(
        full_name="coollabsio/coolify",
        collected_at="2026-11-18T10:00:00Z",
        stars=1000,
        forks=10,
        watchers=5,
        open_issues=3,
        created_at="2024-01-01T00:00:00Z",
        pushed_at="2026-11-17T00:00:00Z",
        commits_total=1000,
        commits_weeks=tuple([10] * 52),
        prs_open=40,
        merged_months=(("2026-11", 10, 2.0), ("2026-10", 12, 3.0), ("2026-09", 8, 4.0)),
        contributors_total=20,
        top_contributor="alice",
        top_contributor_share=0.25,
        releases_total=30,
        releases_12m=4,
    )
)

with TestClient(create_app()) as client:
    page = client.get("/repos/coollabsio/coolify")
    if page.status_code != 200:
        print(f"FAIL: /repos/coollabsio/coolify returned {page.status_code}",
              file=sys.stderr)
        sys.exit(1)
    for wanted in ("Maturidade do projeto", "Commits por semana",
                   "Pull requests mesclados por mês", "Curva de estrelas",
                   "<h3>Tempo até o merge</h3>",
                   "Quem segura o projeto", "PRs abertos hoje",
                   'data-tc="', 'class="ask"', 'class="tc-x"', 'class="insight"'):
        if wanted not in page.text:
            print(f"FAIL: the maturity panel does not show {wanted!r}",
                  file=sys.stderr)
            sys.exit(1)
    if "1.000" not in page.text:
        print("FAIL: the panel does not show the measured number of commits",
              file=sys.stderr)
        sys.exit(1)

# A month with more merged pull requests than one search answer holds is
# measured on a sample. The page has to say so.
store.save(
    Maturity(
        full_name="grafana/grafana",
        collected_at="2026-11-18T10:00:00Z",
        stars=1000,
        forks=10,
        watchers=5,
        open_issues=3,
        created_at="2024-01-01T00:00:00Z",
        pushed_at="2026-11-17T00:00:00Z",
        commits_total=1000,
        commits_weeks=tuple([10] * 52),
        merged_months=(("2026-11", 10, 2.0), ("2026-10", 500, 3.0), ("2026-09", 8, 4.0)),
        contributors_total=20,
        top_contributor="alice",
        top_contributor_share=0.25,
        releases_total=30,
        releases_12m=4,
    )
)

with TestClient(create_app()) as client:
    page = client.get("/repos/grafana/grafana")
    if page.status_code != 200:
        print(f"FAIL: /repos/grafana/grafana returned {page.status_code}",
              file=sys.stderr)
        sys.exit(1)
    for wanted in ("numa amostra", "100 PRs", "medida numa amostra de 100"):
        if wanted not in page.text:
            print(f"FAIL: the panel does not declare the sample ({wanted!r})",
                  file=sys.stderr)
            sys.exit(1)
print("ok: the maturity panel shows the measured numbers")
PYMATURITY

  # The governance: the OpenSSF Scorecard and the community profile, as
  # they are read and as the page shows them.
  RB_MATURITY_DB="$MATURITY_DIR/maturity.sqlite3" "$PY" - <<'PYGOV' || exit 1
import os, sys
sys.path.insert(0, "src")
try:
    from fastapi.testclient import TestClient
except Exception as exc:
    print(f"FAIL: cannot import fastapi TestClient: {exc}", file=sys.stderr)
    sys.exit(1)
from rb.governance import Community, Scorecard
from rb.maturity import Maturity, MaturityStore
from rb.api import create_app

store = MaturityStore(os.environ["RB_MATURITY_DB"])
store.save(
    Maturity(
        full_name="coollabsio/coolify",
        collected_at="2026-11-18T10:00:00Z",
        stars=1000,
        commits_total=1000,
        commits_weeks=tuple([10] * 52),
    )
)
store.save_scorecard(
    Scorecard(
        full_name="coollabsio/coolify",
        date="2026-11-09",
        score=7.4,
        checks=(("Maintained", 10, "30 commits nos ultimos 90 dias"),
                ("Branch-Protection", -1, "internal error")),
    )
)
store.save_community(
    Community(
        full_name="coollabsio/coolify",
        health=87,
        files=(("README", True), ("Modelo de issue", False)),
        license="AGPL-3.0",
        rulesets=3,
        rulesets_active=2,
    )
)

with TestClient(create_app()) as client:
    page = client.get("/repos/coollabsio/coolify")
    if page.status_code != 200:
        print(f"FAIL: /repos/coollabsio/coolify returned {page.status_code}",
              file=sys.stderr)
        sys.exit(1)
    for wanted in ("Governança e segurança", "OpenSSF Scorecard",
                   "A saúde do projeto", "7,4", "09/11/2026",
                   "Modelo de issue"):
        if wanted not in page.text:
            print(f"FAIL: the panel does not show {wanted!r}", file=sys.stderr)
            sys.exit(1)
    # A varredura que não alcançou o repositório se declara: nenhum número,
    # nenhum zero, e a frase que diz o que houve.
    store.save(
        Maturity(
            full_name="anomalyco/opencode",
            collected_at="2026-11-18T10:00:00Z",
            stars=100,
            commits_total=100,
            commits_weeks=tuple([10] * 52),
        )
    )
    store.save_scorecard(
        Scorecard(
            full_name="anomalyco/opencode",
            date="",
            score=None,
            checks=(),
            missing="o OpenSSF ainda não examinou este repositório",
        )
    )
    unscanned = client.get("/repos/anomalyco/opencode")
    if unscanned.status_code != 200:
        print(f"FAIL: /repos/anomalyco/opencode returned "
              f"{unscanned.status_code}", file=sys.stderr)
        sys.exit(1)
    if "ainda não examinou este repositório" not in unscanned.text:
        print("FAIL: the panel hides the fact that the OpenSSF scan did not "
              "reach this repository", file=sys.stderr)
        sys.exit(1)
print("ok: the panel shows the governance of the project")
PYGOV

  # Two repositories side by side: the comparison answers with the numbers of
  # the two, and with the curves on the same scale.
  RB_MATURITY_DB="$MATURITY_DIR/maturity.sqlite3" "$PY" - <<'PYCOMPARE' || exit 1
import os, sys
sys.path.insert(0, "src")
try:
    from fastapi.testclient import TestClient
except Exception as exc:
    print(f"FAIL: cannot import fastapi TestClient: {exc}", file=sys.stderr)
    sys.exit(1)
from rb.maturity import Maturity, MaturityStore
from rb.api import create_app

store = MaturityStore(os.environ["RB_MATURITY_DB"])
for name, stars, weeks in (("grafana/grafana", 1000, 30),
                           ("anomalyco/opencode", 100, 5)):
    store.save(
        Maturity(
            full_name=name,
            collected_at="2026-11-18T10:00:00Z",
            stars=stars,
            forks=10,
            watchers=5,
            open_issues=3,
            created_at="2024-01-01T00:00:00Z",
            pushed_at="2026-11-17T00:00:00Z",
            commits_total=1000,
            commits_weeks=tuple([weeks] * 52),
            prs_open=40,
            merged_months=(("2026-11", 10, 2.0), ("2026-10", 12, 3.0),
                           ("2026-09", 8, 4.0)),
            contributors_total=20,
            top_contributor="alice",
            top_contributor_share=0.25,
            releases_total=30,
            releases_12m=4,
        )
    )

with TestClient(create_app()) as client:
    page = client.get("/compare", params={"a": "grafana/grafana",
                                         "b": "anomalyco/opencode"})
    if page.status_code != 200:
        print(f"FAIL: /compare returned {page.status_code}", file=sys.stderr)
        sys.exit(1)
    for wanted in ("Número a número", "Curvas lado a lado",
                   "grafana/grafana", "anomalyco/opencode",
                   "Estrelas"):
        if wanted not in page.text:
            print(f"FAIL: the comparison does not show {wanted!r}",
                  file=sys.stderr)
            sys.exit(1)
    # Without a pair the page asks which two, instead of failing.
    empty = client.get("/compare")
    if empty.status_code != 200 or "Comparar dois repositórios" not in empty.text:
        print("FAIL: /compare without a pair does not ask for one",
              file=sys.stderr)
        sys.exit(1)
print("ok: the comparison of two repositories answers")
PYCOMPARE
  rm -rf "$MATURITY_DIR"
fi

# ── 9. the site answers in the language of the reader ───────────────────────
if [ "$STAGE" = "i18n" ] || [ "$STAGE" = "all" ]; then
  test -f bin/extract-i18n.py || fail "bin/extract-i18n.py missing"

  # The English reading of the pages has no Portuguese left in it, and the
  # numbers and the dates follow the language of the reader. The pages are
  # rendered with controlled data, so what is measured is the text of the
  # code and not the content of the catalog.
  "$PY" bin/extract-i18n.py --gate || fail "the English page still shows Portuguese"

  # The second language is an addition, never a rewrite: the page in
  # Portuguese reads exactly as it read before the translation.
  "$PY" bin/check-i18n-pt.py || fail "the Portuguese reading changed"

  "$PY" - <<'PYLANG' || exit 1
import sys
sys.path.insert(0, "src")
try:
    from fastapi.testclient import TestClient
except Exception as exc:
    print(f"FAIL: cannot import fastapi TestClient: {exc}", file=sys.stderr)
    sys.exit(1)
from rb.api import create_app

with TestClient(create_app()) as client:
    default = client.get("/")
    if default.status_code != 200:
        print(f"FAIL: / returned {default.status_code}", file=sys.stderr)
        sys.exit(1)
    if '<html lang="pt-BR">' not in default.text:
        print("FAIL: the page without a language is not pt-BR", file=sys.stderr)
        sys.exit(1)
    # The link that changes the language is in both readings.
    if "lang=en" not in default.text:
        print("FAIL: the Portuguese page has no link to the English one",
              file=sys.stderr)
        sys.exit(1)

    english = client.get("/", params={"lang": "en"})
    if english.status_code != 200:
        print(f"FAIL: /?lang=en returned {english.status_code}", file=sys.stderr)
        sys.exit(1)
    if '<html lang="en">' not in english.text:
        print("FAIL: the page asked for English does not answer in English",
              file=sys.stderr)
        sys.exit(1)
    if "lang=pt" not in english.text:
        print("FAIL: the English page has no link to the Portuguese one",
              file=sys.stderr)
        sys.exit(1)

    # The choice of the reader stays: the cookie carries it to the next page.
    again = client.get("/unanswered", cookies={"rb_lang": "en"})
    if '<html lang="en">' not in again.text:
        print("FAIL: the cookie does not carry the language of the reader",
              file=sys.stderr)
        sys.exit(1)

    # A language that does not exist is not a crash: the page answers in
    # the default language.
    unknown = client.get("/", params={"lang": "xx"})
    if unknown.status_code != 200 or '<html lang="pt-BR">' not in unknown.text:
        print("FAIL: an unknown language does not fall back to the default",
              file=sys.stderr)
        sys.exit(1)
print("ok: the page answers in the language of the reader")
PYLANG
fi

ok "repository.best oracle [$STAGE]: all checks green"
exit 0
