"""Shared display formatting helpers.

One source of truth so price and percentage formatting is identical across the
insight summary, the Telegram message, and the dashboard.
"""
from __future__ import annotations


def fmt_price(price: float | None) -> str:
    """Format a USD price with enough precision for micro-priced assets.

    >= $1     -> two decimals with thousands separators ($65,000.00)
    >= $0.01  -> four decimals ($0.5000)
    < $0.01   -> up to eight decimals, trailing zeros trimmed ($0.000008)
    == $0     -> $0
    < $0      -> prefixed with minus sign (-$1.23)
    """
    if price is None:
        return "—"
    if price < 0:
        return f"-{fmt_price(-price)}"
    if price >= 1:
        return f"${price:,.2f}"
    if price >= 0.01:
        return f"${price:.4f}"
    return f"${price:.8f}".rstrip("0").rstrip(".") if price > 0 else "$0"


def fmt_pct(value: float | None) -> str:
    """Format a signed percentage, or 'n/a' when missing."""
    if value is None:
        return "n/a"
    return f"{value:+.1f}%"
