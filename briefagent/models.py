"""Structured output schema for a BriefAgent brief.

Kept deliberately small: a local 3B model must be able to emit it reliably,
and every number in it must come from a tool call, never from memory.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class AssetBrief(BaseModel):
    """One asset section of the brief."""

    symbol: str = Field(description="Asset ticker, e.g. BTC, ETH, XAU")
    price_usd: float = Field(description="Current price in USD, from fetch_prices/fetch_gold")
    change_24h_pct: float = Field(description="24h price change in percent")
    direction: str = Field(description="One of: bullish, bearish, neutral")
    support_usd: float | None = Field(default=None, description="Nearest support level, if identifiable")
    resistance_usd: float | None = Field(default=None, description="Nearest resistance level, if identifiable")
    catalysts: list[str] = Field(default_factory=list, description="News-driven catalysts, grounded in fetch_news output")
    risks: list[str] = Field(default_factory=list, description="Risks / bearish factors, grounded in tool output")


class Brief(BaseModel):
    """The full daily brief. This is the agent's structured output."""

    date: str = Field(description="Brief date, YYYY-MM-DD")
    assets: list[AssetBrief] = Field(description="One entry per requested asset")
    funding_note: str = Field(default="", description="Perpetual funding-rate read, if fetched (BTC)")
    yesterday_context: str = Field(default="", description="How today's picture differs from yesterday's brief, if one existed")
    summary: str = Field(description="2-4 sentence plain-language summary of the day")
    confidence: float = Field(ge=0.0, le=1.0, description="0-1 confidence in the direction calls")
    sources: list[str] = Field(default_factory=list, description="Data sources actually used, e.g. coingecko, bitget, google-news")
