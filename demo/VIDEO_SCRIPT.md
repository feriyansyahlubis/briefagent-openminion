# VIDEO SCRIPT — BriefAgent demo (1–5 min, target ~3 min)

> Recorded by a human. Screen-record the terminal + voiceover; no slides.
> Every command below is a real run — see `DEMO.md` for the run script and
> `RUN_LOG.md` for the captured output of the same commands.
> Recommended tool: any screen recorder (OBS / phone camera on the screen
> works too, as long as the terminal text is legible). Record at 1080p,
> terminal font ≥ 16pt, dark background.

## Shot list

| # | Time | Shot (what's on screen) | Narration (say this) |
|---|---|---|---|
| 0 | 0:00–0:15 | Terminal: `python -m openminion doctor --check-turn` then `ollama list` (shows `qwen2.5:3b` / `briefagent-15b` present) | "BriefAgent is one OpenMinion agent that writes a daily crypto brief. Default model is local Ollama — no API key needed." |
| 1 | 0:15–0:30 | Terminal: `python -m pytest tests/test_echo_smoke.py -q` → `1 passed` | "The echo provider proves config, storage and runtime work before any model call." |
| 2 | 0:30–2:00 | Terminal: `python -m briefagent.cli brief BTC --auto-approve` running live. Point at the `[approval]` lines as they appear. | "The agent calls fetch_prices first — a forced tool, so the demo always exercises a real tool — then funding from Bitget, news from Google News RSS, and yesterday's brief from memory. Every tool call goes through the SDK approval callback: read-only tools are approved, anything else would be denied. This is structured output — a validated Pydantic Brief, not free text. Prices come from the tool results, not the model." |
| 3 | 2:00–2:30 | Terminal: the printed draft brief + `Published: data/briefs/2026-12-07_BTC.json` lines. Then `cat data/briefs/2026-12-07_BTC.md`. | "The draft is printed, and because this is the recorded demo run it is auto-approved. In interactive use the CLI asks 'Publish this brief? [y/N]' and nothing is written until a human says yes. Declining discards the draft — that is the approval building block, exercised for real." |
| 4 | 2:30–2:50 | Terminal: `python -m briefagent.cli brief BTC --auto-approve` a second time (or show the saved file's `vs yesterday` line). | "Second run, same day: the agent loads the previous brief and writes a 'vs yesterday' line. That is the cross-day memory." |
| 5 | 2:50–3:00 | Terminal: `ls docs/` — highlight `BUILDING_BLOCKS.md`. | "One agent, one repeatable workflow, real model, real data, human in the loop. Full findings — including a real SDK bug we found and fixed — are in docs/BUILDING_BLOCKS.md." |

## Notes for the recorder

- **If the live run is slow:** the local CPU model is slow by design (see
  README "Known environment quirks"). Do NOT fake it: record the real run,
  and if one take runs long, speed up the middle of shot 2 in editing
  (jump-cut between the `[approval]` lines) while keeping the tool-call
  lines and the final brief legible. Never splice in output from a
  different run — the brief in the video must be the one the recorded run
  produced (it is saved in `data/briefs/` with the same date).
- **If the run fails on camera** (provider error, timeout): keep the
  failure in the video and narrate what happened — a real failure with the
  CLI's error message is better jury evidence than a re-take that hides it.
  The `RUN_LOG.md` records both runs honestly.
- **Audio:** speak the narration in the table; no background music needed.
- **What NOT to show:** no API keys, no `.env` contents, no wallet
  addresses on screen. The prize wallet is in the README only.
- **After recording:** upload unlisted (YouTube) or as an .mp4 attachment
  and put the link in the DoraHacks submission + in `RUN_LOG.md`.

## Checklist before pressing record

- [ ] `ollama serve` running, model pulled (`ollama list`)
- [ ] Terminal font ≥ 16pt, window maximised
- [ ] `python -m pytest -q` green (proves the build before the take)
- [ ] Microphone check (30 s test recording, listen back)
