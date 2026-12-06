"""Tools for BriefAgent — all read-only, idempotent, free public APIs, no keys.

Data sources (all verified reachable from a bare VM on 2026-12-07):
- prices: CoinGecko public API (no key). Binance spot is geo-blocked from
  this VM, so CoinGecko is the primary price source.
- gold: gold-api.com public endpoint (no key).
- funding: Bitget public API v2 (no key). Binance futures is geo-blocked.
- news: Google News RSS (no key). CoinDesk RSS is behind a bot checkpoint
  and CoinDesk/CryptoCompare news APIs now require an API key.

Every tool appends its name to CALL_LOG so the runner can report exactly
which tools the model actually used (and prove it in the demo log).
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from openminion import tool

CALL_LOG: list[str] = []

# CoinGecko demo tier is rate-limited; pace our own calls so a multi-tool
# turn never trips it. (See BUILDING_BLOCKS.md: finding F-1.)
_LAST_COINGECKO_CALL = 0.0
_COINGECKO_MIN_INTERVAL = 1.5

COINGECKO_IDS = {
    "BTC": "bitcoin",
    "ETH": "ethereum",
    "SOL": "solana",
    "XRP": "ripple",
    "ZEC": "zcash",
}

DEFAULT_TIMEOUT = 15

# Directory where approved briefs are stored (memory across days).
BRIEFS_DIR = Path(__file__).resolve().parent.parent / "data" / "briefs"


def _http_get_json(url: str, headers: dict | None = None) -> dict | list:
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "BriefAgent/0.1 (OpenMinion hackathon demo)"})
    with urllib.request.urlopen(req, timeout=DEFAULT_TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _pace_coingecko() -> None:
    global _LAST_COINGECKO_CALL
    now = time.monotonic()
    wait = _COINGECKO_MIN_INTERVAL - (now - _LAST_COINGECKO_CALL)
    if wait > 0:
        time.sleep(wait)
    _LAST_COINGECKO_CALL = time.monotonic()


@tool(min_scope="READ_ONLY", idempotent=True)
def fetch_prices(symbols: str = "BTC,ETH") -> str:
    """Return current USD price, 24h change, 24h high/low and volume for crypto symbols (comma-separated, e.g. 'BTC,ETH,SOL')."""
    CALL_LOG.append("fetch_prices")
    wanted = [s.strip().upper() for s in symbols.split(",") if s.strip()]
    ids = [COINGECKO_IDS[s] for s in wanted if s in COINGECKO_IDS]
    if not ids:
        return json.dumps({"error": f"no supported symbols in {symbols!r}; supported: {sorted(COINGECKO_IDS)}"})
    _pace_coingecko()
    url = (
        "https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd"
        f"&ids={','.join(ids)}&price_change_percentage=24h"
    )
    try:
        data = _http_get_json(url)
    except Exception as exc:  # noqa: BLE001 - surface as tool output, not a crash
        return json.dumps({"error": f"coingecko request failed: {exc}"})
    out = []
    for row in data if isinstance(data, list) else []:
        out.append(
            {
                "symbol": str(row.get("symbol", "")).upper(),
                "price_usd": row.get("current_price"),
                "change_24h_pct": row.get("price_change_percentage_24h"),
                "high_24h": row.get("high_24h"),
                "low_24h": row.get("low_24h"),
                "volume_24h_usd": row.get("total_volume"),
            }
        )
    return json.dumps({"source": "coingecko", "assets": out})


@tool(min_scope="READ_ONLY", idempotent=True)
def fetch_gold() -> str:
    """Return the current spot price of gold (XAU) in USD."""
    CALL_LOG.append("fetch_gold")
    try:
        data = _http_get_json("https://api.gold-api.com/price/XAU")
    except Exception as exc:  # noqa: BLE001
        return json.dumps({"error": f"gold-api request failed: {exc}"})
    if not isinstance(data, dict):
        return json.dumps({"error": f"unexpected gold-api response: {data!r}"})
    return json.dumps(
        {"source": "gold-api.com", "symbol": "XAU", "price_usd": data.get("price"), "updated_at": data.get("updatedAt")}
    )


@tool(min_scope="READ_ONLY", idempotent=True)
def fetch_funding(symbol: str = "BTCUSDT") -> str:
    """Return the current perpetual funding rate for a Bitget USDT-futures symbol (e.g. 'BTCUSDT')."""
    CALL_LOG.append("fetch_funding")
    url = (
        "https://api.bitget.com/api/v2/mix/market/current-fund-rate"
        f"?symbol={urllib.parse.quote(symbol.upper())}&productType=USDT-FUTURES"
    )
    try:
        data = _http_get_json(url)
    except Exception as exc:  # noqa: BLE001
        return json.dumps({"error": f"bitget request failed: {exc}"})
    rows = data.get("data") if isinstance(data, dict) else None
    if not rows:
        return json.dumps({"error": f"unexpected bitget response: {data!r}"})
    row = rows[0]
    return json.dumps(
        {
            "source": "bitget",
            "symbol": row.get("symbol"),
            "funding_rate": row.get("fundingRate"),
            "interval_hours": row.get("fundingRateInterval"),
        }
    )


@tool(min_scope="READ_ONLY", idempotent=True)
def fetch_news(query: str = "bitcoin", limit: int = 5) -> str:
    """Return the latest news headlines for a query (e.g. 'bitcoin', 'gold price', 'ethereum')."""
    CALL_LOG.append("fetch_news")
    limit = max(1, min(int(limit), 10))
    url = (
        "https://news.google.com/rss/search?q="
        f"{urllib.parse.quote(query)}&hl=en-US&gl=US&ceid=US:en"
    )
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "BriefAgent/0.1 (OpenMinion hackathon demo)"})
        with urllib.request.urlopen(req, timeout=DEFAULT_TIMEOUT) as resp:
            raw = resp.read()
    except Exception as exc:  # noqa: BLE001
        return json.dumps({"error": f"google-news request failed: {exc}"})
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        return json.dumps({"error": f"google-news RSS parse failed: {exc}"})
    items = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        pub = (item.findtext("pubDate") or "").strip()
        source_el = item.find("source")
        source = (source_el.text or "").strip() if source_el is not None else ""
        if title:
            items.append({"title": title, "source": source, "published": pub, "link": link})
        if len(items) >= limit:
            break
    return json.dumps({"source": "google-news", "query": query, "items": items})


@tool(min_scope="READ_ONLY", idempotent=True)
def load_yesterday_brief() -> str:
    """Return the most recent previously approved brief (memory across days), or a note that none exists yet."""
    CALL_LOG.append("load_yesterday_brief")
    if not BRIEFS_DIR.exists():
        return json.dumps({"previous_brief": None, "note": "no briefs stored yet"})
    files = sorted(BRIEFS_DIR.glob("*.json"))
    if not files:
        return json.dumps({"previous_brief": None, "note": "no briefs stored yet"})
    latest = files[-1]
    try:
        data = json.loads(latest.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return json.dumps({"previous_brief": None, "note": f"latest brief unreadable ({latest.name}): {exc}"})
    summary = data.get("summary", "")
    assets = [
        f"{a.get('symbol')}: ${a.get('price_usd')} ({a.get('change_24h_pct')}% 24h, {a.get('direction')})"
        for a in data.get("assets", [])
    ]
    return json.dumps(
        {
            "previous_brief": {
                "file": latest.name,
                "date": data.get("date"),
                "summary": summary,
                "assets": assets,
            }
        }
    )
