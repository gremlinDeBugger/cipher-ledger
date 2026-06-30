"""Store stage: persist snapshots with tamper-evident integrity.

Each run is written as a JSON snapshot whose payload is signed with HMAC-SHA256
using a secret signing key. verify_snapshot() recomputes the signature and
confirms the payload has not been altered on disk. A constant-time comparison
guards against timing attacks.

This is the security showcase: simple, real, and verifiable — not theater.
"""
from __future__ import annotations

import csv
import hashlib
import hmac
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DATA_DIR = Path("data")
SNAPSHOT_DIR = DATA_DIR / "snapshots"
HISTORY_CSV = DATA_DIR / "history.csv"

HISTORY_FIELDS = [
    "fetched_at", "id", "symbol", "name",
    "price_usd", "change_24h_pct", "market_cap", "volume_24h",
]


def _canonical(payload: Any) -> bytes:
    """Deterministic JSON encoding so signing is stable across runs."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()


def _sign(payload: Any, signing_key: str) -> str:
    return hmac.new(
        signing_key.encode(), _canonical(payload), hashlib.sha256
    ).hexdigest()


def write_snapshot(
    records: list[dict[str, Any]],
    signing_key: str,
    *,
    snapshot_dir: Path | None = None,
) -> Path:
    """Write a signed snapshot and return its path."""
    snapshot_dir = snapshot_dir or SNAPSHOT_DIR
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    signed_at = datetime.now(timezone.utc).isoformat()
    payload = {"signed_at": signed_at, "records": records}

    envelope = {
        "payload": payload,
        "signature": _sign(payload, signing_key),
        "algorithm": "HMAC-SHA256",
    }

    # Filesystem-safe timestamp: strip separators and the timezone '+'.
    ts = "".join(c for c in signed_at if c.isalnum())
    path = snapshot_dir / f"snapshot_{ts}.json"
    # Guard against same-microsecond collisions (rapid successive runs/tests).
    suffix = 1
    while path.exists():
        path = snapshot_dir / f"snapshot_{ts}_{suffix}.json"
        suffix += 1
    path.write_text(json.dumps(envelope, indent=2))
    return path


def verify_snapshot(path: Path, signing_key: str) -> bool:
    """Return True iff the snapshot's signature matches its payload.

    Returns False on any tampering, corruption, or wrong key. Uses a
    constant-time comparison.
    """
    try:
        envelope = json.loads(Path(path).read_text())
        expected = _sign(envelope["payload"], signing_key)
        return hmac.compare_digest(expected, envelope["signature"])
    except (OSError, KeyError, ValueError):
        return False


def append_history(
    records: list[dict[str, Any]],
    *,
    history_csv: Path | None = None,
    max_rows: int = 10000,
) -> None:
    """Append clean records to the rolling history CSV (creates header once).

    Caps the file at max_rows data rows (keeping the most recent) so a
    long-running scheduled job can't grow it without bound.
    """
    history_csv = history_csv or HISTORY_CSV
    history_csv.parent.mkdir(parents=True, exist_ok=True)
    with history_csv.open("a", newline="") as fh:
        # os.fstat() on the open descriptor gives the true file size without a
        # TOCTOU race between exists()/stat() and the subsequent open("a").
        write_header = os.fstat(fh.fileno()).st_size == 0
        writer = csv.DictWriter(fh, fieldnames=HISTORY_FIELDS, extrasaction="ignore")
        if write_header:
            writer.writeheader()
        for rec in records:
            writer.writerow(rec)
    _prune_history(history_csv, max_rows)


def _prune_history(history_csv: Path, max_rows: int) -> None:
    """Keep only the most recent max_rows data rows in the history file."""
    if not history_csv.exists():
        return
    with history_csv.open(newline="") as fh:
        reader = csv.reader(fh)
        rows = list(reader)
    if len(rows) <= max_rows + 1:  # +1 for header
        return
    header, data = rows[0], rows[1:]
    kept = data[-max_rows:]
    with history_csv.open("w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        writer.writerows(kept)


def latest_snapshots(n: int = 2, *, snapshot_dir: Path | None = None) -> list[Path]:
    """Return up to the n most recent snapshot paths, newest last."""
    snapshot_dir = snapshot_dir or SNAPSHOT_DIR
    if not snapshot_dir.exists():
        return []
    files = sorted(snapshot_dir.glob("snapshot_*.json"))
    return files[-n:]


def load_records(path: Path) -> list[dict[str, Any]]:
    try:
        envelope = json.loads(Path(path).read_text())
        return envelope["payload"]["records"]
    except (OSError, KeyError, ValueError) as exc:
        raise ValueError(f"Cannot read records from {path}: {exc}") from exc
