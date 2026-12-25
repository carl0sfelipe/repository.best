import pytest


@pytest.fixture(autouse=True)
def own_queue(monkeypatch, tmp_path):
    """No test touches the real queue of suggestions."""
    monkeypatch.setenv("RB_SUGGESTIONS_DB_PATH", str(tmp_path / "suggestions.sqlite3"))
    monkeypatch.delenv("RB_ADMIN_KEY_FILE", raising=False)
    monkeypatch.setenv("RB_GITHUB_TOKEN_FILE", str(tmp_path / "keys" / "github"))
    monkeypatch.setenv("RB_ZAI_KEY_FILE", str(tmp_path / "keys" / "zai"))
    monkeypatch.setenv("RB_DEEPSEEK_KEY_FILE", str(tmp_path / "keys" / "deepseek"))
    for name in ("RB_CONTACT_URL", "RB_DEPLOY_HETZNER_URL", "RB_DEPLOY_RAILWAY_URL", "RB_DEPLOY_DIGITALOCEAN_URL", "DEEPSEEK_API_KEY"):
        monkeypatch.delenv(name, raising=False)
