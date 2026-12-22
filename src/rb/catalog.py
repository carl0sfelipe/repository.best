"""The repository catalog, loaded from the seeded GitHub metadata."""

import json
from dataclasses import dataclass
from pathlib import Path

# Default location of the catalog written by bin/fetch-seed-metadata.py.
DEFAULT_CATALOG_PATH = Path("data/seed/repos.json")


@dataclass(frozen=True)
class Catalog:
    """The repository catalog, loaded from data/seed/repos.json."""

    repos: tuple[dict, ...]
    fetched_at: str

    @classmethod
    def load(cls, path: Path) -> "Catalog":
        """Load the catalog JSON written by bin/fetch-seed-metadata.py.

        The file is an object with a top level "fetched_at" timestamp and a
        "repos" list. Each repo is kept as the raw dict so that no field of
        the real GitHub payload is lost.
        """
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        repos = tuple(raw.get("repos") or ())
        # What a person or a model wrote about a project, or read in its files,
        # stays apart from what the GitHub API answered. The summaries are for
        # the page only: the limits of the search were measured without them.
        notes_path = Path(path).with_name("notes.json")
        if notes_path.is_file():
            notes = json.loads(notes_path.read_text(encoding="utf-8"))
            repos = tuple(repo | notes.get(str(repo.get("full_name")), {}) for repo in repos)
        fetched_at = str(raw.get("fetched_at") or "")
        return cls(repos=repos, fetched_at=fetched_at)
