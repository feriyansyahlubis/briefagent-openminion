"""BriefAgent runner: wires the OpenMinion Agent, tools, approval callback,
per-run timeout and structured-output fallback together.

Building blocks exercised here (see BUILDING_BLOCKS.md for the test log):
- @tool decorated functions, run-scoped exposure (tools=[...])
- forced_tools for the first tool call, so the demo exercises real tools
- session_id continuity (one session per day: briefagent-YYYY-MM-DD)
- output_type=Brief structured output + AgentOutputValidationError fallback
- approval_callback: READ_ONLY tools auto-approved, anything else denied
- timeout_seconds + TurnTimeoutError / ProviderError handling
- load_yesterday_brief() as cross-day memory
"""

from __future__ import annotations

import logging
import re
import time

from openminion import (
    Agent,
    AgentOutputValidationError,
    ProviderError,
    TurnTimeoutError,
)

from .memory import today_str
from .models import Brief
from .tools import (
    CALL_LOG,
    fetch_funding,
    fetch_gold,
    fetch_news,
    fetch_prices,
    load_yesterday_brief,
)

logger = logging.getLogger("briefagent")

INSTRUCTIONS = """You are BriefAgent, a daily research-brief writer for crypto and gold.
Work in this order:
1. Call fetch_prices for the requested symbols.
2. If XAU is requested, call fetch_gold. If BTC is requested, call fetch_funding for BTCUSDT.
3. Call fetch_news once per requested asset (query: the asset name).
4. Call load_yesterday_brief once, to compare with yesterday.
5. Write the brief as the structured output: one entry per asset, direction
   bullish/bearish/neutral, support = 24h low and resistance = 24h high
   (use exactly the tool values, do not invent other levels), catalysts and
   risks copied from the news headlines you actually received, a 2-4 sentence
   summary, and the sources you used. Every price and percentage must come
   from a tool result. If a tool returned an error, say so in the summary
   and set confidence below 0.5. Never invent a price, a headline, or a
   funding rate."""

ALL_TOOLS = [fetch_prices, fetch_gold, fetch_funding, fetch_news, load_yesterday_brief]


def approval_callback(tool_name: str, args: dict, approval_id: str) -> bool:
    """SDK approval hook: approve only our known read-only tools.

    All BriefAgent tools are READ_ONLY + idempotent, so approval here is a
    logged formality that proves the callback path works. Anything unknown
    is denied — the agent must never be able to trigger an unexpected action.
    """
    allowed = tool_name in {"fetch_prices", "fetch_gold", "fetch_funding", "fetch_news", "load_yesterday_brief"}
    logger.info("approval request %s: tool=%s args=%s -> %s", approval_id, tool_name, args, "allow" if allowed else "DENY")
    print(f"[approval] {tool_name} {args} -> {'allow' if allowed else 'DENY'} (id {approval_id})")
    return allowed


class BriefRunError(RuntimeError):
    """Raised when a brief run fails at the provider / runtime level."""


def build_agent(symbols: str, *, config_path: str | None, model: str | None, session_id: str | None = None) -> Agent:
    """Construct the Agent. `model` is 'provider:model', e.g. 'ollama:qwen2.5:3b'."""
    session_id = session_id or f"briefagent-{today_str()}"
    agent = Agent(
        instructions=INSTRUCTIONS,
        output_type=Brief,
        tools=ALL_TOOLS,
        forced_tools=["fetch_prices"],
        session_id=session_id,
        config_path=config_path,
        model=model,
    )
    return agent


_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


def _fallback_parse(raw_text: str, symbols: str) -> Brief | None:
    """Try to salvage a Brief from raw model text after a validation failure."""
    if not raw_text:
        return None
    match = _JSON_RE.search(raw_text)
    if not match:
        return None
    try:
        return Brief.model_validate_json(match.group(0))
    except Exception:  # noqa: BLE001 - fallback is best-effort
        return None


def run_brief(
    symbols: str,
    *,
    config_path: str | None,
    model: str | None,
    timeout_seconds: float = 300,
) -> tuple[Brief, dict]:
    """Run one brief end-to-end. Returns (brief, run_metadata).

    Raises BriefRunError on provider/timeout failure. If structured output
    validation fails, falls back to parsing the raw text (and records that
    the fallback was used in the metadata).
    """
    symbols = symbols.upper()
    today = today_str()
    session_id = f"briefagent-{today}"
    message = (
        f"Write today's daily brief for {symbols}. Today is {today}. "
        "Use the tools, then return the structured brief."
    )
    CALL_LOG.clear()
    started = time.monotonic()
    structured_fallback = False
    raw_text = ""
    result = None
    with build_agent(symbols, config_path=config_path, model=model, session_id=session_id) as agent:
        try:
            result = agent.run(
                message,
                timeout_seconds=timeout_seconds,
                approval_callback=approval_callback,
            )
        except AgentOutputValidationError as exc:
            # Structured output failed validation: salvage from raw text.
            raw_text = exc.raw_text or ""
            brief = _fallback_parse(raw_text, symbols)
            if brief is None:
                raise BriefRunError(
                    "structured output failed validation and raw text could not be "
                    f"parsed as a Brief. Raw text (first 500 chars): {raw_text[:500]!r}"
                ) from exc
            structured_fallback = True
            brief.date = today
            metadata = {
                "date": today,
                "symbols": symbols,
                "session_id": session_id,
                "run_id": None,
                "thread_id": None,
                "run_state": "output_validation_fallback",
                "stats": {},
                "tools_used": list(dict.fromkeys(CALL_LOG)),
                "duration_seconds": round(time.monotonic() - started, 1),
                "structured_output_fallback": True,
                "raw_text_preview": raw_text[:500],
            }
            return brief, metadata
        except TurnTimeoutError as exc:
            raise BriefRunError(f"turn timed out after {timeout_seconds}s: {exc}") from exc
        except ProviderError as exc:
            raise BriefRunError(f"provider failed ({exc.code}): {exc.message}") from exc
        raw_text = result.text or ""
        brief = result.output
        if brief is None:
            brief = _fallback_parse(raw_text, symbols)
            structured_fallback = brief is not None
        if brief is None:
            raise BriefRunError(
                "model returned no structured brief and raw text could not be parsed as a Brief. "
                f"Raw text (first 500 chars): {raw_text[:500]!r}"
            )
        # The model sometimes omits the date; enforce it — the brief is today's.
        brief.date = today
        metadata = {
            "date": today,
            "symbols": symbols,
            "session_id": result.session_id,
            "run_id": result.run_id,
            "thread_id": result.thread_id,
            "run_state": result.run_state,
            "stats": result.stats,
            "tools_used": list(dict.fromkeys(CALL_LOG)),
            "duration_seconds": round(time.monotonic() - started, 1),
            "structured_output_fallback": structured_fallback,
            "raw_text_preview": raw_text[:500],
        }
        return brief, metadata


def log_run(metadata: dict, brief: Brief) -> str:
    """One-line human-readable run summary for the demo log."""
    return (
        f"brief date={metadata['date']} symbols={metadata['symbols']} "
        f"tools={','.join(metadata['tools_used'])} "
        f"duration={metadata['duration_seconds']}s "
        f"session={metadata['session_id']} run={metadata['run_id']} "
        f"fallback_structured={metadata['structured_output_fallback']}"
    )


__all__ = [
    "Brief",
    "BriefRunError",
    "AgentOutputValidationError",
    "ProviderError",
    "TurnTimeoutError",
    "build_agent",
    "run_brief",
    "approval_callback",
    "log_run",
]
