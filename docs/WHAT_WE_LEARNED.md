# What We Learned — feedback for the OpenMinion team

From building BriefAgent (one agent, one workflow, two providers, one local
3B model) on `openminion==0.1.25`.

## 1. The happy path is genuinely good
`@tool` + `Agent(tools=[...], forced_tools=[...])` + `output_type=` got a
tool-using, structured-output agent running in under an hour from the
quickstart. `ProviderError`/`TurnTimeoutError` carry enough detail to show
the operator a useful message instead of a traceback. The echo provider is
the right bring-up path — it caught a config mistake before any model call.

## 2. Structured output needs a built-in retry-with-reminder
Small local models (Ollama `qwen2.5:3b`) sometimes emit almost-right JSON
(trailing prose, a wrong enum). Today every app must catch
`AgentOutputValidationError`, dig JSON out of `exc.raw_text`, and re-validate
by hand. A one-retry loop inside the SDK ("your last output failed
validation for these reasons; return only JSON matching this schema") would
turn the most common structured-output failure into a non-event.

## 3. Separate config from runtime state
One `Agent.run()` creates ~13 state directories inside the project
`.openminion/` config dir (see BUILDING_BLOCKS.md F-5). Config and state
should live apart: state under a `state_root` (default e.g.
`~/.local/share/openminion/` or `.openminion-state/`), config stays clean
and committable. Until then, every project needs the gitignore dance we did.

## 4. Keyless demo providers need a quota story
The docs present `custom-openai-compatible` as the way to use "another
compatible endpoint", and keyless endpoints like Pollinations look ideal for
judges — until the per-IP daily cap is already spent by someone else sharing
your egress IP. A note in the providers doc ("keyless endpoints are
per-IP-capped; prefer a local model for reproducible demos") would save
every hackathon entrant the same 30-minute debugging detour.

## 5. Rate-limit pacing belongs in the tool layer, not the model
Free data APIs (CoinGecko) rate-limit; the SDK's documented 300 ms retry is
far below a 60 s free-tier window (reported by other entrants). We paced
client-side. A per-tool `min_interval_seconds` option on `@tool` would be a
small, generally useful addition.

## 6. What we deliberately did NOT build
No multi-agent system, no frontend, no deployment. The docs say "a simple
agent that works reliably can do well" — we took that literally: one agent,
one repeatable daily workflow, a human approval gate, and memory. The
complexity budget went into verification (tests, real runs, findings)
instead of features.
