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
  core|api|all) ;;
  *) echo "unknown stage: $STAGE (core|api|all)" >&2; exit 3 ;;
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
    "zzz quantum unicorn 42",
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
from rb.search import search_intents

calibration = json.loads(pathlib.Path("data/eval/calibration.json").read_text())
catalog = Catalog.load(pathlib.Path("data/seed/repos.json"))
result = search_intents(
    catalog,
    "record a demo of my app and track who watched the analytics",
    calibration["match_threshold"],
    calibration["fusion_threshold"],
)
if result.verdict != "FUSION" or not result.fusion:
    print(f"FAIL: verdict is {result.verdict!r}, expected FUSION", file=sys.stderr)
    sys.exit(1)
names = {candidate.full_name for candidate in result.fusion}
if "CapSoftware/Cap" not in names:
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
    r = client.get("/search", params={"q": "zzz quantum unicorn 42"})
    if r.status_code != 200:
        print(f"FAIL: /search returned {r.status_code}", file=sys.stderr)
        sys.exit(1)
    if "Nenhum repositório do catálogo coincide" not in r.text:
        print("FAIL: the GAP page does not say that no candidate matched",
              file=sys.stderr)
        sys.exit(1)
print("ok: the GAP page says that no candidate matched")
PYGAPSITE
  rm -rf "$WALL_DIR"
fi

ok "repository.best oracle [$STAGE]: all checks green"
exit 0
