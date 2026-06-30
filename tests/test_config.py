import pytest

import config as config_mod
from config import load_config, require_ai, Config


def test_defaults_when_env_absent(monkeypatch):
    for var in ["ANTHROPIC_API_KEY", "ANTHROPIC_MODEL", "PIPELINE_SIGNING_KEY",
                "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "TRACKED_COINS"]:
        monkeypatch.delenv(var, raising=False)
    cfg = load_config()
    assert cfg.ai_enabled is False
    assert cfg.telegram_enabled is False
    assert cfg.anthropic_model == config_mod.DEFAULT_MODEL
    assert "bitcoin" in cfg.tracked_coins
    # ephemeral signing key still generated so the pipeline can run
    assert len(cfg.signing_key) >= 32


def test_env_values_picked_up(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "bot123")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "456")
    monkeypatch.setenv("TRACKED_COINS", "bitcoin, ethereum ,solana")
    cfg = load_config()
    assert cfg.ai_enabled is True
    assert cfg.telegram_enabled is True
    assert cfg.tracked_coins == ["bitcoin", "ethereum", "solana"]


def test_require_ai_raises_without_key():
    cfg = Config(anthropic_api_key=None, anthropic_model="m", signing_key="k",
                 telegram_bot_token=None, telegram_chat_id=None, coingecko_api_key=None,
                 tracked_coins=["bitcoin"])
    with pytest.raises(SystemExit):
        require_ai(cfg)


def test_require_ai_passes_with_key():
    cfg = Config(anthropic_api_key="sk-ant-x", anthropic_model="m", signing_key="k",
                 telegram_bot_token=None, telegram_chat_id=None, coingecko_api_key=None,
                 tracked_coins=["bitcoin"])
    require_ai(cfg)  # should not raise


def test_empty_string_env_treated_as_absent(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    cfg = load_config()
    assert cfg.ai_enabled is False
