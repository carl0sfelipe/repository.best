"""Where the bestmodel widget makes sense.

The widget answers one question: *which model runs on my machine, for
what I am doing?* That question only makes sense for a repository that
runs a model. A deployment tool, a design tool or a mail server does not
need a model to work, and showing the table there is noise.

So the widget appears only on the repositories listed in
`data/model-widget.json`, and each entry says why, in words, in the
language of the page. The list is curated by hand: it is a judgement
about what the repository does, not a computation.

The curated entry also says which intents make sense there, so the
reader can ask the question about images or about vision instead of
about chat, but only where that question has an answer.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import hardware
from .i18n import t

# The curated list.
CONFIG_PATH = Path(__file__).resolve().parents[2] / "data" / "model-widget.json"

# The intents the bestmodel API accepts. The curated list is checked
# against them: an entry with an unknown intent is ignored.
VALID_INTENTS = ("audio", "chat", "image.generate", "vision")

# The labels of the intents, in Portuguese.
INTENT_LABELS = {
    "audio": "áudio",
    "chat": "texto",
    "image.generate": "imagem",
    "vision": "visão",
}


def _load() -> dict[str, Any]:
    """The curated list, as a dict. Empty when the file is missing."""
    if not CONFIG_PATH.is_file():
        return {}
    try:
        payload = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except ValueError:
        return {}
    return payload if isinstance(payload, dict) else {}


def entry_for(full_name: str) -> dict[str, Any] | None:
    """The curated entry of one repository, or None.

    None means: the widget does not make sense here, and the page shows
    no widget at all.
    """
    repos = _load().get("repos")
    if not isinstance(repos, dict):
        return None
    raw = repos.get(full_name)
    if not isinstance(raw, dict):
        # Not curated by hand, but the author says that the person picks the
        # model: the question of which one fits makes sense there too.
        if not hardware.picks_model(hardware.needs_of(full_name)):
            return None
        raw = {
            "title": "Modelo local",
            "reason": "Este projeto aceita um modelo de IA rodando no seu computador. A memória da sua máquina decide qual.",
            "intents": ["chat"],
        }

    intents = [
        intent
        for intent in (raw.get("intents") or [])
        if str(intent) in VALID_INTENTS
    ]
    if not intents:
        return None

    default = str(raw.get("default_intent") or intents[0])
    if default not in intents:
        default = intents[0]

    return {
        "title": t(str(raw.get("title") or "Modelo local")),
        "reason": t(str(raw.get("reason") or "")),
        "intents": intents,
        "default_intent": default,
    }


def intent_label(intent: str) -> str:
    """The label of an intent, in the language of the reader."""
    return t(INTENT_LABELS.get(str(intent), str(intent)))


# The machines the form offers, with the memory each one carries.
#
# The key of a machine is the rig key the bestmodel API accepts: the
# source answers "unknown gpu" when it gets anything else, and it points
# to its own hardware page for the full list. This is a short list of the
# ones a person is most likely to have, and the field of memory is still
# free: the reader can type what their card really has.
#
# Every key here is one the pool has actually run on. The list came from
# the source's own hardware page (the agent view), not from memory: the
# pool runs on the 48 GB A6000 as a *pair*, so `rtx-a6000-48gb` is not a
# rig the source knows, and offering it would have sent a request the
# source answers with a 400 — a machine that looks listed and is not.
RIGS: tuple[tuple[str, str, float], ...] = (
    ("rtx-3090-24gb", "RTX 3090", 24.0),
    ("rtx-4090-24gb", "RTX 4090", 24.0),
    ("rtx-5090-32gb", "RTX 5090", 32.0),
    ("rtx-3080-12gb", "RTX 3080", 12.0),
    ("rtx-4070-12gb", "RTX 4070", 12.0),
    ("rtx-3060-12gb", "RTX 3060", 12.0),
    ("rtx-a6000-48gb-x2", "RTX A6000 (2×)", 96.0),
    ("m4-16gb", "Mac mini M4", 16.0),
    ("m4-pro-24gb", "MacBook Pro M4 Pro", 24.0),
    ("m5-pro-24gb", "MacBook Pro M5 Pro", 24.0),
    ("cmp-170hx-64gb", "CMP 170HX", 64.0),
)


def rig_vram(rig: str) -> float | None:
    """The memory of a known machine, or None when it is not on the list."""
    for key, _label, vram in RIGS:
        if key == str(rig):
            return vram
    return None


def rig_label(rig: str) -> str:
    """The name of a machine, for the reader."""
    for key, label, _vram in RIGS:
        if key == str(rig):
            return label
    return str(rig)
