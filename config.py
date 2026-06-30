"""Central configuration and secrets loading.

All secrets come from the environment (loaded from a gitignored .env in dev).
Nothing secret is ever hardcoded here. The startup guard fails loudly and
clearly when a required secret is missing for the operation being requested.
"""
from __future__ import annotations

import os
import logging
import secrets
from dataclasses import dataclass

try:
    from dotenv import load_dotenv
    load_dotenv()  # loads .env if present; no-op in environments without it
except ImportError:  # python-dotenv optional at runtime; env may be set directly
    pass


DEFAULT_MODEL = "claude-haiku-4-5-20251001"
DEFAULT_COINS = "bitcoin,ethereum,solana,cardano,dogecoin"


@dataclass(frozen=True)
class Config:
    anthropic_api_key: str | None
    anthropic_model: str
    signing_key: str
    telegram_bot_token: str | None
    telegram_chat_id: str | None
    coingecko_api_key: str | None
    tracked_coins: list[str]

    @property
    def ai_enabled(self) -> bool:
        return bool(self.anthropic_api_key)

    @property
    def telegram_enabled(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_chat_id)


def load_config() -> Config:
    """Build a Config from the environment.

    The signing key falls back to an ephemeral random value if unset, so the
    pipeline still runs in a fresh clone — but a warning-worthy note is that a
    persistent PIPELINE_SIGNING_KEY is required to verify snapshots written by a
    previous run. (store.verify_snapshot handles that explicitly.)
    """
    signing_key = os.environ.get("PIPELINE_SIGNING_KEY")
    if not signing_key:
        # Ephemeral key: signing/verification works only WITHIN a single process.
        # Cross-process verification (e.g. dashboard verifying pipeline output)
        # requires a persistent PIPELINE_SIGNING_KEY in the environment.
        signing_key = secrets.token_hex(32)
        logging.getLogger(__name__).warning(
            "PIPELINE_SIGNING_KEY not set; using an ephemeral key. Snapshots "
            "written now cannot be verified by a separate process (e.g. the "
            "dashboard). Set PIPELINE_SIGNING_KEY in .env for persistent integrity."
        )

    coins_raw = os.environ.get("TRACKED_COINS", DEFAULT_COINS)
    coins = [c.strip() for c in coins_raw.split(",") if c.strip()]

    return Config(
        anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY") or None,
        anthropic_model=os.environ.get("ANTHROPIC_MODEL", DEFAULT_MODEL),
        signing_key=signing_key,
        telegram_bot_token=os.environ.get("TELEGRAM_BOT_TOKEN") or None,
        telegram_chat_id=os.environ.get("TELEGRAM_CHAT_ID") or None,
        coingecko_api_key=os.environ.get("COINGECKO_API_KEY") or None,
        tracked_coins=coins,
    )


def require_ai(config: Config) -> None:
    """Startup guard: call before an operation that *must* use the live AI.

    Exits clearly rather than letting the SDK raise a cryptic auth error deep
    in the call stack.
    """
    if not config.ai_enabled:
        raise SystemExit(
            "ANTHROPIC_API_KEY is not set. Either:\n"
            "  - copy .env.example to .env and add your key, or\n"
            "  - run with --no-ai to use the deterministic fallback summary."
        )
