"""Measure the MATCH and FUSION thresholds against the labeled queries.

Run from the repository root:

    python3 -m rb.calibrate

The thresholds are not guessed: every candidate pair of thresholds is scored
against the labeled evaluation set, and the pair with the highest accuracy
wins. The measurement is written to data/eval/calibration.json.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

from rb.catalog import Catalog
from rb.intent import answer
from rb.search import search_intents, tokenize
from rb.verdict import strongest_pair

# The repository root is two levels above this file (src/rb/calibrate.py).
REPO_ROOT = Path(__file__).resolve().parents[2]
CATALOG_PATH = REPO_ROOT / "data" / "seed" / "repos.json"
LABELED_QUERIES_PATH = REPO_ROOT / "data" / "eval" / "labeled-queries.json"
EVERYDAY_QUERIES_PATH = REPO_ROOT / "data" / "eval" / "everyday-queries.json"
CALIBRATION_PATH = REPO_ROOT / "data" / "eval" / "calibration.json"

# The threshold grid that is searched. Both thresholds live in the same
# 0..1 scale as a candidate score.
MATCH_GRID = [round(0.10 + 0.02 * step, 2) for step in range(41)]
FUSION_GRID = [round(0.05 + 0.02 * step, 2) for step in range(28)]

VERDICTS = ("MATCH", "FUSION", "GAP")


def load_labeled_queries(path: Path = LABELED_QUERIES_PATH) -> list[dict]:
    """The labeled queries, as a list of {"q", "expect", "category"} rows."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return list(raw.get("rows") or ())


def strengths(catalog: Catalog, rows: list[dict]) -> list[tuple[str, float, float]]:
    """For every labeled row: the expected verdict, the score of the best
    candidate and the score of the best pair.

    What is measured is the answer a visitor gets, and not only the words: a
    request made of known needs, or with a described pair, has an answer that
    does not depend on the thresholds. It counts as a certain score.

    None of the three depends on the thresholds, so each query is scored
    once, and not once for every pair of thresholds of the grid.
    """
    measured = []
    certain = {"MATCH": (1.0, 0.0), "FUSION": (0.0, 1.0), "GAP": (-1.0, -1.0)}
    for row in rows:
        known = answer(catalog, row["q"], 2.0, 2.0)
        if known.parts or known.verdict != "GAP":
            measured.append((row["expect"], *certain[known.verdict]))
            continue
        ranked = search_intents(catalog, row["q"], 2.0, 2.0, limit=len(catalog.repos)).candidates
        _, pair_score = strongest_pair(ranked, tokenize(row["q"]))
        measured.append((row["expect"], ranked[0].score if ranked else -1.0, pair_score if ranked else -1.0))
    return measured


def measure(
    measured: list[tuple[str, float, float]],
    match_threshold: float,
    fusion_threshold: float,
) -> tuple[int, dict[str, int]]:
    """Count the hits per expected verdict, with the rule of `classify`."""
    per_verdict = {verdict: 0 for verdict in VERDICTS}
    for expected, best, pair in measured:
        if best >= match_threshold:
            verdict = "MATCH"
        elif pair > 0 and pair >= fusion_threshold:
            verdict = "FUSION"
        else:
            verdict = "GAP"
        if verdict == expected:
            per_verdict[expected] += 1
    return sum(per_verdict.values()), per_verdict


def calibrate(
    catalog: Catalog,
    rows: list[dict],
    match_grid: list[float] = MATCH_GRID,
    fusion_grid: list[float] = FUSION_GRID,
) -> tuple[float, float, float, dict[str, int]]:
    """Search the threshold grid and return the best combination.

    The best combination is the one with the highest accuracy. Ties are
    broken by the SMALLER match_threshold first and then by the SMALLER
    fusion_threshold, so the search prefers the most conservative (highest)
    bar that still explains the labeled data.
    """
    measured = strengths(catalog, rows)
    best = None
    for match_threshold in match_grid:
        for fusion_threshold in fusion_grid:
            hits, per_verdict = measure(measured, match_threshold, fusion_threshold)
            accuracy = hits / len(rows) if rows else 0.0
            key = (-accuracy, match_threshold, fusion_threshold)
            if best is None or key < best[0]:
                best = (key, match_threshold, fusion_threshold, accuracy, per_verdict)
    assert best is not None
    _, match_threshold, fusion_threshold, accuracy, per_verdict = best
    return match_threshold, fusion_threshold, accuracy, per_verdict


def main() -> int:
    catalog = Catalog.load(CATALOG_PATH)
    rows = load_labeled_queries() + load_labeled_queries(EVERYDAY_QUERIES_PATH)
    if not rows:
        print("no labeled queries to calibrate against", flush=True)
        return 1

    match_threshold, fusion_threshold, accuracy, per_verdict = calibrate(catalog, rows)

    total = {verdict: 0 for verdict in VERDICTS}
    for row in rows:
        expected = row["expect"]
        if expected in total:
            total[expected] += 1

    payload = {
        "match_threshold": match_threshold,
        "fusion_threshold": fusion_threshold,
        "accuracy": accuracy,
        "measured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "queries_total": len(rows),
        "per_verdict": {
            verdict: {
                "correct": per_verdict[verdict],
                "total": total[verdict],
            }
            for verdict in VERDICTS
        },
    }
    CALIBRATION_PATH.parent.mkdir(parents=True, exist_ok=True)
    CALIBRATION_PATH.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    print(f"catalog: {len(catalog.repos)} repos from {CATALOG_PATH}")
    print(f"labeled queries: {len(rows)}")
    for verdict in VERDICTS:
        stats = payload["per_verdict"][verdict]
        share = stats["correct"] / stats["total"] if stats["total"] else 0.0
        print(f"  {verdict:6} {stats['correct']}/{stats['total']}  ({share:.3f})")
    print(f"accuracy: {accuracy:.3f}")
    print(f"match_threshold: {match_threshold}")
    print(f"fusion_threshold: {fusion_threshold}")
    print(f"written: {CALIBRATION_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
