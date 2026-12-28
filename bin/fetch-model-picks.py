#!/usr/bin/env python3
"""The first model bestmodel.run lists for common machines, for the pages.

    PYTHONPATH=src python bin/fetch-model-picks.py

Writes data/model-picks.json, so that a visit does not ask the API. Nothing is
typed by hand: a machine with no answer stays out of the file.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import httpx  # noqa: E402

from rb.model_widget import RIGS  # noqa: E402

MACHINES = ("rtx-3060-12gb", "m4-16gb", "rtx-3090-24gb", "rtx-5090-32gb")


def main() -> int:
    memory = {key: vram for key, _label, vram in RIGS}
    memory.setdefault("rtx-5090-32gb", 32.0)
    rows, seen_at = [], ""
    for rig in MACHINES:
        body = httpx.get("https://api.bestmodel.run/v1/pick", params={"intent": "chat", "gpu": rig, "vram_gib": memory[rig], "limit": 1}, timeout=20).raise_for_status().json()
        for pick in body.get("picks", [])[:1]:
            seen_at = body["snapshot_at"]
            rows.append({
                "gpu": rig, "vram_gib": memory[rig], "model": pick["hf_repo"], "bits": pick["bits"], "runtime": pick["runtime"],
                "vram_peak_gib": pick["vram_peak_gib"], "tok_s": pick["perf"]["value"], "runs": pick["evidence"]["n_runs"],
                "confidence": pick["confidence"], "path": pick["evidence"]["source"].split("?")[0]})
    if not rows:
        print("bestmodel has no answer; the file stays as it is")
        return 1
    (ROOT / "data" / "model-picks.json").write_text(json.dumps({"intent": "chat", "snapshot_at": seen_at, "machines": rows}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(rows)} machines, measured until {seen_at}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
