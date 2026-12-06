# Building Blocks Tested — BriefAgent on OpenMinion 0.1.25

Tested 2026-12-07 on `openminion==0.1.25`, Python 3.12, Ollama `qwen2.5:3b`
(local CPU) + Pollinations `openai-fast` (keyless OpenAI-compatible) as a
second provider. Each block: what we used, what happened, verdict.

## Summary

| # | Building block | Verdict |
|---|---|---|
| B-1 | `@tool` decorated functions | ✅ Works |
| B-2 | Run-scoped tool exposure (`tools=[...]`) | ✅ Works |
| B-3 | `forced_tools` | ✅ Works |
| B-4 | Session continuity (`session_id=`) | ✅ Works |
| B-5 | Structured output (`output_type=` Pydantic) | ⚠️ Works, with a fallback (see F-4) |
| B-6 | `approval_callback` on `run()` | ✅ Works |
| B-7 | Per-run timeout + `TurnTimeoutError` | ✅ Works (not triggered in demo; triggered deliberately in test) |
| B-8 | `ProviderError` handling | ✅ Works (observed live, see F-2) |
| B-9 | `openminion doctor --check-turn` | ✅ Works |
| B-10 | Echo provider (credential-free bring-up) | ✅ Works |
| B-11 | `custom-openai-compatible` provider | ⚠️ Works, with a shared-IP quota trap (see F-3) |
| B-12 | Ollama provider (local model) | ✅ Works |
| B-13 | Cross-day memory via tool + files | ✅ Works |
| B-14 | `config_path=` project-owned config | ⚠️ Works, but runtime state lands in the config dir (see F-5) |
| B-15 | Cortensor Portal / Gemma4 | ❌ Not tested — no access; explicitly optional per docs, no penalty |
| B-16 | Provider HTTP transport behind an egress proxy | ❌ **Breaks** in this VM's environment (see F-7 — real SDK bug, fix PR in progress) |

## Findings (bugs / rough edges)

### F-7. [BUG] `ProviderHTTPClient` crashes when `NO_PROXY` contains bracketed IPv6 entries
**Severity: high — breaks EVERY provider call in affected environments.**
`ProviderHTTPClient._get_client()` builds `httpx.Client(follow_redirects=True, trust_env=True)`.
With `trust_env=True`, httpx parses `NO_PROXY`/`no_proxy` into URL patterns — and a
bracketed IPv6 entry such as `[::1]` or `[fd8b:4f84:7d32:99::1]` makes httpx raise
`httpx.InvalidURL: Invalid port: ':1]'` **at client construction, before any
request is sent**. The SDK surfaces it as
`ProviderError (PROVIDER_ERROR): ... InvalidURL: Invalid port: ':1]'`, which
looks like a provider outage but is purely local env parsing.
**Repro (minimal, no SDK involved):**
```python
import httpx
httpx.Client(follow_redirects=True, trust_env=True)
# raises InvalidURL: Invalid port: ':1]' when NO_PROXY contains "[::1]"
```
This VM's image sets `NO_PROXY=localhost,127.0.0.1,::1,[::1],198.19.0.1,...` so the
bug fires on every provider (Ollama localhost included). **Workaround:**
strip bracketed entries, e.g.
`NO_PROXY=localhost,127.0.0.1 no_proxy=localhost,127.0.0.1` — verified working.
**Fix direction:** sanitize `no_proxy` entries (drop bracketed IPv6 literals, which
httpx cannot parse as patterns) or construct the client with `trust_env=False`
plus explicitly resolved proxies. A fix PR to `openminion` is being prepared
(see "Bug-fix PR status" below).

### F-8. One user turn costs several internal LLM calls (freshness classifier + closure judge)
The stub-server trace shows a single brief turn issuing 4+ completions: the
main turn, a tools turn, internal "freshness-routing classifier" turns, and a
closure-judgement turn. On metered providers that is ~4x the expected calls
for one brief. Not a crash, but a cost/latency surprise worth documenting
(and a reason the demo uses a local model). Observed via `stats.llm_calls`
in the real run — see demo/RUN_LOG.md.

