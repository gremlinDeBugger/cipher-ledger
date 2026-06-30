"""Notify stage: push the insight + top movers to Telegram.

Optional and gated: if no bot token / chat id is configured, it no-ops with a
logged note rather than failing the pipeline. Network errors are caught and
reported, never raised into the orchestrator.
"""
from __future__ import annotations

import logging
from typing import Any

import requests

from formatting import fmt_price as _fmt_price

logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org/bot{token}/sendMessage"


def build_message(insight: str, records: list[dict[str, Any]]) -> str:
    """Compose a compact Telegram message: headline insight + a few movers.

    Sent as plain text (no parse_mode) so arbitrary AI prose in `insight`
    cannot break Telegram's Markdown parser.
    """
    lines = ["\U0001F4CA Cipher Ledger", "", insight, ""]
    ranked = sorted(
        (r for r in records if r.get("change_24h_pct") is not None),
        key=lambda r: r["change_24h_pct"],
        reverse=True,
    )
    for r in ranked[:5]:
        arrow = "\U0001F7E2" if r["change_24h_pct"] >= 0 else "\U0001F534"
        lines.append(
            f"{arrow} {r['symbol']}: {_fmt_price(r['price_usd'])} "
            f"({r['change_24h_pct']:+.1f}%)"
        )
    return "\n".join(lines)


def send_telegram(
    insight: str,
    records: list[dict[str, Any]],
    *,
    bot_token: str | None,
    chat_id: str | None,
    session: requests.Session | None = None,
) -> bool:
    """Send the message. Returns True on success, False if skipped or failed.

    Never raises — notification is best-effort and must not break the run.
    """
    if not bot_token or not chat_id:
        logger.info("Telegram not configured; skipping notification.")
        return False

    _owned_session = None
    if session is None:
        _owned_session = requests.Session()
        session = _owned_session

    try:
        resp = session.post(
            TELEGRAM_API.format(token=bot_token),
            json={
                "chat_id": chat_id,
                "text": build_message(insight, records),
            },
            timeout=15,
        )
        resp.raise_for_status()
        return True
    except requests.RequestException as exc:
        logger.warning("Telegram send failed: %s", exc)
        return False
    finally:
        if _owned_session is not None:
            _owned_session.close()
