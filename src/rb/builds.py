"""Who is building what the catalog does not have.

One build is one small file in `data/contrib/builds`, proposed and reviewed
like every other contribution.
"""

import json
from functools import lru_cache
from pathlib import Path

from .wall import same_demand

BUILDS_PATH = Path(__file__).resolve().parents[2] / "data" / "contrib" / "builds"


@lru_cache(maxsize=1)
def load_builds() -> tuple[dict[str, str], ...]:
    """Every announced build. The files only change with a new deploy."""
    return tuple(json.loads(path.read_text(encoding="utf-8")) for path in sorted(BUILDS_PATH.glob("*.json")))


def builds_for(query: str) -> list[dict[str, str]]:
    """The builds that answer this request."""
    return [build for build in load_builds() if same_demand(build["intent"], query)]
