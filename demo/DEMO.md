# DEMO — BriefAgent (script for the 1–5 minute video)

Total target: ~3 minutes. Record terminal + voiceover. No slides; every step
is a real run.

## 0. Setup shown (15s)

```bash
python -m openminion doctor --check-turn   # config + runtime OK
ollama list                                 # qwen2.5:3b present
```

Say: "BriefAgent is one OpenMinion agent that writes a daily crypto brief.
Default model is local Ollama, no API key."

## 1. Wiring check (15s)

```bash
python -m pytest tests/test_echo_smoke.py -q
```

Say: "Echo provider proves config, storage and runtime work before any
model call."

## 2. The real run (90s) — the core of the video

```bash
python -m briefagent.cli brief BTC
```

Narrate while it runs:
- "The agent calls fetch_prices first — forced tool, so the demo always
  exercises a real tool — then funding from Bitget, news from Google News
  RSS, and yesterday's brief from memory."
- Point at the `[approval]` lines: "every tool call goes through the SDK
  approval callback; read-only tools are approved, anything else would be
  denied."
- When the draft prints: "This is structured output — a validated Pydantic
  Brief, not free text. Prices come from the tool results, not the model."

## 3. Human approval gate (30s)

The CLI asks `Publish this brief? [y/N]`. Type `y`.

Say: "Nothing is published until a human approves. Declining discards the
draft. This is the approval building block, exercised for real."

Show the saved files:

```bash
ls -l data/briefs/ && cat data/briefs/<today>_BTC.md
```

## 4. Memory across days (30s)

```bash
python -m briefagent.cli brief BTC --auto-approve
```

Say: "Second run, same day: the agent loads yesterday's — here, the previous
— brief and writes a 'vs yesterday' line. That is the cross-day memory."

## 5. Close (15s)

Say: "One agent, one repeatable workflow, real model, real data, human in
the loop. Full findings are in docs/BUILDING_BLOCKS.md."

## Real run log

See [RUN_LOG.md](RUN_LOG.md) — captured from the actual runs on 2026-12-07
(the same commands as above).
