"""Offline unit tests for Brief schema, memory and rendering."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from briefagent.memory import latest_brief, save_brief
from briefagent.models import AssetBrief, Brief
from briefagent.render import render_markdown


def _brief() -> Brief:
    return Brief(
        date="2026-12-07",
        assets=[
            AssetBrief(
                symbol="BTC",
                price_usd=45967.0,
                change_24h_pct=6.38,
                direction="bullish",
                support_usd=42530.0,
                resistance_usd=47139.0,
                catalysts=["Bitcoin jumps 6% on ETF inflows"],
                risks=["Profit-taking near $47k"],
            )
        ],
        funding_note="BTC funding -0.000014 (neutral/slightly short).",
        yesterday_context="BTC was flat yesterday; today it broke higher.",
        summary="Bitcoin rallied 6.4% to $45,967.",
        confidence=0.7,
        sources=["coingecko", "bitget", "google-news"],
    )


def test_brief_validates():
    b = _brief()
    assert b.assets[0].symbol == "BTC"
    assert b.confidence == 0.7


def test_brief_rejects_bad_confidence():
    data = _brief().model_dump()
    data["confidence"] = 1.5
    with pytest.raises(ValidationError):
        Brief.model_validate(data)


def test_brief_rejects_missing_price():
    with pytest.raises(ValidationError):
        Brief.model_validate({"date": "2026-12-07", "assets": [{"symbol": "BTC"}], "summary": "x"})


def test_save_and_latest_roundtrip(tmp_path):
    b = _brief()
    json_path, md_path = save_brief(b, "BTC", directory=tmp_path)
    assert json_path.exists() and md_path.exists()
    loaded = latest_brief(tmp_path)
    assert loaded["date"] == "2026-12-07"
    assert loaded["assets"][0]["price_usd"] == 45967.0
    assert json.loads(json_path.read_text())["summary"].startswith("Bitcoin rallied")


def test_render_markdown_contains_key_facts():
    md = render_markdown(_brief())
    assert "# Daily Brief — 2026-12-07" in md
    assert "$45,967.00" in md
    assert "+6.38%" in md
    assert "Bitcoin jumps 6% on ETF inflows" in md
    assert "Funding:" in md
    assert "vs yesterday:" in md
