# BriefAgent — a daily crypto/XAU research brief agent on OpenMinion 0.1

BriefAgent is a small, working agent built for **Cortensor Hackathon #5** with the
**OpenMinion 0.1 Python SDK** (`openminion==0.1.25`). One command produces one
daily research brief: live prices + gold + funding + news → a structured brief
(Pydantic) → a **human approval gate** → the approved brief is saved, so
tomorrow's brief can build on today's (cross-day memory).

```
$ python -m briefagent.cli brief BTC
$ python -m briefagent.cli brief BTC,ETH
$ python -m briefagent.cli brief XAU
```

> **Prize honesty note.** This hackathon pays out in **$COR** (Cortensor token),
> ~$0.001 per token, very low liquidity (24h volume ~$20–$1,300 in early Dec 2026),
> 50% of any award locked in staking for 1 month, and awards are discretionary.
> A nominal $500 first prize is ~500,000 $COR whose real cash value is likely
> far below $500. We entered for the builder credential and the feedback work,
> not for the cash value.

## What it does

| Step | How |
|---|---|
| Fetch | `fetch_prices` (CoinGecko), `fetch_gold` (gold-api.com), `fetch_funding` (Bitget), `fetch_news` (Google News RSS), `load_yesterday_brief` (local memory) — all free public APIs, no keys |
| Reason | OpenMinion `Agent` with `output_type=Brief` (Pydantic structured output), `forced_tools=["fetch_prices"]`, per-run `timeout_seconds`, session `briefagent-YYYY-MM-DD` |
| Approve | The CLI prints the draft and asks **"Publish this brief? [y/N]"**. Nothing is written until a human says yes. `--auto-approve` exists only for scheduled/non-interactive runs and logs that it skipped the prompt. The SDK `approval_callback` path is also exercised: read-only tools are approved, anything unknown is denied. |
| Remember | Approved briefs land in `data/briefs/<date>_<symbols>.json` (+ `.md`). The next day's agent reads the newest one via `load_yesterday_brief`. |

## Example output

```markdown
# Daily Brief — 2026-12-07

Bitcoin rallied 6.4% to $45,967 on strong ETF inflows...

## BTC — $45,967.00 (+6.38% 24h)

- **Direction:** bullish
- **Support:** $42,530.00
- **Resistance:** $47,139.00
- **Catalysts:**
  - Bitcoin jumps 6% on ETF inflows
- **Risks:**
  - Profit-taking near $47k

**Funding:** BTC funding -0.000014 (neutral/slightly short).

**vs yesterday:** BTC was flat yesterday; today it broke higher.

_Confidence: 0.70 · Sources: coingecko, bitget, google-news_
```

(Real run output: see [`demo/RUN_LOG.md`](demo/RUN_LOG.md).)

## Quickstart

```bash
python3.11 -m venv .venv && source .venv/bin/activate
python -m pip install -r requirements.txt

# 1. Local model (default, no key needed): install Ollama, then:
ollama pull qwen2.5:3b
ollama serve   # in another terminal, if the service is not already running

# 2. Check the wiring (echo provider — no model call):
python -m pytest tests/test_echo_smoke.py -q
python -m openminion doctor --check-turn

# 3. Run a real brief (interactive approval gate):
python -m briefagent.cli brief BTC
```

### Other providers

The agent code is provider-independent; only `.openminion/agents.json` changes.
- **Pollinations (keyless, OpenAI-compatible):**
  `python -m briefagent.cli brief BTC --config agents.pollinations.json`
  with `POLLINATIONS_API_KEY=anonymous` in the environment. Note: the free
  anonymous tier is capped at 100 replies/day **per shared egress IP** — on a
  shared VM that cap can already be exhausted by other tenants. We hit exactly
  that during development (HTTP 402 `FREE_LIMIT`). Prefer Ollama for demos.
- **Any keyed provider** (OpenRouter, OpenAI, Z.ai, DeepSeek, …): point the
  `openai`/`openrouter`/… block in a copy of `agents.json` at it and export the
  key env var. Keys live in env vars, never in the repo (see `.env.example`).

## Known environment quirks

