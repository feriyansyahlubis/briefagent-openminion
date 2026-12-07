"""Offline unit tests for BriefAgent runner helpers (no model, no network).

Covers the paths the demo depends on but the live run cannot prove in
isolation: the structured-output salvage fallback (_fallback_parse),
the approval callback allow/deny list, and the one-line run summary.
"""

from __future__ import annotations

import json

from briefagent.agent import _fallback_parse, approval_callback, log_run
from briefagent.models import Brief


def _valid_brief_json() -> str:
    return json.dumps(
        {
            "date": "2026-12-07",
            "assets": [
                {
                    "symbol": "BTC",
                    "price_usd": 45967.0,
                    "change_24h_pct": 6.38,
                    "direction": "bullish",
                    "support_usd": 42530.0,
                    "resistance_usd": 47139.0,
                    "catalysts": ["Bitcoin jumps 6% on ETF inflows"],
                    "risks": ["Profit-taking near $47k"],
                }
            ],
            "funding_note": "",
            "yesterday_context": "",
            "summary": "Bitcoin rallied 6.4% to $45,967.",
            "confidence": 0.7,
            "sources": ["coingecko"],
        }
    )


def test_fallback_parse_salvages_json_with_surrounding_prose():
    # Small local models often wrap the JSON in prose; the fallback must
    # still recover a valid Brief instead of failing the run.
    raw = "Here is the brief you asked for:\n" + _valid_brief_json() + "\nHope that helps."
    brief = _fallback_parse(raw, "BTC")
    assert isinstance(brief, Brief)
    assert brief.assets[0].symbol == "BTC"
    assert brief.assets[0].price_usd == 45967.0
    assert brief.confidence == 0.7


def test_fallback_parse_returns_none_without_json():
    assert _fallback_parse("no json here at all", "BTC") is None
    assert _fallback_parse("", "BTC") is None


def test_fallback_parse_returns_none_for_invalid_brief_json():
    # Well-formed JSON that does not validate as a Brief must not crash
    # the fallback — it returns None and the caller raises BriefRunError.
    raw = json.dumps({"date": "2026-12-07", "assets": [{"symbol": "BTC"}], "summary": "x"})
    assert _fallback_parse(raw, "BTC") is None


def test_approval_callback_allows_known_read_only_tools(capsys):
    for tool_name in ("fetch_prices", "fetch_gold", "fetch_funding", "fetch_news", "load_yesterday_brief"):
        assert approval_callback(tool_name, {}, "id-1") is True
    assert "[approval] fetch_prices" in capsys.readouterr().out


def test_approval_callback_denies_unknown_tools(capsys):
    assert approval_callback("delete_everything", {}, "id-2") is False
    assert approval_callback("send_money", {"to": "0x1234"}, "id-3") is False
    assert "DENY" in capsys.readouterr().out


def test_log_run_contains_key_fields():
    metadata = {
        "date": "2026-12-07",
        "symbols": "BTC",
        "session_id": "briefagent-2026-12-07",
        "run_id": "run-1",
        "tools_used": ["fetch_prices", "fetch_news"],
        "duration_seconds": 42.5,
        "structured_output_fallback": False,
    }
    line = log_run(metadata, _fallback_parse(_valid_brief_json(), "BTC"))
    assert "date=2026-12-07" in line
    assert "symbols=BTC" in line
    assert "tools=fetch_prices,fetch_news" in line
    assert "duration=42.5s" in line
    assert "fallback_structured=False" in line
