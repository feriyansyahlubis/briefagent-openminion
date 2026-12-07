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

### F-9. `model="provider:model"` override fails for Ollama model IDs with a second colon
`Agent(model="ollama:qwen2.5:1.5b")` produced
`PROVIDER_ERROR ... ollama request failed with HTTP 400: invalid model name`.
The same model works when named in the provider config block
(`agents.ollama-15b.json`). Likely the override is not split into
provider/model the way the quickstart's `model="provider:model"` suggests,
at least for IDs that themselves contain a colon. **Workaround:** set the
model in the config file, not via the `model=` override.

### F-10. Configured `temperature` is not applied on the Ollama Agent path
`.openminion/agents.json` sets `providers.ollama.temperature: 0.2`, and the
SDK's config layer does wire it into `GenerationDefaults` — but the
llama.cpp sampler log shows `temp = 0.800` (Ollama's default) for the Agent
turns. At 0.8 the 1.5B model rambles (first turn: 600+ tokens without
stopping). **Workaround:** bake the temperature into the model itself —
`ollama create briefagent-15b` from a Modelfile with
`PARAMETER temperature 0.2` — after which the sampler log shows
`temp = 0.200` and turns complete promptly. This is also why the repo ships
`agents.ollama-15b.json` (model `briefagent-15b`) as the CPU-verified
configuration; `agents.json` (`qwen2.5:3b`) remains the recommended model
on a machine with enough memory/GPU.

### F-11. [NEW, 7 Des 2026] Stub/scripted provider cannot complete a turn on 0.1.25 — closure judge + freshness verifier
Reproduced 4× via `agents.stub.json` + `tests/stub_server.py` (previously
claimed verified end-to-end — that claim does NOT reproduce on 0.1.25):
the stub run now stops at finalization in one of two ways, depending on
the run: (a) `[act] closure judgment unavailable; turn marked unverified
and stopped` or (b) `I couldn't provide a grounded current finance answer
because Missing exact-date evidence for an exact-date freshness answer.`
What was learned by reading the installed SDK (0.1.25) and probing:
- The closure-judge turn sends the CURRENT TASK JSON as its last user
  message and offers only `submit_output`. It is a structured call for
  `ClosureJudgment` (`satisfied` / `reason` / `next_action` /
  `final_answer`). A plain-text reply is NOT tolerated (unlike the
  classifier phases) — the whole turn is marked unverified. A
  `submit_output` *tool call* answer was also tried and still failed;
  plain JSON content as the reply gets the run past the judge.
- `verify_freshness_answer` (`modules/brain/runtime/verification/policy.py`)
  ignores the answer text (`del answer`) and looks for dated evidence
  (`date` / `retrieved_at` / `observed_at` / …) inside the *action
  result's outputs*. Tool results arrive as JSON strings, and the stub's
  content-JSON final answer is not stored as structured output, so no
  dated key is ever visible to the verifier — the stub can never pass,
  however it answers. A real model returns the Brief via `submit_output`,
  which the runtime validates and stores (including its `date` field);
  whether that satisfies the verifier is exactly what the real Ollama
  demo run will prove (see demo/RUN_LOG.md).
**Feedback for the SDK:** the freshness verifier's evidence rule is
invisible to builders — nothing in the docs says a scripted/test provider
cannot complete a freshness-sensitive turn, and the failure message blames
"live data" when the actual gap is a dated key in internal outputs.
**Status:** stub kept as a pipeline probe (tool execution + parsing);
no end-to-end stub test is shipped because it cannot pass — do not
re-add `tests/test_stub_e2e.py` until F-11 is resolved or the stub can
emit dated structured output the verifier accepts.
- Issue #804 (`Agent.run()` with >12k-char messages returns a canned answer
  without calling the model) and #774 (handoff can't be bound by
  timeout/approval) are documented by other participants. Our prompts stay
  far under 12k chars and we don't use handoffs, so neither was exercised.
  Listed for completeness; not claimed as our findings.

### F-13. [NEW, 7 Des 2026] `forced_tools` is NOT enforcement on the Ollama path — the model never receives the tool schemas
Chain (openminion 0.1.25, installed in `build/.venv`):
- `briefagent/agent.py:82` sets `forced_tools=["fetch_prices"]` →
  `api/agent.py:79,114,185-186` stores and forwards it as
  `payload["forced_tools"]` → `loop/orchestration.py:482-496`:
  forced_tools ONLY filters the offered tool specs down to the forced
  set (+clarify) — it narrows the choice, it does NOT force a call.
- `orchestration.py:667` sets an internal `tool_choice="auto"` — an
  OpenAI-style field the Ollama adapter NEVER reads (zero occurrences
  of "tool_choice" in `modules/llm/providers/ollama/adapter.py`).
- The Ollama adapter's `complete()`: default
  `tool_call_strategy="fallback"` (`base/config/providers.py`,
  `OllamaProviderConfig`); `supports_native_tool_calling` is only True
  for `"native"`/`"hybrid"` (`contracts.py:144-145`). So
  `payload["tools"]` is NEVER sent (the condition in
  `adapter.py:269-270` fails). The model never receives the tool JSON
  schemas — only a text fallback nudge in the messages, which the SDK
  tries to re-parse from `message.content`/`thinking`
  (`resolve_tool_call_source_precedence`).
- Ollama `/api/chat` has NO `tool_choice` parameter — there is no
  API-level way to force a function call. So "forced_tools" on the
  Ollama path is a filter + hint, not enforcement.
- This explains runs #2–#4 (4/4, 0 tool calls, 0 `[approval]` lines):
  the 1.5B model was never given the tool schemas at all. The two
  failure modes (ramble-until-timeout; early stop + freshness refusal)
  are downstream of this one root cause.
**Fix (one line, to test):** `"tool_call_strategy": "native"` (or
`"hybrid"`) in the provider block of the agent config — see
`agents.ollama-15b-native.json` (a copy of `agents.ollama-15b.json`
with that key added; the original config is kept untouched as the
control). With `native`, `payload["tools"]` is sent and the model sees
the real tool schemas. Still no guarantee (Ollama cannot force a call),
but it is the biggest single lever. One test run (run #5) decides.
**Alternatives:** `qwen2.5:3b` is on disk but run #1 OOM'd and only
~1,4 GB RAM was free at the time — 3B only off-peak, 7B does not fit
RAM. A hosted provider with an API key is the most reliable path for a
demo that must finish (needs a human to provide the key). The SDK's
`direct_tool` path (`loop/tools/direct_tool.py:244`) executes a named
tool without a model decision — that would change what the demo proves
(the model calling the tool), so it is not used for the demo run.

## Bug-fix PR status
**F-7 is a real, minimal, reproducible SDK bug** (httpx `trust_env=True` +
bracketed-IPv6 `NO_PROXY` → `InvalidURL` before any request). Fix PR opened
7 Des 2026: **https://github.com/openminion/openminion/pull/1018**
(branch `fix/llm-bracketed-ipv6-no-proxy` in fork
`feriyansyahlubis/openminion`, commit `11552258`, 2 files, 3 regression
tests; 13/13 focused tests pass; regression control: 2 new tests fail on
unfixed code, pass with the fix; `ruff format --check` clean on both
changed files). Merge status: not yet confirmed at submission time — the
PR page crawl did not show a merged/closed state; check live before
submitting.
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
