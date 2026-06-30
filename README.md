# Cipher Ledger — AI Signal Pipeline

Pulls live market data, signs it for tamper-evidence, has Claude explain what
moved, and serves the result to a dashboard plus an optional Telegram push — on
a schedule. A small, reliable automation that replaces manual "check prices,
copy into a sheet, write a summary" work.

> Built by **Jared Jowett** — Python automation, data pipelines & secure integration.

---

## What it does

```
 CoinGecko API ─► ingest ─► transform ─► store (signed) ─► insight (AI) ─┐
                                                                         ├─► dashboard
                                                                         └─► Telegram
```

1. **Ingest** — fetches current market data over HTTP, with retry/backoff.
2. **Transform** — cleans and normalizes into typed records (pandas).
3. **Store** — writes each run as an **HMAC-SHA256 signed snapshot**, plus a
   rolling history CSV. Any later tampering is detectable.
4. **Insight** — sends the numbers to Claude for a short plain-English read of
   what moved and why it matters. Falls back to a deterministic summary if no
   API key is configured, so the pipeline always produces output.
5. **Deliver** — a clean web dashboard and an optional Telegram message.

The whole thing runs from one command and is built to be scheduled with cron.

![Dashboard](sample_output/dashboard.png)

---

## Why it's built this way

- **Reliability is the point.** This replaces manual work, so a pipeline that
  breaks quietly is worse than no pipeline. Every stage is tested; every
  external service (HTTP, Claude, Telegram) is mocked so the suite runs offline
  and fast.
- **Graceful degradation.** No Anthropic key? You get the deterministic
  summary. No Telegram config? Notification is skipped, not failed. A stage
  going dark never takes down the run.
- **Integrity you can see.** Stored records are signed; the dashboard
  re-verifies the signature live and shows a seal. Tamper with a stored file
  and the seal flips to UNVERIFIED.

---

## Quick start

```bash
# 1. install
pip install -r requirements.txt

# 2. configure (copy and edit — never commit your .env)
cp .env.example .env
#   - add ANTHROPIC_API_KEY for live AI (optional; omit for fallback mode)
#   - add COINGECKO_API_KEY (optional but recommended; keyless requests are
#     rate-limited and can return HTTP 403). Free demo key from coingecko.com.
#   - set PIPELINE_SIGNING_KEY to a persistent random value
#     python -c "import secrets; print(secrets.token_hex(32))"

# 3. run the pipeline once
python pipeline.py                 # full run
python pipeline.py --no-ai         # skip live AI, use the fallback summary
python pipeline.py --no-notify     # skip Telegram

# 4. view the dashboard
python dashboard.py                # http://127.0.0.1:5000
```

Schedule it (example: every 6 hours) with cron:

```cron
0 */6 * * * cd /path/to/cipher-ledger && /usr/bin/python3 pipeline.py >> run.log 2>&1
```

---

## Running live — what each key gets you

The pipeline is built to run with **zero keys** and still produce complete
output. Keys are upgrades, not requirements:

| Key | Required? | Without it | With it |
|-----|-----------|-----------|---------|
| `COINGECKO_API_KEY` | Recommended | Works, but the keyless public endpoint is rate-limited and may return HTTP 403 | Reliable fetches; safe for scheduled cron runs |
| `ANTHROPIC_API_KEY` | Optional | Deterministic number-based summary (top/worst movers) | Live AI-written plain-English market read |
| `PIPELINE_SIGNING_KEY` | For persistence | Ephemeral per-process key; dashboard can't verify earlier runs | Snapshots stay verifiable across runs |

**Minimum for a clean live demo:** just the free CoinGecko *Demo* key (no card,
no payment). Add an Anthropic key only if you want the AI summary instead of the
deterministic one — set a spend limit on it in the console as a backstop.

---

## Security & credentials

Handling other people's keys correctly is part of the job, so this repo treats
it as a first-class concern:

- **Secrets live in `.env`, which is gitignored.** A committed `.env.example`
  documents what's needed without exposing anything.
- **The Anthropic key is read from the environment by the SDK** — never
  hardcoded, never passed through application code.
- **Stored records are HMAC-SHA256 signed.** `verify_snapshot()` recomputes the
  signature with a constant-time comparison; the dashboard surfaces the result.
- **Set a spend limit** on your Anthropic key in the console as a hard backstop.

> Note: `PIPELINE_SIGNING_KEY` must be a persistent value (in `.env`) for the
> dashboard to verify snapshots the pipeline wrote in an earlier run. Without
> it, an ephemeral key is generated per process and cross-process verification
> won't match — by design, and warned about at startup.

---

## Tests

```bash
pip install pytest
python -m pytest
```

**53 tests**, all offline. They cover: HTTP retry/backoff and ingest failure
modes; pandas cleaning, type coercion, and bad-row handling; the optional
CoinGecko API key header; signing round-trip and **tamper detection**; the AI stage with a mocked client and its graceful
fallback; Telegram message building and send gating; config loading and the
startup guard; and a full end-to-end orchestration run with every external
mocked.

---

## Project layout

```
cipher-ledger/
├── config.py        # env loading, startup guard
├── formatting.py    # shared price/percent display helpers
├── ingest.py        # API fetch with retry/backoff
├── transform.py     # pandas cleaning -> normalized records
├── store.py         # HMAC-signed snapshots + history CSV
├── insight.py       # Claude insight, deterministic fallback
├── notify.py        # Telegram push (optional)
├── dashboard.py     # Flask dashboard with live integrity seal
├── pipeline.py      # orchestrator (cron entry point)
├── conftest.py      # makes tests importable from anywhere
└── tests/           # 53 offline tests
```

---

## License

MIT — free to use and adapt.
