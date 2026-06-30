import json

from store import (
    write_snapshot, verify_snapshot, append_history,
    latest_snapshots, load_records,
)

KEY = "test-signing-key-0123456789abcdef"

RECORDS = [
    {"id": "bitcoin", "symbol": "BTC", "name": "Bitcoin",
     "price_usd": 65000.0, "change_24h_pct": 2.5,
     "market_cap": 1.2e12, "volume_24h": 3.0e10,
     "fetched_at": "2026-06-29T12:00:00+00:00"},
]


def test_sign_and_verify_roundtrip(tmp_path):
    path = write_snapshot(RECORDS, KEY, snapshot_dir=tmp_path)
    assert path.exists()
    assert verify_snapshot(path, KEY) is True


def test_tamper_detected(tmp_path):
    path = write_snapshot(RECORDS, KEY, snapshot_dir=tmp_path)
    env = json.loads(path.read_text())
    # Mutate a price after signing — verification must fail.
    env["payload"]["records"][0]["price_usd"] = 1.0
    path.write_text(json.dumps(env))
    assert verify_snapshot(path, KEY) is False


def test_wrong_key_fails(tmp_path):
    path = write_snapshot(RECORDS, KEY, snapshot_dir=tmp_path)
    assert verify_snapshot(path, "the-wrong-key") is False


def test_corrupt_file_returns_false(tmp_path):
    bad = tmp_path / "snapshot_bad.json"
    bad.write_text("{ not valid json")
    assert verify_snapshot(bad, KEY) is False


def test_load_records_roundtrip(tmp_path):
    path = write_snapshot(RECORDS, KEY, snapshot_dir=tmp_path)
    assert load_records(path) == RECORDS


def test_append_history_writes_header_once(tmp_path):
    csv_path = tmp_path / "history.csv"
    append_history(RECORDS, history_csv=csv_path)
    append_history(RECORDS, history_csv=csv_path)
    lines = csv_path.read_text().strip().splitlines()
    # 1 header + 2 data rows
    assert len(lines) == 3
    assert lines[0].startswith("fetched_at")


def test_latest_snapshots_orders_newest_last(tmp_path):
    import time
    p1 = write_snapshot(RECORDS, KEY, snapshot_dir=tmp_path)
    time.sleep(0.01)
    p2 = write_snapshot(RECORDS, KEY, snapshot_dir=tmp_path)
    latest = latest_snapshots(2, snapshot_dir=tmp_path)
    assert latest[-1].name >= latest[0].name
    assert {p1.name, p2.name} == {p.name for p in latest}


def test_history_pruned_to_max_rows(tmp_path):
    csv_path = tmp_path / "history.csv"
    # Write 20 batches of 1 record with a tiny cap
    rec = dict(RECORDS[0])
    for i in range(20):
        append_history([rec], history_csv=csv_path, max_rows=5)
    lines = csv_path.read_text().strip().splitlines()
    # 1 header + at most 5 data rows
    assert len(lines) == 6
    assert lines[0].startswith("fetched_at")


def test_history_not_pruned_when_small(tmp_path):
    csv_path = tmp_path / "history.csv"
    append_history(RECORDS, history_csv=csv_path, max_rows=100)
    lines = csv_path.read_text().strip().splitlines()
    assert len(lines) == 1 + len(RECORDS)
