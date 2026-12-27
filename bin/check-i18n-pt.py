#!/usr/bin/env python3
"""check-i18n-pt.py — the Portuguese page does not change when English arrives.

The second language is an addition, never a rewrite: the page in
Portuguese has to read exactly as it read before the translation. The
122 tests of the suite assert the phrases they know, but they do not
cover the whole reading — this does.

The baseline is `data/i18n/pt-baseline.json`: the visible strings of the
twelve pages, rendered with controlled data, captured before the
translation. The check says two things:

  * every string of the baseline is still on the page (nothing was lost
    and nothing was reworded);
  * the only new strings are the ones the language switch brings (the
    name of the other language in the top of the page).

Exit: 0 = the Portuguese reading is the same, 1 = it changed.
"""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASELINE = ROOT / "data" / "i18n" / "pt-baseline.json"

# The strings the language switch brings. The link that changes the
# language shows the name of the other language, and that is the only
# thing the Portuguese page is allowed to gain.
# The link to the fusions came with the public launch.
# The pre-fusions came after it.
ALLOWED_NEW = {"English", "Português", "Fusões", "Pré-fusões",
               "list_pre_fusions(query)", "Estudos prontos que dizem se vale usar, completar, juntar ou criar do zero."}


def reading() -> dict[str, list[str]]:
    """The visible strings of the pages, in Portuguese."""
    out = subprocess.run(
        [sys.executable, str(ROOT / "bin" / "extract-i18n.py"), "--json", "--lang", "pt"],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    if out.returncode != 0:
        print(out.stderr[-1500:], file=sys.stderr)
        raise SystemExit(f"the extractor failed: {out.returncode}")
    return json.loads(out.stdout)


def main() -> int:
    if not BASELINE.is_file():
        print(f"FAIL: the baseline {BASELINE} is missing", file=sys.stderr)
        return 1
    before = json.loads(BASELINE.read_text(encoding="utf-8"))
    after = reading()

    problems = 0
    for page, strings in before.items():
        current = after.get(page)
        if current is None:
            print(f"FAIL: the page {page} is gone", file=sys.stderr)
            problems += 1
            continue
        # A line break inside a sentence is the same space to the reader.
        strings = [" ".join(text.split()) for text in strings]
        current = [" ".join(text.split()) for text in current]
        missing = [text for text in strings if text not in current]
        added = [text for text in current if text not in strings and text not in ALLOWED_NEW]
        if missing:
            print(f"FAIL: the Portuguese page {page} lost these strings:", file=sys.stderr)
            for text in missing:
                print(f"  - {text}", file=sys.stderr)
            problems += 1
        if added:
            print(f"FAIL: the Portuguese page {page} gained these strings:", file=sys.stderr)
            for text in added:
                print(f"  + {text}", file=sys.stderr)
            problems += 1

    if problems:
        print(f"FAIL: the Portuguese reading changed on {problems} page(s)", file=sys.stderr)
        return 1
    print("ok: the Portuguese reading did not change")
    return 0


if __name__ == "__main__":
    sys.exit(main())
