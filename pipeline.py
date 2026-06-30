"""Orchestrator: run the full pipeline once.

Stages: ingest -> transform -> store (signed) -> insight (AI/fallback)
-> notify (Telegram, optional). Structured logging throughout; exits non-zero
on a fatal error so cron failures are visible.

Usage:
    python pipeline.py                 # full run
    python pipeline.py --no-ai         # skip live AI (deterministic summary)
    python pipeline.py --no-notify     # skip Telegram
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import tempfile
from pathlib import Path

from config import load_config
from ingest import fetch_market_data, IngestError
from transform import normalize_records
from store import write_snapshot, verify_snapshot, append_history
from insight import generate_insight
from notify import send_telegram

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("pipeline")

LATEST_INSIGHT = Path("data") / "latest_insight.json"


def _atomic_write_json(path: Path, data: object) -> None:
    """Write JSON to *path* atomically via a same-directory temp file + rename.

    Prevents the dashboard from reading a partially-written file when the
    pipeline and dashboard run concurrently.
    """
    dir_ = path.parent
    fd, tmp = tempfile.mkstemp(dir=dir_, suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as fh:
            json.dump(data, fh, indent=2)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def run(*, use_ai: bool = True, notify: bool = True) -> int:
    """Execute one pipeline pass. Returns a process exit code."""
    config = load_config()

    # 1. Ingest
    try:
        raw = fetch_market_data(config.tracked_coins, api_key=config.coingecko_api_key)
    except IngestError as exc:
        logger.error("Ingest failed: %s", exc)
        return 1
    logger.info("Fetched %d raw rows.", len(raw))

    # 2. Transform
    records = normalize_records(raw)
    if not records:
        logger.error("No usable records after transform; aborting.")
        return 1
    logger.info("Normalized to %d clean records.", len(records))

    # Warn if any tracked coin is missing from the cleaned output (the source
    # may have dropped it, or returned an unusable row).
    received = {r["id"] for r in records}
    missing = [c for c in config.tracked_coins if c not in received]
    if missing:
        logger.warning("Tracked coins missing from results: %s", ", ".join(missing))

    # 3. Store (signed) + integrity self-check
    snapshot_path = write_snapshot(records, config.signing_key)
    if not verify_snapshot(snapshot_path, config.signing_key):
        logger.error("Snapshot failed its own integrity check; aborting.")
        return 1
    append_history(records)
    logger.info("Stored signed snapshot %s (verified).", snapshot_path.name)

    # 4. Insight (AI when enabled+available, else deterministic fallback)
    api_key = config.anthropic_api_key if use_ai else None
    insight = generate_insight(
        records, api_key=api_key, model=config.anthropic_model
    )
    logger.info("Insight: %s", insight)

    LATEST_INSIGHT.parent.mkdir(parents=True, exist_ok=True)
    _atomic_write_json(LATEST_INSIGHT, {"insight": insight, "records": records})

    # 5. Notify (optional, best-effort)
    if notify:
        sent = send_telegram(
            insight, records,
            bot_token=config.telegram_bot_token,
            chat_id=config.telegram_chat_id,
        )
        logger.info("Telegram notification sent: %s", sent)

    logger.info("Pipeline run complete.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the market signal pipeline.")
    parser.add_argument("--no-ai", action="store_true", help="Skip live AI; use fallback summary.")
    parser.add_argument("--no-notify", action="store_true", help="Skip Telegram notification.")
    args = parser.parse_args(argv)
    return run(use_ai=not args.no_ai, notify=not args.no_notify)


if __name__ == "__main__":
    sys.exit(main())
