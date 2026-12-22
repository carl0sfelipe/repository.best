"""One question to a language model, with a reserve behind the first choice.

Two providers, in this order:
  1. GLM through the Z.AI coding plan, inside OpenCode, with every tool denied.
     It has a limit of tokens for the day;
  2. DeepSeek, paid by use, with a limit of dollars for the day.

The second one answers when the first has no key, is out of tokens, or fails.
After a failure a provider rests for some minutes, so that each question does
not wait for the same error; a new key on the admin page ends the rest.

The worker and the site share the limits, which live in the database of the
suggestions. A call is paid for before it is made, with the most it can cost.
"""

import contextlib
import hashlib
import json
import logging
import os
import re
import sqlite3
import subprocess
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import httpx

from . import vault

log = logging.getLogger("uvicorn.error")

DAILY_TOKENS = int(os.environ.get("RB_TRIAGE_DAILY_TOKENS", "1000000"))
MODEL = "zai-coding/glm-5.3-flash"
MODEL_URL = "https://api.z.ai/api/coding/paas/v4"
HOME = Path(os.environ.get("RB_OPENCODE_HOME", "~/.cache/repository-best/opencode")).expanduser()

DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"
DEEPSEEK_MODEL = "deepseek-flash"
DEEPSEEK_DAILY_USD = float(os.environ.get("RB_DEEPSEEK_DAILY_USD", "1.0"))
# Dollars per million tokens, outside peak hours; at peak hours it doubles.
# https://api-docs.deepseek.com/quick_start/pricing
PRICE_HIT, PRICE_MISS, PRICE_OUT = 0.003, 0.15, 0.60

# The most one call can cost: the instructions, the material and the answer.
CALL_TOKENS = 20_000
CALL_USD = 0.02
MAX_OUTPUT_TOKENS = 1500
# Each OpenCode is a process of its own, and the server is small.
MAX_OPENCODE = 2
REST_SECONDS = 600

PROVIDERS = ("zai", "deepseek")


class Unavailable(Exception):
    """No model answers now. The message is the reason, for the log."""


class Slow(Unavailable):
    """One answer took too long. The next one can be fast: no rest for it."""


@dataclass(frozen=True)
class Answer:
    text: str
    provider: str
    tokens: int = 0
    usd: float = 0.0


_resting: dict[str, tuple[str, float]] = {}
_opencode = threading.BoundedSemaphore(MAX_OPENCODE)


def _awake(name: str) -> bool:
    """True when the provider has a key and is not resting from a failure."""
    key = vault.read(name)
    tired = _resting.get(name)
    return bool(key) and not (tired and tired[0] == key and tired[1] > time.monotonic())


