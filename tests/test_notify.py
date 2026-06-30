from notify import build_message, send_telegram

RECORDS = [
    {"symbol": "BTC", "name": "Bitcoin", "price_usd": 65000.0, "change_24h_pct": 5.0},
    {"symbol": "ETH", "name": "Ethereum", "price_usd": 3200.0, "change_24h_pct": -2.0},
]


class FakeResp:
    def __init__(self, status=200):
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests
            raise requests.HTTPError("bad")


class FakeSession:
    def __init__(self, resp=None, raise_exc=None):
        self._resp = resp or FakeResp()
        self._raise = raise_exc
        self.posted = None

    def post(self, url, json=None, timeout=None):
        self.posted = {"url": url, "json": json}
        if self._raise:
            raise self._raise
        return self._resp


def test_message_includes_insight_and_movers():
    msg = build_message("Big day for BTC.", RECORDS)
    assert "Big day for BTC." in msg
    assert "BTC" in msg and "ETH" in msg
    assert "+5.0%" in msg and "-2.0%" in msg


def test_send_skipped_without_config():
    sess = FakeSession()
    sent = send_telegram("x", RECORDS, bot_token=None, chat_id=None, session=sess)
    assert sent is False
    assert sess.posted is None  # no network call attempted


def test_send_success():
    sess = FakeSession()
    sent = send_telegram("x", RECORDS, bot_token="bot1", chat_id="42", session=sess)
    assert sent is True
    assert sess.posted["json"]["chat_id"] == "42"
    assert "bot1" in sess.posted["url"]


def test_send_failure_returns_false_not_raises():
    import requests
    sess = FakeSession(raise_exc=requests.ConnectionError("down"))
    sent = send_telegram("x", RECORDS, bot_token="bot1", chat_id="42", session=sess)
    assert sent is False  # swallowed, pipeline unaffected


def test_message_handles_missing_change():
    recs = [{"symbol": "X", "name": "X", "price_usd": 1.0, "change_24h_pct": None}]
    msg = build_message("note", recs)
    assert "note" in msg  # does not crash on None change


def test_price_formatting_handles_micro_prices():
    from notify import _fmt_price
    assert _fmt_price(65000.0) == "$65,000.00"
    assert _fmt_price(0.5) == "$0.5000"
    assert _fmt_price(0.000008).startswith("$0.000008")
    assert _fmt_price(0) == "$0"


def test_message_sent_as_plain_text_no_parse_mode():
    sess = FakeSession()
    send_telegram("insight with *unbalanced markdown_ and [brackets",
                  RECORDS, bot_token="b", chat_id="c", session=sess)
    # No parse_mode key -> Telegram won't try to parse markup -> can't 400 on it
    assert "parse_mode" not in sess.posted["json"]


def test_message_survives_markdown_chars_in_insight():
    # Unbalanced markdown in AI prose must not raise or be mangled
    msg = build_message("BTC up *strongly* with _momentum [today", RECORDS)
    assert "strongly" in msg  # passed through as literal text
