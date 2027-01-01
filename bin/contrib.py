#!/usr/bin/env python3
"""contrib.py — propose repositories and fusions, and check the proposals.

One proposal is one small JSON file, so two contributors never edit the same
line. Only the standard library is used: no install, no account, no token.

Usage:
    python3 bin/contrib.py add-repo OWNER/NAME --category docs --replaces Notion
    python3 bin/contrib.py add-fusion --intent "..." --repos A/B C/D --how "..."
    python3 bin/contrib.py add-build OWNER/NAME --intent "..."
    python3 bin/contrib.py brief-pre-fusion --question "..." --repos A/B C/D
    python3 bin/contrib.py validate [--online]
    python3 bin/contrib.py from-issue        (CI only: reads ISSUE_BODY)

Exit: 0 = every proposal is valid, 1 = at least one problem, 2 = bad usage.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(os.environ.get("RB_CONTRIB_ROOT") or Path(__file__).resolve().parent.parent)
SEED = ROOT / "data" / "seed" / "repos.tsv"
REPOS = ROOT / "data" / "contrib" / "repos"
FUSIONS = ROOT / "data" / "contrib" / "fusions"
BUILDS = ROOT / "data" / "contrib" / "builds"
PREFUSIONS = ROOT / "data" / "contrib" / "prefusions"

REPO_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9._-]{1,100}")
CATEGORY_RE = re.compile(r"[a-z][a-z0-9-]{1,23}")
SLUG_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
REPO_KEYS = {"repo", "category"}
FUSION_KEYS = {"intent", "repos", "how", "status"}
BUILD_KEYS = {"intent", "repo"}
STATUSES = ("idea", "working", "starter-kit")
PREFUSION_KEYS = {"question", "repos", "checked", "verdict", "why", "projects", "licences", "test"}
PREFUSION_TEXTS = (("question", 10, 160), ("why", 40, 900), ("licences", 20, 500), ("test", 20, 500))
# use one as it is, use one and add what is missing, join them, start from zero
VERDICTS = ("adopt", "extend", "fuse", "build")


class Problem(ValueError):
    """A proposal that cannot be accepted, with a message for its author."""


def seed_rows() -> list[tuple[str, str, str]]:
    """The (category, repo, replaces) rows the directory started with."""
    rows = []
    for line in SEED.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            category, repo, replaces = line.strip().split("\t")
            rows.append((category, repo, replaces))
    return rows


def text(data: dict, key: str, low: int, high: int) -> str:
    """One plain-text field: a single line, inside its length limits."""
    value = data.get(key)
    if not isinstance(value, str) or not low <= len(value.strip()) <= high:
        raise Problem(f'"{key}" must be text with {low} to {high} characters')
    if value != value.strip() or not value.isprintable():
        raise Problem(f'"{key}" must be one line, without spaces around it')
    return value


def keys(data: object, required: set[str], optional: set[str] = frozenset()) -> dict:
    """The object itself, after checking that it has the expected keys."""
    if not isinstance(data, dict):
        raise Problem("the file must hold one JSON object")
    missing, extra = required - data.keys(), data.keys() - required - optional
    if missing or extra:
        raise Problem(f"missing keys: {sorted(missing)}; unknown keys: {sorted(extra)}")
    return data


def repo_name(value: object) -> str:
    """A GitHub repository as owner/name."""
    if not isinstance(value, str) or not REPO_RE.fullmatch(value):
        raise Problem(f"not an owner/name GitHub repository: {value!r}")
    return value


def check_repo(data: object) -> dict:
    """Check one repository proposal."""
    data = keys(data, REPO_KEYS, {"replaces", "kind"})
    repo_name(data["repo"])
    if not CATEGORY_RE.fullmatch(str(data["category"])):
        raise Problem('"category" must be a short lowercase word, such as "docs"')
    # A piece is what products are made of: it replaces nothing by itself.
    if "kind" in data:
        if data["kind"] != "piece" or "replaces" in data:
            raise Problem('"kind" is "piece", and a piece has no "replaces"')
    else:
        text(data, "replaces", 2, 60)
    return data


def check_fusion(data: object) -> dict:
    """Check one fusion proposal."""
    data = keys(data, FUSION_KEYS, {"proof", "kit", "intent_pt", "how_pt", "makes", "makes_pt"})
    for key, low, high in (("intent_pt", 10, 140), ("how_pt", 40, 600), ("makes", 10, 200), ("makes_pt", 10, 200)):
        if key in data:
            text(data, key, low, high)
    text(data, "intent", 10, 140)
    text(data, "how", 40, 600)
    pair = data["repos"]
    if not isinstance(pair, list) or len(pair) != 2:
        raise Problem('"repos" must list exactly two repositories')
    if repo_name(pair[0]).lower() == repo_name(pair[1]).lower():
        raise Problem("a fusion needs two different repositories")
    if data["status"] not in STATUSES:
        raise Problem(f'"status" must be one of {STATUSES}')
    if "proof" in data and not text(data, "proof", 12, 300).startswith("https://"):
        raise Problem('"proof" must be an https:// link')
    if "kit" in data and not text(data, "kit", 12, 300).startswith("https://"):
        raise Problem('"kit" must be an https:// link')
    if data["status"] != "idea" and "proof" not in data:
        raise Problem(f'a "{data["status"]}" fusion needs a "proof" link (demo, repository or write-up)')
    if (data["status"] == "starter-kit") != ("kit" in data):
        raise Problem('a "starter-kit" fusion, and only it, has a "kit" link to the template')
    return data


def check_points(repo: str, side: str, points: object) -> None:
    """The pros or the cons of one project: each says one thing and links to where it was read."""
    if not isinstance(points, list) or not 2 <= len(points) <= 10:
        raise Problem(f'"{side}" of {repo} must list 2 to 10 points')
    for point in points:
        keys(point, {"text", "source"}, {"text_pt"})
        for key in ("text", "text_pt"):
            if key in point:
                text(point, key, 10, 300)
        if not text(point, "source", 12, 300).startswith("https://"):
            raise Problem(f'every point of {repo} needs a "source" that is an https:// link')


def check_prefusion(data: object) -> dict:
    """Check one pre-fusion: the study made before anybody writes code."""
    data = keys(data, PREFUSION_KEYS, {"choice", *(f"{key}_pt" for key, _, _ in PREFUSION_TEXTS)})
    for key, low, high in PREFUSION_TEXTS:
        text(data, key, low, high)
        if f"{key}_pt" in data:
            text(data, f"{key}_pt", low, high)
    repos = data["repos"]
    if not isinstance(repos, list) or not 2 <= len(repos) <= 4:
        raise Problem('"repos" must list two to four repositories')
    if len({repo_name(repo).lower() for repo in repos}) != len(repos):
        raise Problem("a pre-fusion needs different repositories")
    try:
        if date.fromisoformat(data["checked"]) > date.today() + timedelta(days=1):
            raise Problem('"checked" is in the future')
    except (TypeError, ValueError) as exc:
        if isinstance(exc, Problem):
            raise
        raise Problem('"checked" must be the day of the study, as 2026-12-31') from exc
    if data["verdict"] not in VERDICTS:
        raise Problem(f'"verdict" must be one of {VERDICTS}')
    if (data["verdict"] in ("adopt", "extend")) != ("choice" in data):
        raise Problem('"adopt" and "extend", and only they, say the "choice"')
    if "choice" in data and data["choice"] not in repos:
        raise Problem('"choice" must be one of "repos"')
    if not isinstance(data["projects"], dict) or set(data["projects"]) != set(repos):
        raise Problem('"projects" must have the pros and cons of each one of "repos"')
    for repo, sides in data["projects"].items():
        keys(sides, {"pros", "cons"})
        for side in ("pros", "cons"):
            check_points(repo, side, sides[side])
    return data


def check_build(data: object) -> dict:
    """Check the announcement of somebody who is building what is missing."""
    data = keys(data, BUILD_KEYS)
    text(data, "intent", 10, 140)
    repo_name(data["repo"])
    return data


def repo_file(repo: str) -> str:
    """The file name of a repository proposal."""
    return repo.lower().replace("/", "__") + ".json"


def slug(intent: str) -> str:
    """The file name of a fusion, taken from its intent."""
    words = re.sub(r"[^a-z0-9]+", "-", intent.lower()).strip("-")
    return words if len(words) <= 60 else (words[:61].rsplit("-", 1)[0] or words[:60]).strip("-")


def load(path: Path) -> object:
    """Read one proposal; broken JSON is a problem of the author, not a crash."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise Problem(f"invalid JSON: {exc}") from exc


