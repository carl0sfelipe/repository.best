"""The keys the owner sets on the admin page.

A key goes in and never comes out: the page only says if there is one, and
since when. Each key is one file that only the user of the service can read,
so another project of the same server can be pointed at the same file.
"""

import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import httpx

NAMES = ("github", "zai", "deepseek")
FOLDER = "~/.config/repository-best"


class BadKey(ValueError):
    """The key cannot be used. The message is a code the page explains."""


def path_of(name: str) -> Path:
    variable, file = {"github": ("RB_GITHUB_TOKEN_FILE", "github-token"), "zai": ("RB_ZAI_KEY_FILE", "zai-key"),
                      "deepseek": ("RB_DEEPSEEK_KEY_FILE", "deepseek-key")}[name]
    return Path(os.environ.get(variable) or f"{FOLDER}/{file}").expanduser()


def read(name: str) -> str:
    path = path_of(name)
    return path.read_text(encoding="utf-8").strip() if path.is_file() else ""


def since(name: str) -> str:
    """When the key was saved, or nothing when there is none."""
    path = path_of(name)
    if not path.is_file() or not path.stat().st_size:
        return ""
    return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")


def github_answers(key: str) -> bool:
    """True when GitHub accepts the token."""
    try:
        answer = httpx.get("https://api.github.com/rate_limit", timeout=15, headers={
            "Authorization": f"Bearer {key}", "User-Agent": "repository-best"})
        return answer.status_code == 200 and int(answer.json()["resources"]["core"]["limit"]) >= 5000
    except (httpx.HTTPError, ValueError, KeyError):
        return False


def save(name: str, key: str, works: Callable[[str], bool] | None = None) -> None:
    """Check a key and replace the old one in a single step."""
    key = key.strip()
    if name == "github":
        # A classic token can change repositories: only the fine-grained kind.
        if not re.fullmatch(r"github_pat_[A-Za-z0-9_]{40,200}", key):
            raise BadKey("format")
        if not (works or github_answers)(key):
            raise BadKey("refused")
    elif not re.fullmatch(r"[A-Za-z0-9._-]{20,200}", key):
        raise BadKey("format")
    path = path_of(name)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    handle, temporary = tempfile.mkstemp(dir=path.parent)  # readable by this user only
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(key)
        os.replace(temporary, path)
    except OSError:
        Path(temporary).unlink(missing_ok=True)
        raise
