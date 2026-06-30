"""End-to-end orchestration test with every external mocked.

Runs the real pipeline.run() against patched ingest/notify and a temp data dir,
asserting a signed snapshot, history, insight file, and clean exit code.
"""
import json

import pytest

import pipeline
import store as store_mod

RAW = [
    {"id": "bitcoin", "symbol": "btc", "name": "Bitcoin", "current_price": 65000,
     "price_change_percentage_24h": 3.0, "market_cap": 1.2e12, "total_volume": 3e10},
    {"id": "ethereum", "symbol": "eth", "name": "Ethereum", "current_price": 3200,
     "price_change_percentage_24h": -1.0, "market_cap": 4e11, "total_volume": 1.5e10},
]


@pytest.fixture
def temp_data(tmp_path, monkeypatch):
    """Redirect all on-disk writes into a temp dir."""
    snap = tmp_path / "snapshots"
    hist = tmp_path / "history.csv"
    latest = tmp_path / "latest_insight.json"
    monkeypatch.setattr(store_mod, "SNAPSHOT_DIR", snap)
    monkeypatch.setattr(store_mod, "HISTORY_CSV", hist)
    monkeypatch.setattr(pipeline, "LATEST_INSIGHT", latest)
    monkeypatch.setenv("PIPELINE_SIGNING_KEY", "fixed-test-key-aaaaaaaaaaaaaaaa")
    return {"snap": snap, "hist": hist, "latest": latest}


def test_full_run_succeeds_offline(temp_data, monkeypatch):
    # Mock ingest (no network) and notify (no Telegram).
    monkeypatch.setattr(pipeline, "fetch_market_data", lambda coins, api_key=None: RAW)
    sent = {"called": False}
    monkeypatch.setattr(pipeline, "send_telegram",
                        lambda *a, **k: sent.__setitem__("called", True) or True)

    code = pipeline.run(use_ai=False, notify=True)

    assert code == 0
    assert list(temp_data["snap"].glob("snapshot_*.json"))  # snapshot written
    assert temp_data["hist"].exists()                        # history written
    assert temp_data["latest"].exists()                      # insight persisted
    payload = json.loads(temp_data["latest"].read_text())
    assert "insight" in payload and payload["records"]
    assert sent["called"] is True


def test_ingest_failure_returns_nonzero(temp_data, monkeypatch):
    from ingest import IngestError
    def boom(coins, api_key=None):
        raise IngestError("network down")
    monkeypatch.setattr(pipeline, "fetch_market_data", boom)
    code = pipeline.run(use_ai=False, notify=False)
    assert code == 1


def test_empty_after_transform_returns_nonzero(temp_data, monkeypatch):
    # All rows lack a price -> transform yields nothing.
    monkeypatch.setattr(pipeline, "fetch_market_data",
                        lambda coins, api_key=None: [{"id": "x", "symbol": "x", "name": "X"}])
    code = pipeline.run(use_ai=False, notify=False)
    assert code == 1


def test_no_notify_skips_telegram(temp_data, monkeypatch):
    monkeypatch.setattr(pipeline, "fetch_market_data", lambda coins, api_key=None: RAW)
    called = {"v": False}
    monkeypatch.setattr(pipeline, "send_telegram",
                        lambda *a, **k: called.__setitem__("v", True) or True)
    code = pipeline.run(use_ai=False, notify=False)
    assert code == 0
    assert called["v"] is False


def test_missing_coin_logged_but_run_succeeds(temp_data, monkeypatch, caplog):
    import logging
    # Track 3 coins but the source only returns 2
    monkeypatch.setenv("TRACKED_COINS", "bitcoin,ethereum,solana")
    monkeypatch.setattr(pipeline, "fetch_market_data", lambda coins, api_key=None: RAW)  # only btc, eth
    monkeypatch.setattr(pipeline, "send_telegram", lambda *a, **k: True)
    with caplog.at_level(logging.WARNING):
        code = pipeline.run(use_ai=False, notify=False)
    assert code == 0
    assert any("solana" in r.message for r in caplog.records)
