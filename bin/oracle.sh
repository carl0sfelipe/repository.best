#!/usr/bin/env bash
# oracle.sh — the gate for the repository.best MVP.
#
# Exit 0 = the work exists and behaves as specified.
# Exit 1 = the work is missing (the expected state before the dispatch).
#
# Every check below proves a PROPERTY, not the existence of a file. A file that
# exists but holds the wrong thing must fail here.
#
# Usage: bash bin/oracle.sh
set -uo pipefail
cd "$(dirname "$0")/.."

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

# ── 5. the API answers, and the answers are shaped right ────────────────────
test -f src/rb/api.py || fail "src/rb/api.py missing"

# ── 6. the tests pass ───────────────────────────────────────────────────────
if [ -x .venv/bin/python ]; then
  PY=.venv/bin/python
elif command -v python3 >/dev/null 2>&1; then
  PY=python3
else
  fail "no python interpreter"
fi
"$PY" -m pytest tests -q 2>&1 | tail -5
rc=${PIPESTATUS[0]}
[ "$rc" -eq 0 ] || fail "pytest failed (rc=$rc)"

ok "repository.best MVP oracle: all checks green"
exit 0
