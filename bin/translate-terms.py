#!/usr/bin/env python3
"""translate-terms.py — the words of "Takes" and "Gives" in Portuguese.

The catalog keeps them in English. This asks a model for the ones that
data/i18n/terms-pt.json does not have yet. A word without a translation shows in
English. Needs DEEPSEEK_API_KEY.

Usage: python bin/translate-terms.py [--usd 0.4]
"""
import argparse
import importlib.util
import json
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/i18n/terms-pt.json"
PACK = 120
SYSTEM = """You translate short technical terms from English to Brazilian Portuguese, for a page that says what a
software project takes and gives. Lowercase, except names and acronyms. Keep names, formats and words that Brazilian developers
use in English (api, webhook, embeddings, prompt, dashboard, token, commit). Do not explain. Natural word order: "edited video" is "vídeo editado",
"sql queries" is "consultas SQL". No long dashes. Answer with one JSON object: each number of the list as a key, its translation as a string."""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--usd", type=float, default=0.4)
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location("harvest", Path(__file__).with_name("harvest.py"))
    harvest = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(harvest)
    notes = json.loads((ROOT / "data/seed/notes.json").read_text(encoding="utf-8"))
    known = json.loads(OUT.read_text(encoding="utf-8")) if OUT.is_file() else {}
    words = sorted({str(word) for one in notes.values() for key in ("takes", "gives") for word in one.get(key) or ()} - known.keys())
    print(f"{len(words)} words to translate", flush=True)
    with tempfile.TemporaryDirectory() as state:
        model = harvest.Model(Path(state), os.environ["DEEPSEEK_API_KEY"], args.usd)

        def one(pack: list[str]) -> dict[str, str]:
            try:
                said = model.ask(SYSTEM, "\n".join(f"{at}. {word}" for at, word in enumerate(pack, 1)), 6000)
            except Exception as error:  # noqa: BLE001 - what one pack loses, the next run asks again
                print(f"a pack was lost: {error}", flush=True)
                return {}
            pairs = ((word, said.get(str(at))) for at, word in enumerate(pack, 1)) if isinstance(said, dict) else ()
            return {word: text.strip() for word, text in pairs
                    if isinstance(text, str) and 0 < len(text.strip()) <= 90 and "—" not in text and "<" not in text}

        with ThreadPoolExecutor(12) as pool:
            for found in pool.map(one, [words[at:at + PACK] for at in range(0, len(words), PACK)]):
                known |= found
        OUT.write_text(json.dumps(dict(sorted(known.items())), ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
        print(f"{len(known)} words, ${model.spend['usd']:.3f}")


if __name__ == "__main__":
    main()