def _rest(name: str, reason: str) -> None:
    _resting[name] = (vault.read(name), time.monotonic() + REST_SECONDS)
    log.warning("model %s rests for %d minutes: %s", name, REST_SECONDS // 60, reason)


def ready() -> bool:
    """True when some provider can be asked now."""
    return any(_awake(name) for name in PROVIDERS)


def _line(value: str, limit: int = 160) -> str:
    return "".join(char for char in " ".join(value.split()) if char.isprintable())[:limit]


# Z.AI, inside OpenCode.


def _config(system: str) -> dict[str, Any]:
    return {
        "$schema": "https://opencode.ai/config.json", "share": "disabled", "autoupdate": False,
        "permission": {"*": "deny"},
        "provider": {"zai-coding": {
            "npm": "@ai-sdk/openai-compatible", "name": "Z.AI coding plan",
            "options": {"baseURL": MODEL_URL, "apiKey": f"{{file:{vault.path_of('zai')}}}"},
            "models": {"glm-5.3-flash": {"name": "GLM 5.3 Flash", "options": {"thinking": {"type": "disabled"}}}}}},
        "agent": {"reader": {
            "mode": "primary", "description": "Answers with one JSON object", "prompt": system,
            "tools": {"*": False, "skill": False}, "permission": {"*": "deny", "skill": "deny"}}},
    }


def read_events(output: str) -> tuple[str, int | None]:
    """The text and the tokens in the JSON lines OpenCode prints."""
    parts: list[str] = []
    used: int | None = None
    for line in output.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        part = event.get("part") or {}
        if event.get("type") == "text":
            parts.append(str(part.get("text") or ""))
        elif event.get("type") == "tool_use":
            raise Unavailable("the model tried to use a tool")
        elif event.get("type") == "step_finish":
            used = (used or 0) + _bill(part.get("tokens") or {})
    return "".join(parts), used


def _bill(tokens: Mapping[str, Any]) -> int:
    cache = tokens.get("cache") or {}
    return sum(int(tokens.get(key) or 0) for key in ("input", "output", "reasoning")) + sum(
        int(cache.get(key) or 0) for key in ("read", "write"))


def recorded_tokens(output: str, database: Path) -> int | None:
    """The tokens OpenCode wrote down for the session of this output. It can
    exit before it prints the last event, which is the one with the bill."""
    found = re.search(r'"sessionID":\s*"([^"]+)"', output)
    if not found or not database.is_file():
        return None
    try:
        with contextlib.closing(sqlite3.connect(f"file:{database}?mode=ro", uri=True, timeout=5)) as db:
            rows = db.execute("SELECT json_extract(data, '$.tokens') FROM session_message "
                              "WHERE session_id = ? AND type = 'assistant'", (found[1],)).fetchall()
        bills = [_bill(json.loads(row[0])) for row in rows if row[0]]
    except (sqlite3.Error, ValueError):
        return None
    return sum(bills) if bills and len(bills) == len(rows) and all(bills) else None


def ask_opencode(system: str, prompt: str, seconds: float) -> tuple[str, int | None]:
    """One question to GLM. Returns the text and the tokens it took."""
    # The instructions of the search and of the triage are different, and the
    # two can run at the same time: each has a folder of its own.
    work = HOME / f"work-{hashlib.sha256(system.encode()).hexdigest()[:12]}"
    work.mkdir(parents=True, exist_ok=True)
    (work / "opencode.json").write_text(json.dumps(_config(system)), encoding="utf-8")
    # Nothing of this process reaches the tool: no GitHub token, no other key.
    environment = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(HOME), "LANG": "C.UTF-8"}
    for name in ("DATA", "STATE", "CACHE", "CONFIG"):
        environment[f"XDG_{name}_HOME"] = str(HOME / name.lower())
    try:
        done = subprocess.run(
            [os.environ.get("RB_OPENCODE_BIN", "opencode"), "run", "--standalone", "--agent", "reader", "--model", MODEL,
             "--format", "json", "--title", "reader", prompt],
            cwd=work, env=environment, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=seconds)
    except subprocess.TimeoutExpired as error:
        raise Slow(f"OpenCode took more than {seconds:.0f} seconds") from error
    except (OSError, subprocess.SubprocessError) as error:
        raise Unavailable(f"OpenCode did not run: {type(error).__name__}") from error
    text, used = read_events(done.stdout)
    if done.returncode != 0 or not text:
        said = (done.stderr.strip().splitlines() or [""])[-1]
        raise Unavailable(f"OpenCode gave no answer (exit {done.returncode}): {_line(said)}")
    recorded = recorded_tokens(done.stdout, HOME / "data" / "opencode" / "opencode.db")
    return text, recorded if recorded is not None else used


# DeepSeek, by HTTP.


def price(usage: Mapping[str, Any], now: datetime) -> tuple[int, int, int, float]:
    """The tokens of one call (cached, not cached, written) and its dollars."""
    hit = int(usage.get("prompt_cache_hit_tokens") or 0)
    miss = int(usage.get("prompt_cache_miss_tokens") or max(0, int(usage.get("prompt_tokens") or 0) - hit))
    out = int(usage.get("completion_tokens") or 0)
    peak = now.weekday() < 5 and (1 <= now.hour < 4 or 6 <= now.hour < 10)
    usd = (hit * PRICE_HIT + miss * PRICE_MISS + out * PRICE_OUT) / 1_000_000
    return hit, miss, out, usd * (2 if peak else 1)