- **Bracketed IPv6 in `NO_PROXY` breaks every provider call.** OpenMinion's
  HTTP client builds `httpx.Client(trust_env=True)`, and httpx raises
  `InvalidURL: Invalid port: ':1]'` when `NO_PROXY` contains entries like
  `[::1]`. Workaround: `NO_PROXY=localhost,127.0.0.1 no_proxy=localhost,127.0.0.1`
  (strip the bracketed entries). We reported this as a real SDK bug with a
  fix PR: https://github.com/openminion/openminion/pull/1018 — see
  `docs/BUILDING_BLOCKS.md` (F-7).
- **Local CPU inference is slow.** OpenMinion's per-turn prompt is ~1.5–4k
  tokens; on a CPU-only box with a 3B model, prefill runs ~10–15 tok/s and
  generation well under 1 tok/s under load, so one brief can take tens of
  minutes. The default per-run timeout is 1800 s for this reason; on a GPU
  box or a hosted provider the same run takes minutes. If you re-run the
  demo, keep the Ollama server's context at 8192 (`OLLAMA_CONTEXT_LENGTH=8192`)
  so the prompt plus tool results fit. **Verified configuration on this
  hardware:** a 1.5B model via `agents.ollama-15b.json`
  (`briefagent-15b`, created from `qwen2.5:1.5b` with a Modelfile that pins
  `PARAMETER temperature 0.2` — needed because the SDK does not pass the
  configured temperature to Ollama on this path, see
  `docs/BUILDING_BLOCKS.md` F-10). Create it with:
  ```bash
  printf 'FROM qwen2.5:1.5b\nPARAMETER temperature 0.2\nPARAMETER top_p 0.9\n' > /tmp/Modelfile-briefagent
  ollama create briefagent-15b -f /tmp/Modelfile-briefagent
  python -m briefagent.cli brief BTC --config agents.ollama-15b.json --auto-approve
  ```
  Note: `Agent(model="ollama:qwen2.5:1.5b")` is rejected with Ollama
  `HTTP 400: invalid model name` — set the model in the config file instead
  (see F-9).
- **VM restarts wipe `/usr/local`.** The Ollama binary lives outside the
  home directory, so after a VM restart reinstall it (or keep the extracted
  binary under `~/.local`, which survives: `~/workspace/.local/ollama`).
  The model blobs live in `build/.ollama-models/` and survive restarts.

## Tests

```bash
python -m pytest -q            # 19 offline unit tests + 1 echo smoke test
```

Live-network tool checks are the demo run itself: the brief is only valid if
the prices in it match CoinGecko at run time.

## Project layout

```
briefagent/
  cli.py      # CLI + human approval gate
  agent.py    # Agent wiring, approval_callback, timeout + validation fallback
  tools.py    # @tool functions (prices, gold, funding, news, yesterday's brief)
  models.py   # Pydantic Brief schema (structured output)
  memory.py   # data/briefs/ persistence (cross-day memory)
  render.py   # Brief -> Markdown
.openminion/agents.json   # default provider config (Ollama qwen2.5:3b)
agents.echo.json          # echo provider (wiring test)
agents.pollinations.json  # Pollinations keyless provider
tests/                    # offline unit tests + echo smoke test
demo/
  DEMO.md     # 1-5 minute demo script
  RUN_LOG.md  # real run log + output
docs/
  BUILDING_BLOCKS.md  # every building block tested: what worked, what broke
  WHAT_WE_LEARNED.md  # actionable product feedback for the OpenMinion team
```

## Docs for the jury

- **[docs/BUILDING_BLOCKS.md](docs/BUILDING_BLOCKS.md)** — building blocks tested, results, bugs/rough edges found (with reproduction steps).
- **[docs/WHAT_WE_LEARNED.md](docs/WHAT_WE_LEARNED.md)** — what we learned, as actionable feedback.
- **[demo/DEMO.md](demo/DEMO.md)** — demo script (video recorded separately).

## Hackathon

- Event: **Cortensor Hackathon #5** (DoraHacks, build 16 Oct – 18 Dec 2026).
- SDK: OpenMinion `0.1.25` (`pip install "openminion==0.1.25"`, Python 3.11+).
- Submission: this repo + demo video (1–5 min). Prize wallet (if awarded):
  `0x04F766eD69F7C0d32839755Ca9cd83665b7ba9cA` (EVM).
- License: MIT.
