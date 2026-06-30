from datetime import datetime, timezone

from transform import normalize_records, summarize_movers


RAW = [
    {
        "id": "bitcoin", "symbol": "btc", "name": "Bitcoin",
        "current_price": 65000, "price_change_percentage_24h": 2.5,
        "market_cap": 1.2e12, "total_volume": 3.0e10,
    },
    {
        "id": "ethereum", "symbol": "eth", "name": "Ethereum",
        "current_price": 3200, "price_change_percentage_24h": -1.2,
        "market_cap": 4.0e11, "total_volume": 1.5e10,
    },
]


def test_normalize_basic_shape():
    out = normalize_records(RAW)
    assert len(out) == 2
    assert out[0]["symbol"] == "BTC"  # uppercased
    assert out[0]["price_usd"] == 65000.0
    assert "fetched_at" in out[0]


def test_normalize_coerces_string_numbers():
    raw = [{"id": "x", "symbol": "x", "name": "X",
            "current_price": "100.5", "price_change_percentage_24h": "3.1"}]
    out = normalize_records(raw)
    assert out[0]["price_usd"] == 100.5
    assert out[0]["change_24h_pct"] == 3.1


def test_normalize_drops_rows_without_price():
    raw = [{"id": "bad", "symbol": "bad", "name": "Bad", "current_price": None}]
    assert normalize_records(raw) == []


def test_normalize_handles_missing_change():
    raw = [{"id": "x", "symbol": "x", "name": "X", "current_price": 10}]
    out = normalize_records(raw)
    assert out[0]["change_24h_pct"] is None


def test_fetched_at_is_iso_utc():
    ts = datetime(2026, 6, 29, 12, 0, tzinfo=timezone.utc)
    out = normalize_records(RAW, fetched_at=ts)
    assert out[0]["fetched_at"] == ts.isoformat()


def test_summarize_movers_picks_extremes():
    out = normalize_records(RAW)
    movers = summarize_movers(out)
    assert movers["count"] == 2
    assert movers["top_mover"]["symbol"] == "BTC"
    assert movers["worst_mover"]["symbol"] == "ETH"


def test_summarize_empty():
    movers = summarize_movers([])
    assert movers["count"] == 0
    assert movers["top_mover"] is None


def test_to_dataframe_empty_input_has_columns():
    from transform import to_dataframe
    df = to_dataframe([])
    assert df.empty
    assert "price_usd" in df.columns


def test_unknown_extra_columns_ignored():
    raw = [{"id": "x", "symbol": "x", "name": "X", "current_price": 10,
            "garbage_field": "ignore me", "another": 999}]
    out = normalize_records(raw)
    assert "garbage_field" not in out[0]
    assert out[0]["price_usd"] == 10.0


def test_string_price_with_commas_becomes_nan_and_dropped():
    # pandas to_numeric can't parse "1,000" -> NaN -> row dropped
    raw = [{"id": "x", "symbol": "x", "name": "X", "current_price": "1,000"}]
    assert normalize_records(raw) == []


def test_whitespace_trimmed_in_strings():
    raw = [{"id": "  bitcoin  ", "symbol": " btc ", "name": "  Bitcoin ",
            "current_price": 100}]
    out = normalize_records(raw)
    assert out[0]["id"] == "bitcoin"
    assert out[0]["symbol"] == "BTC"
    assert out[0]["name"] == "Bitcoin"
