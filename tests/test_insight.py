from insight import generate_insight, deterministic_summary, _build_prompt

RECORDS = [
    {"id": "bitcoin", "symbol": "BTC", "name": "Bitcoin",
     "price_usd": 65000.0, "change_24h_pct": 5.0},
    {"id": "ethereum", "symbol": "ETH", "name": "Ethereum",
     "price_usd": 3200.0, "change_24h_pct": -2.0},
]


class FakeBlock:
    def __init__(self, text):
        self.type = "text"
        self.text = text


class FakeMessages:
    def __init__(self, text, record_calls):
        self._text = text
        self._record = record_calls

    def create(self, **kwargs):
        self._record.append(kwargs)
        return type("Resp", (), {"content": [FakeBlock(self._text)]})()


class FakeClient:
    def __init__(self, text="AI says: BTC led gains."):
        self.calls = []
        self.messages = FakeMessages(text, self.calls)


class FailingClient:
    class messages:  # noqa: N801
        @staticmethod
        def create(**kwargs):
            raise RuntimeError("api down")


def test_no_key_no_client_uses_fallback():
    out = generate_insight(RECORDS, api_key=None, model="m")
    assert "BTC" in out and "Tracked 2 assets" in out


def test_ai_used_when_client_supplied():
    client = FakeClient("BTC up strongly today.")
    out = generate_insight(RECORDS, api_key="sk-ant-x", model="m", client=client)
    assert out == "BTC up strongly today."
    assert client.calls  # the API was actually invoked


def test_ai_failure_degrades_to_fallback():
    out = generate_insight(
        RECORDS, api_key="sk-ant-x", model="m", client=FailingClient()
    )
    assert "Tracked 2 assets" in out  # fell back, did not raise


def test_empty_records_message():
    assert "No market data" in generate_insight([], api_key=None, model="m")


def test_prompt_includes_symbols_and_guardrail():
    prompt = _build_prompt(RECORDS)
    assert "BTC" in prompt and "ETH" in prompt
    assert "no financial advice" in prompt.lower()


def test_deterministic_summary_marks_top_and_bottom():
    out = deterministic_summary(RECORDS)
    assert "Top mover: BTC" in out
    assert "Weakest: ETH" in out


def test_empty_response_falls_back():
    out = generate_insight(RECORDS, api_key="sk-ant-x", model="m",
                           client=FakeClient(""))
    assert "Tracked 2 assets" in out


def test_fallback_formats_micro_prices():
    recs = [{"symbol": "SHIB", "name": "Shiba", "price_usd": 0.0000088,
             "change_24h_pct": 18.8}]
    out = deterministic_summary(recs)
    assert "$0.00 " not in out  # must NOT collapse to two-decimal zero
    assert "0.0000088" in out
