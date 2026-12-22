#!/usr/bin/env python3
"""read-licenses.py — name the licences GitHub did not recognize.

GitHub answers NOASSERTION when a licence file has something more than the
standard text. This reads the file of each of those projects and looks for the
title of a known licence. What it finds goes to data/seed/notes.json; a project
with no clear answer stays as it was, because a wrong licence is worse than none.

Usage: GITHUB_TOKEN=... python bin/read-licenses.py [--dry-run]
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from rb import vault  # noqa: E402

SEED, NOTES = ROOT / "data" / "seed" / "repos.json", ROOT / "data" / "seed" / "notes.json"

# The sentence each text opens with. A file that has two of them, such as an
# open core with a paid folder, is not one licence: it is left alone.
TITLES = {
    "AGPL-3.0": r"GNU AFFERO GENERAL PUBLIC LICENSE\s+Version 3",
    "LGPL-3.0": r"GNU LESSER GENERAL PUBLIC LICENSE\s+Version 3",
    "LGPL-2.1": r"GNU LESSER GENERAL PUBLIC LICENSE\s+Version 2\.1",
    "GPL-3.0": r"GNU GENERAL PUBLIC LICENSE\s+Version 3",
    "GPL-2.0": r"GNU GENERAL PUBLIC LICENSE\s+Version 2",
    "Apache-2.0": r"Apache License,?\s+Version 2\.0",
    "MPL-2.0": r"Mozilla Public License,? Version 2\.0",
    "MIT": r"Permission is hereby granted, free of charge, to any person obtaining a copy",
    "BSD-3-Clause": r"Neither the name of .{0,120}? nor the names of",
    "BUSL-1.1": r"Business Source License 1\.1",
    "SSPL-1.0": r"Server Side Public License",
    "Elastic-2.0": r"Elastic License 2\.0",
    "PolyForm": r"PolyForm \w+ License",
}
# Words that say a standard text was changed: then its name would mislead.
CHANGED = r"enterprise|commercial licen[cs]e|additional (?:terms|conditions|restrictions)|commons clause|multi-tenant|sustainable use|fair.code|except (?:for|as)|other than|portions of|branding"


def named(text: str) -> str | None:
    """The one licence of a file, or None when it is not clear."""
    flat = " ".join(text.split())
    found = [name for name, title in TITLES.items() if re.search(title, flat, re.I)]
    if len(found) != 1:
        return None
    # The standard texts mention some of these words themselves, far down.
    head = flat[:1500] if found[0] != "MIT" else flat
    return None if re.search(CHANGED, head, re.I) else found[0]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    key = os.environ.get("GITHUB_TOKEN") or vault.read("github")
    names = [repo["full_name"] for repo in json.loads(SEED.read_text(encoding="utf-8"))["repos"]
             if repo.get("license_spdx") == "NOASSERTION"]

    with httpx.Client(timeout=30, follow_redirects=True, headers={
            "Authorization": f"Bearer {key}", "User-Agent": "repository-best"}) as http:
        def read(name: str) -> tuple[str, str | None]:
            answer = http.get(f"https://api.github.com/repos/{name}/license")
            if answer.status_code != 200:
                return name, None
            return name, named(base64.b64decode(answer.json().get("content") or "").decode("utf-8", "replace"))

        with ThreadPoolExecutor(6) as pool:
            results = list(pool.map(read, names))
    notes = json.loads(NOTES.read_text(encoding="utf-8")) if NOTES.is_file() else {}
    for name, licence in results:
        print(f"{name:45} {licence or '-'}")
        if licence:
            notes.setdefault(name, {})["license_spdx"] = licence
    if not args.dry_run:
        NOTES.write_text(json.dumps(notes, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
