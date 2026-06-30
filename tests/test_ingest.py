import pytest
import requests

from ingest import fetch_market_data, IngestError


class FakeResp:
    def __init__(self, data, status=200):
        self._data = data
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"status {self.status_code}")

    def json(self):
        return self._data


class FakeSession:
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = 0

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls += 1
        self.last_headers = headers
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def test_fetch_success():
    data = [{"id": "bitcoin", "current_price": 65000}]
    sess = FakeSession([FakeResp(data)])
    out = fetch_market_data(["bitcoin"], session=sess)
    assert out == data
    assert sess.calls == 1


def test_empty_coin_ids_raises():
    with pytest.raises(IngestError):
        fetch_market_data([], session=FakeSession([]))


def test_retries_then_succeeds():
    data = [{"id": "eth", "current_price": 3200}]
    sess = FakeSession([requests.ConnectionError("boom"), FakeResp(data)])
    out = fetch_market_data(["eth"], session=sess, backoff_seconds=0)
    assert out == data
    assert sess.calls == 2


def test_persistent_failure_raises_ingest_error():
    sess = FakeSession([requests.ConnectionError("x")] * 3)
    with pytest.raises(IngestError):
        fetch_market_data(["eth"], session=sess, max_retries=3, backoff_seconds=0)


def test_empty_payload_raises():
    sess = FakeSession([FakeResp([])] * 3)
    with pytest.raises(IngestError):
        fetch_market_data(["eth"], session=sess, max_retries=3, backoff_seconds=0)


def test_api_key_sent_as_header():
    data = [{"id": "bitcoin", "current_price": 65000}]
    sess = FakeSession([FakeResp(data)])
    fetch_market_data(["bitcoin"], api_key="demo-key-123", session=sess)
    assert sess.last_headers == {"x-cg-demo-api-key": "demo-key-123"}


def test_no_api_key_sends_no_header():
    data = [{"id": "bitcoin", "current_price": 65000}]
    sess = FakeSession([FakeResp(data)])
    fetch_market_data(["bitcoin"], session=sess)
    assert sess.last_headers is None