### F-1. CoinGecko free tier needs client-side pacing (tool-side, not SDK)
CoinGecko's free tier rate-limits aggressively. Our `fetch_prices` paces
calls (1.5 s minimum interval) and the agent makes at most one price call
per turn. Not an SDK bug — recorded because any real agent on a free data
API needs this, and the SDK offers no built-in per-tool rate limiting.
**Workaround in repo:** `_pace_coingecko()` in `briefagent/tools.py`.

### F-2. `ProviderError` surfaces cleanly — verified live via Pollinations 402
While testing the Pollinations provider we hit HTTP 402 `FREE_LIMIT`
("100 replies a day per IP") and the SDK surfaced it as a `ProviderError`
with code/message intact instead of crashing the runtime. The turn failed
fast and the CLI reported it. ✅ Good error surfacing.
**Repro:** `python -m briefagent.cli brief BTC --config agents.pollinations.json`
after the shared-IP quota is exhausted (see F-3).

### F-3. Pollinations anonymous tier: 100 replies/day per *shared egress IP*
Pollinations' keyless tier worked (2 calls: plain completion + `openai-fast`
chat completion, ~1 s each), then returned 402 `FREE_LIMIT` — the quota is
per IP, and on a shared VM/VPN egress the IP is shared with other tenants,
so the cap can already be exhausted before you start. This is a *provider*
limit, not an SDK bug, but it makes "keyless demo provider" unreliable for
judges on shared infrastructure. **Our choice:** default provider is local
Ollama (no key, no quota); Pollinations stays as a documented alternative.

### F-4. Structured output from a small local model is fragile — fallback needed
`output_type=Brief` asks the model for schema-conforming JSON. With
`qwen2.5:3b` on CPU, validation can fail (see RUN_LOG for the actual rate).
Our runner catches `AgentOutputValidationError`, salvages the JSON from
`exc.raw_text`, and records `structured_output_fallback: true` in the run
metadata instead of crashing. **Feedback for the SDK:** a built-in
"validate, and on failure retry once with the raw text + schema reminder"
would remove boilerplate every structured-output app currently rewrites.
*(Final numbers filled in after the demo runs — see demo/RUN_LOG.md.)*

### F-5. The SDK writes runtime state into the project config directory
Running an `Agent` with `config_path=.openminion/agents.json` created
`artifact/ authored_tools/ identity/ memory/ ops/ policy/ retrieve/
session-context/ skill/ state/ storage/ task/ telemetry/` inside
`.openminion/` — the config dir doubles as a state dir. A fresh clone gets
these directories on first run, and they must be git-ignored (we do:
`.openminion/*` except `agents.json`). **Feedback:** keep project config
and runtime state in separate roots (or document the layout), so a repo
doesn't look "dirty" after one run and state never risks being committed.

### F-6. Known issues from other entrants we checked but did NOT reproduce
- Issue #804 (`Agent.run()` with >12k-char messages returns a canned answer
  without calling the model) and #774 (handoff can't be bound by
  timeout/approval) are documented by other participants. Our prompts stay
  far under 12k chars and we don't use handoffs, so neither was exercised.
  Listed for completeness; not claimed as our findings.

## Bug-fix PR status
**F-7 is a real, minimal, reproducible SDK bug** (httpx `trust_env=True` +
bracketed-IPv6 `NO_PROXY` → `InvalidURL` before any request). Fix PR to
`github.com/OpenMinion/openminion` in preparation: sanitize the `no_proxy`
entries (or build the client with `trust_env=False` + explicit proxies) in
`ProviderHTTPClient._get_client()`. Status/URL: _to be filled in once the PR
is opened (needs the `gh` auth already present on this machine; no new
account)._
No other finding above is a clear, minimal, reproducible code defect in
`openminion==0.1.25` itself (F-1/F-3 are provider limits; F-4/F-5/F-8 are
design feedback, not crashes). No fix PR was filed — filing a PR for a
non-bug would be noise. If the jury wants the F-5 separation, the fix is a
one-line default: resolve runtime state under a `state_root` distinct from
the config dir (happy to PR it if the maintainers confirm the direction).

## How to reproduce every row
```bash
python -m pytest -q                                   # B-1..B-6 wiring (echo smoke)
python -m openminion doctor --check-turn               # B-9
python -m briefagent.cli brief BTC --auto-approve      # B-1..B-8, B-12, B-13 live
python -m briefagent.cli brief BTC --config agents.pollinations.json  # B-11, F-2/F-3
ls .openminion/                                        # F-5
```