def proposals(folder: Path) -> list[Path]:
    """The files of a folder; .gitkeep only keeps an empty folder in git."""
    return sorted(path for path in folder.glob("*") if path.name != ".gitkeep")


def validate_prefusions(known: set[str]) -> tuple[list[str], list[dict]]:
    """Check every pre-fusion. Returns (problems, pre-fusions)."""
    problems: list[str] = []
    found: list[dict] = []
    groups: set[frozenset[str]] = set()
    for path in proposals(PREFUSIONS):
        try:
            data = check_prefusion(load(path))
            if path.suffix != ".json" or not SLUG_RE.fullmatch(path.stem):
                raise Problem("the file name must look like my-question.json")
            for repo in data["repos"]:
                if repo.lower() not in known:
                    raise Problem(f"{repo} is not in the catalog: propose it in the same pull request")
            group = frozenset(repo.lower() for repo in data["repos"])
            if group in groups:
                raise Problem("these projects already have a pre-fusion: improve that file instead")
            groups.add(group)
            found.append(data)
        except Problem as exc:
            problems.append(f"{path.relative_to(ROOT)}: {exc}")
    return problems, found


def validate() -> tuple[list[str], list[dict], list[dict], list[dict]]:
    """Check every proposal. Returns (problems, repositories, fusions, builds)."""
    problems: list[str] = []
    repos: list[dict] = []
    fusions: list[dict] = []
    known = {repo.lower() for _, repo, _ in seed_rows()}
    for path in proposals(REPOS):
        try:
            data = check_repo(load(path))
            if path.name != repo_file(data["repo"]):
                raise Problem(f"the file must be named {repo_file(data['repo'])}")
            if data["repo"].lower() in known:
                raise Problem(f"{data['repo']} is already in the catalog")
            known.add(data["repo"].lower())
            repos.append(data)
        except Problem as exc:
            problems.append(f"{path.relative_to(ROOT)}: {exc}")
    pairs: set[frozenset[str]] = set()
    for path in proposals(FUSIONS):
        try:
            data = check_fusion(load(path))
            if path.suffix != ".json" or not SLUG_RE.fullmatch(path.stem):
                raise Problem("the file name must look like my-fusion.json")
            for repo in data["repos"]:
                if repo.lower() not in known:
                    raise Problem(f"{repo} is not in the catalog: propose it in the same pull request")
            pair = frozenset(repo.lower() for repo in data["repos"])
            if pair in pairs:
                raise Problem("this pair already has a fusion: improve that file instead")
            pairs.add(pair)
            fusions.append(data)
        except Problem as exc:
            problems.append(f"{path.relative_to(ROOT)}: {exc}")
    builds: list[dict] = []
    for path in proposals(BUILDS):
        try:
            data = check_build(load(path))
            if path.name != repo_file(data["repo"]):
                raise Problem(f"the file must be named {repo_file(data['repo'])}")
            builds.append(data)
        except Problem as exc:
            problems.append(f"{path.relative_to(ROOT)}: {exc}")
    problems += validate_prefusions(known)[0]
    return problems, repos, fusions, builds


