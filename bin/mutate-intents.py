#!/usr/bin/env python3
"""Look for searches that drift away from what was asked.

A request and its small variations (another order, a typing error, a synonym, the
other language, polite words around it) mean the same, so they should end in the
same kind of project. The Shannon entropy of the categories they end in measures
how much the answer wanders: 0 is always the same kind, 1 bit is two kinds in equal
parts. Requests no software answers are the control: a MATCH there is a mistake.

The requests come from the notes of the catalog. The phrase under test is removed
from its project first, otherwise the search would only find its own words.

    python bin/mutate-intents.py [--families 240] [--seed 1] [--out FILE.jsonl]
"""
from __future__ import annotations

import argparse
import json
import math
import random
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from rb.mcp_server import load_thresholds  # noqa: E402
from rb.catalog import Catalog  # noqa: E402
from rb.intent import answer  # noqa: E402
from rb.search import STOPWORDS, fold  # noqa: E402

SAME = [set(line.split()) for line in """guardar salvar armazenar
criar gerar produzir
organizar gerenciar administrar
monitorar acompanhar vigiar
baixar descarregar
converter transformar
compartilhar dividir
editar modificar
store save keep
create generate make
organize manage
monitor watch track
convert transform
share send
edit modify""".splitlines()]
AROUND = {"pt": ["quero {}", "preciso de um programa para {} de graça", "como faço para {}?"],
          "en": ["i want to {}", "i need a free tool to {}", "how can i {}?"]}
# Requests nothing in the catalog does, written by hand: a MATCH there is a mistake.
EVERYDAY = ROOT / "data" / "eval" / "everyday-queries.json"


def swap(text: str, pick: random.Random) -> str:
    """Two letters in the wrong order, in the longest word."""
    word = max(text.split(), key=len)
    if len(word) < 6:
        return text
    at = pick.randrange(1, len(word) - 2)
    return text.replace(word, word[:at] + word[at + 1] + word[at] + word[at + 2:], 1)


def mutants(ask: str, other: str, language: str, pick: random.Random) -> dict[str, str]:
    """The same request, said in other ways."""
    words = ask.split()
    mixed = words[:]
    pick.shuffle(mixed)
    out = {"asked": ask, "order": " ".join(mixed), "typing": swap(ask, pick), "language": other,
           "around": pick.choice(AROUND[language]).format(ask), "case": fold(ask).upper()}
    for group in SAME:
        for word in words:
            if fold(word) in group:
                out["synonym"] = ask.replace(word, pick.choice(sorted(group - {fold(word)})), 1)
    plain = [w for w in words if fold(w) not in STOPWORDS]
    if len(plain) > 3:
        gone = pick.choice(plain)
        out["shorter"] = " ".join(w for w in words if w != gone)
    return out


def entropy(kinds: list[str]) -> float:
    """Bits of doubt about the kind of project the same request ends in."""
    total = len(kinds)
    return -sum(n / total * math.log2(n / total) for n in Counter(kinds).values()) + 0.0


_CATALOG = None


def family(work: tuple[str, int, int]) -> dict:
    """One request, its variations and where each one ended."""
    global _CATALOG
    if _CATALOG is None:
        _CATALOG = Catalog.load(ROOT / "data" / "seed" / "repos.json").finished
    name, position, seed = work
    pick = random.Random(f"{seed}:{name}:{position}")
    products = list(_CATALOG.repos)
    at = next(i for i, repo in enumerate(products) if repo["full_name"] == name)
    repo = products[at]
    asks = list(repo["asks"])
    half = len(asks) // 2
    ask, other = asks[position], asks[(position + half) % len(asks)]
    language = "pt" if position < half else "en"
    products[at] = {**repo, "asks": [a for a in asks if a not in (ask, other)]}
    catalog = replace(_CATALOG, repos=tuple(products))
    limits = load_thresholds()
    rows = []
    for how, text in mutants(ask, other, language, pick).items():
        found = answer(catalog, text, *limits)
        first = found.primary or (found.fusion[0] if found.fusion else None)
        rows.append({"how": how, "q": text, "verdict": found.verdict, "repo": first and first.full_name, "kind": first.category if first else "-",
                     "right": bool(first) and (first.full_name == name or first.category == repo["category"] or first.saas_replaced == repo["saas_replaced"])})
    return {"repo": name, "kind": repo["category"], "entropy": round(entropy([r["kind"] for r in rows]), 3), "rows": rows}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--families", type=int, default=240)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    catalog = Catalog.load(ROOT / "data" / "seed" / "repos.json").finished
    pool = [(repo["full_name"], i, args.seed) for repo in catalog.repos for i, ask in enumerate(repo.get("asks") or ())
            if len(repo["asks"]) % 2 == 0 and len(repo["asks"]) >= 4 and not re.search("alternativ", fold(ask))]
    chosen = random.Random(args.seed).sample(pool, min(args.families, len(pool)))
    with ProcessPoolExecutor(3) as many:
        found = list(many.map(family, chosen, chunksize=8))
    if args.out:
        args.out.write_text("".join(json.dumps(one, ensure_ascii=False) + "\n" for one in found))
    rows = [row for one in found for row in one["rows"]]
    print(f"{len(found)} requests, {len(rows)} searches; mean entropy {sum(o['entropy'] for o in found) / len(found):.3f} bits; steady {sum(o['entropy'] == 0 for o in found) / len(found):.1%}")
    for how in dict.fromkeys(row["how"] for row in rows):
        these = [row for row in rows if row["how"] == how]
        match = [row for row in these if row["verdict"] == "MATCH"]
        print(f"  {how:9} {len(these):4}  MATCH {len(match) / len(these):5.1%}  of the same kind {sum(r['right'] for r in match) / max(1, len(match)):5.1%}  GAP {sum(r['verdict'] == 'GAP' for r in these) / len(these):5.1%}")
    control = [row["q"] for row in json.loads(EVERYDAY.read_text())["rows"] if row["expect"] == "GAP"]
    wrong = [(q, r.primary.full_name) for q in control for r in [answer(catalog, q, *load_thresholds())] if r.verdict == "MATCH"]
    print(f"control: {len(wrong)} of {len(control)} requests no software answers got a MATCH")
    for q, name in wrong:
        print("   ", q, "->", name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
