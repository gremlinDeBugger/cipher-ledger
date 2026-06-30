"""Transform stage: raw API records -> clean, normalized records.

Uses pandas for vectorized cleaning and type coercion, then emits plain
list[dict] records so downstream stages (signing, AI, CSV) stay simple and
JSON-serializable. The DataFrame is the working representation; the records
are the contract.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import pandas as pd

COLUMN_MAP = {
    "id": "id",
    "symbol": "symbol",
    "name": "name",
    "current_price": "price_usd",
    "price_change_percentage_24h": "change_24h_pct",
    "market_cap": "market_cap",
    "total_volume": "volume_24h",
}

NUMERIC_COLS = ["price_usd", "change_24h_pct", "market_cap", "volume_24h"]


def to_dataframe(
    raw: list[dict[str, Any]],
    *,
    fetched_at: datetime | None = None,
) -> pd.DataFrame:
    """Build a clean, typed DataFrame from raw API rows."""
    stamp = (fetched_at or datetime.now(timezone.utc)).isoformat()

    if not raw:
        return pd.DataFrame(columns=list(COLUMN_MAP.values()) + ["fetched_at"])

    df = pd.DataFrame(raw)
    present = {src: dst for src, dst in COLUMN_MAP.items() if src in df.columns}
    df = df[list(present.keys())].rename(columns=present)

    for col in COLUMN_MAP.values():
        if col not in df.columns:
            df[col] = pd.NA

    for col in NUMERIC_COLS:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    for col in ["id", "symbol", "name"]:
        df[col] = df[col].astype("string").str.strip()
    df["symbol"] = df["symbol"].str.upper()

    df = df[df["price_usd"].notna()].copy()
    df["fetched_at"] = stamp

    return df.reset_index(drop=True)


def normalize_records(
    raw: list[dict[str, Any]],
    *,
    fetched_at: datetime | None = None,
) -> list[dict[str, Any]]:
    """Clean the raw rows and return JSON-serializable record dicts."""
    df = to_dataframe(raw, fetched_at=fetched_at)
    if df.empty:
        return []
    records = df.astype(object).where(df.notna(), None).to_dict(orient="records")
    clean: list[dict[str, Any]] = []
    for rec in records:
        clean.append(
            {
                "id": rec["id"],
                "symbol": rec["symbol"],
                "name": rec["name"],
                "price_usd": float(rec["price_usd"]),
                "change_24h_pct": (
                    None if rec["change_24h_pct"] is None
                    else float(rec["change_24h_pct"])
                ),
                "market_cap": (
                    None if rec["market_cap"] is None else float(rec["market_cap"])
                ),
                "volume_24h": (
                    None if rec["volume_24h"] is None else float(rec["volume_24h"])
                ),
                "fetched_at": rec["fetched_at"],
            }
        )
    return clean


def summarize_movers(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Highlights used by both the AI prompt and the deterministic fallback."""
    with_change = [r for r in records if r.get("change_24h_pct") is not None]
    top = max(with_change, key=lambda r: r["change_24h_pct"], default=None)
    bottom = min(with_change, key=lambda r: r["change_24h_pct"], default=None)
    return {"count": len(records), "top_mover": top, "worst_mover": bottom}
