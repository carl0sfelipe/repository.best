"""The seed fetch keeps curated fields when it rewrites the catalog."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _loader():
    path = ROOT / "bin" / "fetch-seed-metadata.py"
    spec = importlib.util.spec_from_file_location("fetch_seed_metadata", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_a_fetch_refreshes_github_numbers_and_keeps_curated_fields(tmp_path, monkeypatch):
    """GitHub replaces the counts. Extras, and any other stored key, stay."""
    module = _loader()
    seed = tmp_path / "repos.tsv"
    seed.write_text("agents\tacme/widget\tCursor\n", encoding="utf-8")
    extras = tmp_path / "repos-extras.json"
    extras.write_text(
        json.dumps(
            {
                "repos": {
                    "acme/widget": {
                        "origem": "bookmark-x",
                        "data_catalogacao": "2026-12-18",
                        "status_ativo": "ativo",
                        "descricao_curta": "Um agente.",
                        "post_url": "https://x.com/i/status/1",
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    out = tmp_path / "repos.json"
    out.write_text(
        json.dumps(
            {
                "fetched_at": "2026-11-18T04:57:10+00:00",
                "repos": [
                    {
                        "full_name": "acme/widget",
                        "stars": 1,
                        "origem": "bookmark-x",
                        "nota_interna": "manter",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    def fake_group(repos, token):
        assert repos == ["acme/widget"]
        assert token == "test-token"
        return {"acme/widget": ({
            "full_name": "acme/widget",
            "stargazers_count": 9,
            "forks_count": 2,
            "open_issues_count": 1,
            "license": {"spdx_id": "MIT"},
            "pushed_at": "2026-12-01T00:00:00Z",
            "created_at": "2024-01-01T00:00:00Z",
            "description": "A widget.",
            "html_url": "https://github.com/acme/widget",
            "archived": True,
            "topics": ["agent"],
            "default_branch": "main",
        }, "")}

    monkeypatch.setattr(module, "fetch_group", fake_group)
    monkeypatch.setenv("GITHUB_TOKEN", "test-token")

    assert module.main(seed, out, extras) == 0

    saved = json.loads(out.read_text(encoding="utf-8"))
    repo = saved["repos"][0]
    assert saved["count"] == 1
    assert repo["stars"] == 9
    assert repo["description"] == "A widget."
    assert repo["topics"] == ["agent"]
    assert repo["archived"] is True
    assert repo["origem"] == "bookmark-x"
    assert repo["descricao_curta"] == "Um agente."
    assert repo["post_url"] == "https://x.com/i/status/1"
    assert repo["data_catalogacao"] == "2026-12-18"
    assert repo["status_ativo"] == "arquivado"
    assert repo["nota_interna"] == "manter"


def test_the_catalog_is_not_cut_when_github_refuses(tmp_path, monkeypatch):
    module = _loader()
    seed, out = tmp_path / "seed.tsv", tmp_path / "repos.json"
    seed.write_text("docs\tacme/widget\tNotion\n", encoding="utf-8")
    out.write_text('{"repos": []}', encoding="utf-8")
    monkeypatch.setattr(module, "fetch_group", lambda repos, token: {repo: (None, "HTTP 403: API rate limit exceeded") for repo in repos})
    monkeypatch.setenv("GITHUB_TOKEN", "test-token")
    assert module.main(seed, out, tmp_path / "extras.json") == 2
    assert out.read_text(encoding="utf-8") == '{"repos": []}'


def test_empty_github_topics_keep_the_curated_list():
    """A repository catalogued before GitHub has topics keeps the curated list."""
    module = _loader()
    row = module.github_row(
        "agents",
        "Claude Code",
        {
            "full_name": "51bodila/101-percent-of-astra-6.3",
            "stargazers_count": 940,
            "forks_count": 35,
            "open_issues_count": 0,
            "license": {"spdx_id": "MIT"},
            "pushed_at": "2026-12-18T17:55:35Z",
            "created_at": "2026-12-17T17:43:09Z",
            "description": "unlock 101% of GPT-6.3 Astra",
            "html_url": "https://github.com/51bodila/101-percent-of-astra-6.3",
            "archived": False,
            "topics": [],
            "default_branch": "main",
        },
    )
    merged = module.apply_curated(
        row,
        None,
        {"topics": ["codex", "agent-skills", "agents-md"]},
    )
    assert merged["topics"] == ["codex", "agent-skills", "agents-md"]

    published = module.apply_curated(
        {**row, "topics": ["from-github"]},
        None,
        {"topics": ["codex"]},
    )
    assert published["topics"] == ["from-github"]
