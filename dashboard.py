"""Dashboard stage: serve the latest signed snapshot as a web view.

A small Flask app that reads the most recent snapshot + insight from disk and
renders a single-purpose dashboard: headline insight, the signed-integrity
badge, the movers table, and a sparkline of recent history. Read-only; it does
not run the pipeline. Run `python pipeline.py` first to produce data.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from flask import Flask, render_template_string

from config import load_config
from store import latest_snapshots, load_records, verify_snapshot
from formatting import fmt_price as _fmt_price

app = Flask(__name__)

DATA_DIR = Path("data")
LATEST_INSIGHT = DATA_DIR / "latest_insight.json"
HISTORY_CSV = DATA_DIR / "history.csv"

# Load config once at startup so load_config() is not called on every request
# (which would emit a warning on every page load when PIPELINE_SIGNING_KEY is unset).
_config = load_config()


def _load_latest() -> dict:
    snaps = latest_snapshots(1)
    if not snaps:
        return {"records": [], "insight": "No data yet. Run the pipeline first.",
                "verified": False, "history": {}}

    snap = snaps[0]
    verified = verify_snapshot(snap, _config.signing_key)
    try:
        records = load_records(snap)
    except ValueError:
        records = []

    insight = "No insight available."
    if LATEST_INSIGHT.exists():
        try:
            insight = json.loads(LATEST_INSIGHT.read_text()).get("insight", insight)
        except (json.JSONDecodeError, OSError):
            pass  # keep the default message; the pipeline will overwrite the file

    history = _load_history()
    return {"records": records, "insight": insight,
            "verified": verified, "history": history}


def _load_history(
    max_points: int = 50,
    max_symbols: int = 20,
) -> dict[str, list[float]]:
    """symbol -> chronological list of recent prices, for sparklines.

    The deque limits memory but the entire file is still read sequentially;
    for large histories consider a true tail-read or a dedicated time-series
    store. headroom = max_symbols * max_points so sparklines are not silently
    truncated as the tracked-coins list grows.
    """
    series: dict[str, list[float]] = {}
    if not HISTORY_CSV.exists():
        return series

    from collections import deque
    headroom = max_symbols * max_points
    with HISTORY_CSV.open(newline="") as fh:
        reader = csv.DictReader(fh)
        recent = deque(reader, maxlen=headroom)

    for row in recent:
        try:
            series.setdefault(row["symbol"], []).append(float(row["price_usd"]))
        except (KeyError, ValueError):
            continue
    # Keep only the most recent max_points per symbol.
    return {sym: vals[-max_points:] for sym, vals in series.items()}


def _sparkline(values: list[float]) -> str:
    """Render a tiny unicode sparkline from a price series."""
    if len(values) < 2:
        return ""
    blocks = "▁▂▃▄▅▆▇█"
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1.0
    return "".join(blocks[int((v - lo) / span * (len(blocks) - 1))] for v in values[-24:])


TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Cipher Ledger</title>
<style>
  :root{
    --bg:#0d1117; --panel:#161b22; --line:#21262d;
    --ink:#e6edf3; --muted:#7d8590;
    --up:#2ea043; --down:#f85149; --accent:#d29922; --seal:#58a6ff;
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--ink);
       font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
       line-height:1.5}
  .wrap{max-width:880px;margin:0 auto;padding:2.5rem 1.25rem}
  header{display:flex;align-items:baseline;justify-content:space-between;
         border-bottom:1px solid var(--line);padding-bottom:1rem;margin-bottom:1.5rem;flex-wrap:wrap;gap:.5rem}
  h1{font-size:1.15rem;letter-spacing:.04em;margin:0;font-weight:600}
  h1 .dot{color:var(--accent)}
  .seal{font-size:.72rem;letter-spacing:.06em;padding:.3rem .6rem;border:1px solid var(--line);border-radius:2px}
  .seal.ok{color:var(--seal);border-color:#1f3a5f}
  .seal.bad{color:var(--down);border-color:#5f1f1f}
  .insight{background:var(--panel);border:1px solid var(--line);border-left:3px solid var(--accent);
           padding:1rem 1.15rem;border-radius:3px;margin-bottom:1.75rem;font-size:.95rem}
  .insight .eyebrow{color:var(--accent);font-size:.7rem;letter-spacing:.12em;text-transform:uppercase;display:block;margin-bottom:.4rem}
  table{width:100%;border-collapse:collapse;font-size:.9rem}
  th{text-align:left;color:var(--muted);font-weight:500;font-size:.7rem;
     letter-spacing:.08em;text-transform:uppercase;padding:.5rem .4rem;border-bottom:1px solid var(--line)}
  td{padding:.6rem .4rem;border-bottom:1px solid var(--line)}
  td.num{text-align:right;font-variant-numeric:tabular-nums}
  .sym{font-weight:600}
  .name{color:var(--muted);font-size:.78rem}
  .up{color:var(--up)} .down{color:var(--down)}
  .spark{color:var(--seal);letter-spacing:-1px}
  footer{margin-top:2rem;color:var(--muted);font-size:.72rem;border-top:1px solid var(--line);padding-top:1rem}
</style>
</head>
<body>
  <div class="wrap">
    <header>
      <h1>CIPHER<span class="dot">·</span>LEDGER</h1>
      {% if verified %}
        <span class="seal ok">◆ SIGNATURE VERIFIED</span>
      {% else %}
        <span class="seal bad">◇ UNVERIFIED</span>
      {% endif %}
    </header>

    <div class="insight">
      <span class="eyebrow">AI read</span>
      {{ insight }}
    </div>

    {% if records %}
    <table>
      <thead>
        <tr><th>Asset</th><th class="num">Price</th><th class="num">24h</th><th class="num">Trend</th></tr>
      </thead>
      <tbody>
        {% for r in records %}
        <tr>
          <td><span class="sym">{{ r.symbol }}</span> <span class="name">{{ r.name }}</span></td>
          <td class="num">{{ fmt_price(r.price_usd) }}</td>
          <td class="num {{ 'up' if (r.change_24h_pct or 0) >= 0 else 'down' }}">
            {{ "%+.1f%%"|format(r.change_24h_pct) if r.change_24h_pct is not none else "—" }}
          </td>
          <td class="num spark">{{ sparklines.get(r.symbol, "") }}</td>
        </tr>
        {% endfor %}
      </tbody>
    </table>
    {% else %}
    <p class="name">No data yet — run <code>python pipeline.py</code> to populate.</p>
    {% endif %}

    <footer>
      Records are HMAC-SHA256 signed at write time. The seal above reflects a
      live re-verification of the snapshot on disk.
    </footer>
  </div>
</body>
</html>
"""


@app.route("/")
def index():
    data = _load_latest()
    sparklines = {sym: _sparkline(vals) for sym, vals in data["history"].items()}
    return render_template_string(
        TEMPLATE,
        records=data["records"],
        insight=data["insight"],
        verified=data["verified"],
        sparklines=sparklines,
        fmt_price=_fmt_price,
    )


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
