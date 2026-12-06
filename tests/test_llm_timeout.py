from app.core.config import Settings
from app.services.llm import client


def test_client_uses_configured_timeout(monkeypatch):
    settings = Settings(
        _env_file=None,
        llm_provider="openrouter",
        openrouter_api_key="test-key",
        llm_timeout=300,
    )
    monkeypatch.setattr(client, "get_settings", lambda: settings)

    llm = client.AnthropicClient()

    assert llm._client.timeout == 300


def test_default_timeout_is_unchanged():
    assert Settings(_env_file=None).llm_timeout == 60.0