def read_from_github() -> set[str]:
    """The projects of the catalog that GitHub already confirmed: public, alive and with a licence.

    bin/fetch-seed-metadata.py reads all of them, 100 per request. Asking again one
    by one takes more than the time and the quota of a CI run."""
    path = SEED.with_name("repos.json")
    if not path.exists():
        return set()
    rows = json.loads(path.read_text(encoding="utf-8"))["repos"]
    return {row["full_name"].lower() for row in rows if not row["archived"] and row["license_spdx"]}


def check_online(repo: str) -> str | None:
    """Ask GitHub about one repository. Returns the problem, or None."""
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "repository-best-contrib"}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    request = urllib.request.Request(f"https://api.github.com/repos/{repo}", headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = json.load(response)
    except urllib.error.HTTPError as exc:
        return "does not exist or is private" if exc.code == 404 else f"GitHub answered HTTP {exc.code}"
    except (urllib.error.URLError, TimeoutError) as exc:
        return f"could not reach GitHub: {exc}"
    if payload["full_name"].lower() != repo.lower():
        return f"was renamed: use {payload['full_name']}"
    if payload.get("archived"):
        return "is archived, nobody maintains it"
    if not payload.get("license"):
        return "has no licence, so it is not open source"
    return None


def write(path: Path, data: dict) -> Path:
    """Write a new proposal; an existing file is never overwritten."""
    if path.exists():
        raise Problem(f"{path.relative_to(ROOT)} already exists")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {path.relative_to(ROOT)}")
    return path


def add_repo(repo: str, category: str, replaces: str) -> Path:
    """Create the file of a repository proposal. One that replaces nothing is
    a piece."""
    data = check_repo({"repo": repo, "category": category, **({"replaces": replaces} if replaces else {"kind": "piece"})})
    if repo.lower() in {row[1].lower() for row in seed_rows()}:
        raise Problem(f"{repo} is already in the catalog")
    return write(REPOS / repo_file(repo), data)


def add_fusion(intent: str, repos: list[str], how: str, status: str, proof: str, kit: str = "") -> Path:
    """Create the file of a fusion proposal."""
    data = {"intent": intent, "repos": repos, "how": how, "status": status}
    if proof:
        data["proof"] = proof
    if kit:
        data["kit"] = kit
    check_fusion(data)
    if not slug(intent):
        raise Problem('"intent" needs at least one plain letter or number')
    return write(FUSIONS / f"{slug(intent)}.json", data)


def add_build(intent: str, repo: str) -> Path:
    """Create the file of an announced build."""
    return write(BUILDS / repo_file(repo_name(repo)), check_build({"intent": intent, "repo": repo}))


def from_issue(body: str) -> Path:
    """Turn the body of a GitHub issue form into a proposal file.

    The body is untrusted text: it is only ever parsed and validated here.
    """
    fields: dict[str, str] = {}
    for block in re.split(r"^### ", body.replace("\r\n", "\n"), flags=re.M)[1:]:
        label, _, value = block.partition("\n")
        value = " ".join(value.split())
        fields[label.strip().lower()] = "" if value == "_No response_" else value

    def repository(label: str) -> str:
        value = re.sub(r"^(https?://)?(www\.)?github\.com/", "", fields.get(label, ""))
        return value.strip("/").removesuffix(".git")

    if "your repository" in fields:
        return add_build(fields.get("what it does", ""), repository("your repository"))
    if "intent" in fields:
        pair = [repository("first repository"), repository("second repository")]
        proof = fields.get("proof", "")
        return add_fusion(fields["intent"], pair, fields.get("how they connect", ""),
                          "working" if proof else "idea", proof)
    if "repository" in fields:
        return add_repo(repository("repository"), fields.get("category", "").lower(), fields.get("replaces", ""))
    raise Problem("this issue does not come from one of the forms")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("add-repo", help="propose a repository")
    one.add_argument("repo", help="owner/name on GitHub")
    one.add_argument("--category", required=True, help=", ".join(sorted({row[0] for row in seed_rows()})))
    what = one.add_mutually_exclusive_group(required=True)
    what.add_argument("--replaces", default="", help="the commercial product it replaces")
    what.add_argument("--piece", action="store_true", help="a library, model, engine or SDK to build with")
    two = commands.add_parser("add-fusion", help="propose a fusion of two repositories")
    two.add_argument("--intent", required=True, help="what somebody would search for")
    two.add_argument("--repos", required=True, nargs=2, metavar="OWNER/NAME")
    two.add_argument("--how", required=True, help="how the two connect")
    two.add_argument("--status", choices=STATUSES, default="idea")
    two.add_argument("--proof", default="", help="https link, required when the status is not idea")
    two.add_argument("--kit", default="", help="https link of the template, for a starter-kit")
    four = commands.add_parser("add-build", help="announce that you are building something that is missing")
    four.add_argument("repo", help="owner/name on GitHub")
    four.add_argument("--intent", required=True, help="the request it answers")
    five = commands.add_parser("brief-pre-fusion", help="print the request for an agent that studies projects before anybody writes code")
    five.add_argument("--question", required=True, help="what you want to have")
    five.add_argument("--repos", required=True, nargs="+", metavar="OWNER/NAME")
    three = commands.add_parser("validate", help="check every proposal")
    three.add_argument("--online", action="store_true", help="also ask GitHub about each proposed repository")
    commands.add_parser("from-issue", help="CI: read the ISSUE_BODY variable")
    args = parser.parse_args(argv)
    try:
        if args.command == "add-repo":
            add_repo(args.repo, args.category, args.replaces)
        elif args.command == "add-fusion":
            add_fusion(args.intent, args.repos, args.how, args.status, args.proof, args.kit)
        elif args.command == "add-build":
            add_build(args.intent, args.repo)
        elif args.command == "brief-pre-fusion":
            sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
            from rb.i18n import set_language
            from rb.kit import prefusion_brief

            set_language("en")
            print(prefusion_brief(args.question, [repo_name(repo) for repo in args.repos]))
            return 0
        elif args.command == "from-issue":
            from_issue(os.environ.get("ISSUE_BODY", ""))
    except Problem as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    problems, repos, fusions, builds = validate()
    if getattr(args, "online", False):
        known = read_from_github()
        for data in repos + builds:
            if data["repo"].lower() in known:
                continue
            problem = check_online(data["repo"])
            if problem:
                problems.append(f"{data['repo']} {problem}")
    for problem in problems:
        print(f"FAIL: {problem}", file=sys.stderr)
    if not problems:
        print(f"ok: {len(repos)} proposed repositories, {len(fusions)} fusions, {len(builds)} builds, {len(proposals(PREFUSIONS))} pre-fusions")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
