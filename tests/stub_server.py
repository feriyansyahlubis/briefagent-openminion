"""Stub OpenAI-compatible server for pipeline verification ONLY (not shipped).

Plays the OpenMinion protocol faithfully:
- submit_output-only turn (structured output / classifier): answer the
  freshness classifier with a valid classification, otherwise fall through
  with plain text so the runtime proceeds to the tools turn.
- tools turn (fetch_prices offered): request the tool via the text-form
  tool-call contract the SDK itself advertises in the system prompt.
- turn carrying a tool result: return the final Brief JSON as content.
- closure-judge turn (last user message starts with "CURRENT TASK"):
  answer with the ClosureJudgment as plain JSON content. A tool-call
  answer was tried and the runtime still reported "closure judgment
  unavailable"; plain JSON content gets the run one step further.

KNOWN LIMIT (see BUILDING_BLOCKS.md F-11): on openminion==0.1.25 the stub
run stops at finalization — the freshness verifier requires dated evidence
inside the action result's outputs, which a scripted stub cannot produce.
The stub therefore proves tool execution + structured-output *parsing*,
not a complete turn. Complete end-to-end evidence is the real-model run
(demo/RUN_LOG.md, Ollama).
"""

from __future__ import annotations

import json
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BRIEF = {
    "date": date.today().isoformat(),
    "assets": [
        {
            "symbol": "BTC",
            "price_usd": 46378.0,
            "change_24h_pct": 8.21,
            "direction": "bullish",
            "support_usd": 42530.0,
            "resistance_usd": 47139.0,
            "catalysts": ["Bitcoin rallies on ETF inflows (stub news)"],
            "risks": ["Profit-taking near $47k"],
        }
    ],
    "funding_note": "stub run — funding not fetched by stub model",
    "yesterday_context": "",
    "summary": "Stub brief: BTC up 8.2% to $46,378 in this pipeline test.",
    "confidence": 0.7,
    "sources": ["coingecko"],
}

FRESHNESS = {
    "intent": "research brief",
    "domain": "finance",
    "time_sensitive": True,
    "needs_live_data": True,
    "needs_sources": True,
    "needs_exact_date": True,
    "answer_mode": "browse_then_answer",
    "reason": "crypto prices change fast",
    "confidence": 0.9,
}

COUNT = {"n": 0}


def _tool_names(payload: dict) -> list[str]:
    names = []
    for t in payload.get("tools") or []:
        fn = t.get("function", {}) if isinstance(t, dict) else {}
        if fn.get("name"):
            names.append(fn["name"])
    return names


def _has_tool_result(payload: dict) -> bool:
    return any(m.get("role") == "tool" for m in payload.get("messages", []))


def _is_freshness(payload: dict) -> bool:
    # Only the classifier turn has a user message asking to classify.
    # (Later turns carry the classifier result in history, so a whole-blob
    # search would misfire on every subsequent turn.)
    for m in payload.get("messages", []):
        if m.get("role") == "user" and isinstance(m.get("content"), str):
            if "Classify freshness" in m["content"]:
                return True
    return False


def _is_closure_judge(payload: dict) -> bool:
    # The closure-judge turn carries the CURRENT TASK JSON as its last user
    # message and offers only submit_output. It expects a ClosureJudgment
    # (satisfied / reason / next_action / final_answer). A plain-text reply
    # here is NOT tolerated: the runtime marks the whole turn "unverified"
    # and stops ("closure judgment unavailable"). See BUILDING_BLOCKS.md
    # F-11. A real model emits the tool call; the stub must do the same.
    users = [m for m in payload.get("messages", []) if m.get("role") == "user"]
    if not users:
        return False
    last = users[-1].get("content")
    return isinstance(last, str) and last.startswith("CURRENT TASK")


CLOSURE = {
    "satisfied": True,
    "reason": "stub: structured brief delivered from live tool results",
    "next_action": "close",
    "final_answer": json.dumps(BRIEF),
}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        body = json.dumps({"object": "list", "data": [{"id": "stub", "object": "model"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        payload = json.loads(self.rfile.read(length) or b"{}")
        COUNT["n"] += 1
        names = _tool_names(payload)
        with open("/tmp/stub-requests.log", "a", encoding="utf-8") as fh:
            fh.write(f"\n===== request #{COUNT['n']} tools={names} tool_result={_has_tool_result(payload)} freshness={_is_freshness(payload)}\n")
            for m in payload.get("messages", []):
                if m.get("role") == "tool":
                    fh.write(f"[tool result] {str(m.get('content'))[:500]}\n")
            # Last user message: identifies internal turns (freshness
            # classifier, closure judge, reflect, ...) the stub must answer.
            users = [m for m in payload.get("messages", []) if m.get("role") == "user"]
            if users:
                fh.write(f"[last user] {str(users[-1].get('content'))[:400]!r}\n")
        if _has_tool_result(payload):
            # Tool ran — deliver the final answer as plain content JSON.
            # NOTE (F-11): a submit_output tool call was also tried here
            # (text tool-call contract); the run still stops later at the
            # freshness verifier, so plain content JSON is kept — the stub
            # is a pipeline probe, not a full provider emulation.
            msg = {"role": "assistant", "content": json.dumps(BRIEF)}
            finish = "stop"
        elif _is_closure_judge(payload):
            # Closure-judge turn: answer with the ClosureJudgment as plain
            # JSON content. (A submit_output tool call was tried first and
            # the runtime still reported "closure judgment unavailable", so
            # the judge's structured-call path parses content, not the tool
            # call. See BUILDING_BLOCKS.md F-11.)
            msg = {"role": "assistant", "content": json.dumps(CLOSURE)}
            finish = "stop"
        elif "fetch_prices" in names:
            # Tools turn: request the tool via the SDK's own text contract.
            msg = {
                "role": "assistant",
                "content": json.dumps({"tool_calls": [{"name": "fetch_prices", "arguments": {"symbols": "BTC"}}]}),
            }
            finish = "stop"
        elif _is_freshness(payload):
            msg = {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call_stub_fresh",
                        "type": "function",
                        "function": {"name": "submit_output", "arguments": json.dumps(FRESHNESS)},
                    }
                ],
            }
            finish = "tool_calls"
        else:
            # submit_output-only main turn: fall through to the tools turn.
            msg = {"role": "assistant", "content": "I need to fetch live prices first."}
            finish = "stop"
        body = json.dumps(
            {
                "id": "stub-1",
                "object": "chat.completion",
                "created": 0,
                "model": "stub",
                "choices": [{"index": 0, "message": msg, "finish_reason": finish}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20},
            }
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 8765), Handler)
    print("stub OpenAI server on http://127.0.0.1:8765", flush=True)
    server.serve_forever()
