"""Offline unit tests for BriefAgent tools (HTTP mocked — no network)."""

from __future__ import annotations

import json
from unittest import mock

import pytest

from briefagent import tools


class FakeResp:
    def __init__(self, payload: bytes):
        self._payload = payload

    def read(self):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _mock_urlopen(payload: bytes):
    return mock.patch("briefagent.tools.urllib.request.urlopen", return_value=FakeResp(payload))


def test_fetch_prices_parses_coingecko():
    payload = json.dumps(
        [
            {
                "symbol": "btc",
                "current_price": 45967,
                "price_change_percentage_24h": 6.38,
                "high_24h": 47139,
                "low_24h": 42530,
                "total_volume": 46757797933,
            }
        ]
    ).encode()
    with _mock_urlopen(payload):
        out = json.loads(tools.fetch_prices("BTC"))
    assert out["source"] == "coingecko"
    assert out["assets"][0]["symbol"] == "BTC"
    assert out["assets"][0]["price_usd"] == 45967
    assert out["assets"][0]["change_24h_pct"] == 6.38
    assert "fetch_prices" in tools.CALL_LOG


def test_fetch_prices_rejects_unknown_symbol():
    out = json.loads(tools.fetch_prices("DOGECOIN-XYZ"))
    assert "error" in out


def test_fetch_gold_parses_gold_api():
    payload = json.dumps({"price": 3795.15, "updatedAt": "2026-12-06T19:28:49Z"}).encode()
    with _mock_urlopen(payload):
        out = json.loads(tools.fetch_gold())
    assert out["symbol"] == "XAU"
    assert out["price_usd"] == 3795.15


def test_fetch_funding_parses_bitget():
    payload = json.dumps(
        {"code": "00000", "data": [{"symbol": "BTCUSDT", "fundingRate": "-0.000014", "fundingRateInterval": "8"}]}
    ).encode()
    with _mock_urlopen(payload):
        out = json.loads(tools.fetch_funding("BTCUSDT"))
    assert out["funding_rate"] == "-0.000014"


def test_fetch_news_parses_rss():
    rss = b"""<?xml version="1.0"?><rss version="2.0"><channel>
    <item><title>Bitcoin jumps 6%</title><link>https://example.com/a</link>
    <pubDate>Sun, 06 Dec 2026 19:00:00 GMT</pubDate><source>Example</source></item>
    <item><title>Gold steady</title><link>https://example.com/b</link>
    <pubDate>Sun, 06 Dec 2026 18:00:00 GMT</pubDate><source>Example</source></item>
    </channel></rss>"""
    with _mock_urlopen(rss):
        out = json.loads(tools.fetch_news("bitcoin", limit=5))
    assert out["source"] == "google-news"
    assert len(out["items"]) == 2
    assert out["items"][0]["title"] == "Bitcoin jumps 6%"


def test_fetch_prices_surfaces_http_error():
    with mock.patch("briefagent.tools.urllib.request.urlopen", side_effect=RuntimeError("boom")):
        out = json.loads(tools.fetch_prices("BTC"))
    assert "error" in out


def test_load_yesterday_brief_empty(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "BRIEFS_DIR", tmp_path)
    out = json.loads(tools.load_yesterday_brief())
    assert out["previous_brief"] is None


def test_load_yesterday_brief_reads_latest(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "BRIEFS_DIR", tmp_path)
    (tmp_path / "2026-12-06_BTC.json").write_text(
        json.dumps(
            {
                "date": "2026-12-06",
                "summary": "BTC flat.",
                "assets": [{"symbol": "BTC", "price_usd": 43000, "change_24h_pct": 0.5, "direction": "neutral"}],
            }
        )
    )
    out = json.loads(tools.load_yesterday_brief())
    assert out["previous_brief"]["date"] == "2026-12-06"
    assert "BTC" in out["previous_brief"]["assets"][0]