def ask_deepseek(system: str, prompt: str, seconds: float) -> tuple[str, dict[str, Any]]:
    """One question to DeepSeek. Returns the text and the usage it reports."""
    try:
        reply = httpx.post(DEEPSEEK_URL, timeout=seconds, headers={"Authorization": f"Bearer {vault.read('deepseek')}"}, json={
            "model": DEEPSEEK_MODEL, "thinking": {"type": "disabled"}, "response_format": {"type": "json_object"},
            "max_tokens": MAX_OUTPUT_TOKENS,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]})
        reply.raise_for_status()
        body = reply.json()
        return str(body["choices"][0]["message"]["content"]), dict(body.get("usage") or {})
    except httpx.TimeoutException as error:
        raise Slow("DeepSeek took too long") from error
    except httpx.HTTPStatusError as error:
        raise Unavailable(f"DeepSeek answered {error.response.status_code}") from error
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as error:
        raise Unavailable(f"DeepSeek gave no answer: {type(error).__name__}") from error


# The two together.


def _zai(store: Any, system: str, prompt: str, seconds: float, limit: int) -> Answer:
    if not _opencode.acquire(blocking=False):
        raise Unavailable("busy")
    try:
        day = store.reserve(CALL_TOKENS, limit)
        if day is None:
            raise Unavailable("the tokens of the day are over")
        # A call that fails, or does not say what it took, keeps the whole
        # reservation: the limit of the day errs on the safe side.
        try:
            text, used = ask_opencode(system, prompt, seconds)
        except Slow:
            raise
        except Unavailable as error:
            _rest("zai", str(error))
            raise
    finally:
        _opencode.release()
    if used is not None:
        store.settle(day, CALL_TOKENS, used)
    return Answer(text, "zai", CALL_TOKENS if used is None else used)


def _deepseek(store: Any, system: str, prompt: str, seconds: float, limit: float) -> Answer:
    day = store.reserve_usd(CALL_USD, limit)
    if day is None:
        raise Unavailable("the dollars of the day are over")
    try:
        text, usage = ask_deepseek(system, prompt, seconds)
    except Slow:
        raise
    except Unavailable as error:
        _rest("deepseek", str(error))
        raise
    hit, miss, out, usd = price(usage, datetime.now(timezone.utc))
    if usage:
        store.settle_usd(day, CALL_USD, usd)
    return Answer(text, "deepseek", hit + miss + out, usd if usage else CALL_USD)


def ask(store: Any, system: str, prompt: str, seconds: float = 150,
        tokens: int | None = None, usd: float | None = None) -> Answer:
    """The answer of the first provider that gives one, or `Unavailable`."""
    reasons = []
    for name in PROVIDERS:
        if not _awake(name):
            reasons.append(f"{name}: no key" if not vault.read(name) else f"{name}: resting")
            continue
        try:
            if name == "zai":
                return _zai(store, system, prompt, seconds, DAILY_TOKENS if tokens is None else tokens)
            return _deepseek(store, system, prompt, seconds, DEEPSEEK_DAILY_USD if usd is None else usd)
        except Unavailable as error:
            reasons.append(f"{name}: {error}")
    raise Unavailable("; ".join(reasons))


def probe(name: str) -> str:
    """Ask one tiny question with the key that was just saved. Returns what is
    wrong, or nothing. The key stays: the owner can add credit later."""
    _resting.pop(name, None)
    system, prompt = "Answer with one JSON object and nothing else.", 'Answer {"ok": true}'
    try:
        if name == "zai":
            ask_opencode(system, prompt, 40)
        else:
            ask_deepseek(system, prompt, 20)
    except Unavailable as error:
        _rest(name, str(error))
        return str(error)
    return ""


def json_of(text: str) -> Any:
    """The JSON object inside an answer, which can have words around it."""
    try:
        return json.loads(text[text.find("{") : text.rfind("}") + 1])
    except ValueError as error:
        raise ValueError("the answer is not JSON") from error
