"""Ingest stage: fetch raw market data from the source API.

Hidden behind a small interface so the data source can be swapped later
without touching downstream stages. Raises IngestError on failure rather than
returning partial/empty data.
"""
from __future__ import annotations

import time
from typing import Any

import requests

COINGECKO_URL = "https://api.coingecko.com/api/v3/coins/markets"


class IngestError(RuntimeError):
    """Raised when market data cannot be fetched after retries."""


def fetch_market_data(
    coin_ids: list[str],
    *,
    vs_currency: str = "usd",
    max_retries: int = 3,
    backoff_seconds: float = 1.0,
    api_key: str | None = None,
    session: requests.Session | None = None,
) -> list[dict[str, Any]]:
    """Fetch current market data for the given coin ids.

    Returns a list of raw per-coin dicts. Retries with exponential backoff on
    transient failures; raises IngestError if all attempts fail.

    A CoinGecko demo API key (free, from the CoinGecko dashboard) can be passed
    via `api_key`; it is sent as the `x-cg-demo-api-key` header. The keyless
    public endpoint is heavily rate-limited and may return 403, so a key is
    recommended for reliable scheduled runs.
    """
    if not coin_ids:
        raise IngestError("No coin ids provided to fetch_market_data.")

    params = {
        "vs_currency": vs_currency,
        "ids": ",".join(coin_ids),
        "price_change_percentage": "24h",
        "order": "market_cap_desc",
    }
    headers = {"x-cg-demo-api-key": api_key} if api_key else None

    # Use the injected session directly; only create (and own) one internally.
    _owned_session = None
    if session is None:
        _owned_session = requests.Session()
        session = _owned_session

    try:
        last_err: Exception | None = None
        for attempt in range(max_retries):
            try:
                resp = session.get(
                    COINGECKO_URL, params=params, headers=headers, timeout=15
                )
                resp.raise_for_status()
                data = resp.json()
                if not isinstance(data, list) or not data:
                    raise IngestError("API returned no market data.")
                return data
            except (requests.RequestException, ValueError, IngestError) as exc:
                last_err = exc
                if attempt < max_retries - 1:
                    time.sleep(backoff_seconds * (2 ** attempt))
    finally:
        if _owned_session is not None:
            _owned_session.close()

    raise IngestError(
        f"Failed to fetch market data after {max_retries} attempts: {last_err}"
    )
