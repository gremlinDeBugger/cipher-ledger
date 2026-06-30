"""Insight stage: turn the numbers into a short plain-English summary.

When an Anthropic API key is configured, this calls the real API. When it is
not (or the call fails), it returns a deterministic summary computed from the
data, so the pipeline NEVER crashes because the AI stage was unavailable. The
fallback is honest: it states the same top/bottom movers the AI would describe.
"""
from __future__ import annotations

import logging
from typing import Any

from transform import summarize_movers
from formatting import fmt_price as _fmt_price, fmt_pct as _fmt_pct

logger = logging.getLogger(__name__)


def deterministic_summary(records: list[dict[str, Any]]) -> str:
    """Number-based summary — no AI, never fails."""
    movers = summarize_movers(records)
    if movers["count"] == 0:
        return "No market data available for this run."

    parts = [f"Tracked {movers['count']} assets."]
    top = movers["top_mover"]
    bottom = movers["worst_mover"]
    if top:
        parts.append(
            f"Top mover: {top['symbol']} at {_fmt_price(top['price_usd'])} "
            f"({_fmt_pct(top['change_24h_pct'])} 24h)."
        )
    if bottom and bottom is not top:
        parts.append(
            f"Weakest: {bottom['symbol']} ({_fmt_pct(bottom['change_24h_pct'])} 24h)."
        )
    return " ".join(parts)


def _build_prompt(records: list[dict[str, Any]]) -> str:
    lines = [
        f"{r['symbol']}: {_fmt_price(r['price_usd'])} ({_fmt_pct(r.get('change_24h_pct'))} 24h)"
        for r in records
    ]
    return (
        "Here is the latest crypto market snapshot:\n"
        + "\n".join(lines)
        + "\n\nIn 2-3 sentences, summarize what moved and why it might matter "
        "to someone monitoring prices. Be concrete and neutral; no financial advice."
    )


def generate_insight(
    records: list[dict[str, Any]],
    *,
    api_key: str | None,
    model: str,
    client: Any | None = None,
) -> str:
    """Return an insight string. Uses the AI when a key/client is available,
    otherwise the deterministic fallback. Any AI error degrades to fallback.
    """
    if not records:
        return "No market data available for this run."

    if not api_key and client is None:
        return deterministic_summary(records)

    try:
        if client is None:
            import anthropic  # imported lazily so the dep is optional offline
            client = anthropic.Anthropic(api_key=api_key)

        resp = client.messages.create(
            model=model,
            max_tokens=200,
            messages=[{"role": "user", "content": _build_prompt(records)}],
        )
        # Concatenate any text blocks in the response.
        text = "".join(
            block.text for block in resp.content if getattr(block, "type", None) == "text"
        ).strip()
        return text or deterministic_summary(records)
    except Exception as exc:  # noqa: BLE001 — degrade gracefully on any failure
        logger.warning("AI insight failed, using fallback: %s", exc)
        return deterministic_summary(records)
