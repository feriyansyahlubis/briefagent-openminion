# RUN_LOG — BriefAgent real runs (2026-12-07)

Captured from the actual commands in `DEMO.md`. All times WIB
(UTC+7) unless noted. No output below is staged or edited — failures are
recorded exactly as they happened.

## Run #1 — Ollama `qwen2.5:3b` — KILLED BY OOM (7 Des ~04:25 WIB)

- Command: `python -m briefagent.cli brief BTC --auto-approve`
  (default config `.openminion/agents.json`, model `qwen2.5:3b`).
- Result: **killed after ~25 min, exit 137 (SIGKILL, OOM)**. VM free memory
  was ~420 MB at the time; other parallel work was heavy.
- Progress before death: reached the 4th completion (prompt 3,138 tokens).
- Lesson: the 3B model (1.9 GB) does not fit this shared VM under load.
  The 1.5B config (`agents.ollama-15b.json`) became the CPU-verified
  configuration after this (see README).

## Run #2 — Ollama `briefagent-15b` (qwen2.5:1.5b) — TIMED OUT (7 Des ~04:53–05:23 WIB)

- Command: `.venv/bin/python -m briefagent.cli brief BTC --config
  agents.ollama-15b.json --auto-approve --timeout 1800`
  (PID 6326, started 21:53:27 UTC; log `/tmp/briefagent-real-run.log`).
- Model: `briefagent-15b` (qwen2.5:1.5b, Q4_K_M, ~986 MB, temperature 0.2
  pinned in the Modelfile). Loaded fine — **no OOM**. Ollama serve
  (PID 5183) + llama-server (PID 7104) stayed alive throughout.
- Result: **turn timed out after 1800.0 s** — CLI output:
  `ERROR: brief run failed: turn timed out after 1800.0s: Turn execution
  timed out after 1800.00 seconds.` Exit code 1. **No brief was saved**
  (`data/briefs/` still empty after this run).
- What the model actually did (llama-server log, `/tmp/ollama-serve.log`):
  prefill 1,536 tokens @ ~15.5 tok/s, then generated **1,923 tokens**
  in one `/api/chat` request (29m50s, ended HTTP 500 when the SDK
  cancelled it on timeout). Average generation **~0.43 tok/s early,
  ~1.15 tok/s late** as VM load dropped — far too slow for a turn that
  needs 4+ internal completions (main turn, tools turn, freshness
  classifier, closure judge; see BUILDING_BLOCKS.md F-8).
- What this PROVES (not just fails): the SDK's `TurnTimeoutError` path
  works live, not only in test — the turn failed cleanly with a useful
  message instead of hanging or crashing, and the Ollama server released
  the slot (`all slots are idle`) after cancellation. Building block B-7
  verified live.
- Root cause: CPU throughput under parallel VM load, not the agent code.
  The 1.5B model needs roughly 30–50 min per turn at the observed speed;
  the 1800 s budget was too short.

## Run #3 — Ollama `briefagent-15b`, timeout 3600 s — FAILED, new finding (7 Des ~05:25–05:32 WIB)

- Command: `.venv/bin/python -m briefagent.cli brief BTC --config
  agents.ollama-15b.json --auto-approve --timeout 3600`
  (PID 31043, started 22:25:44 UTC; log `/tmp/briefagent-run3.log`).
  Same memory-safe 1.5B config as run #2; only the timeout changed
  (1800 → 3600 s) and `NO_PROXY`/`no_proxy` sanitized to
  `localhost,127.0.0.1` (F-7 workaround).
- Result: **failed after ~6 min** (much faster than run #2 — the VM had
  quieted down). CLI output (whole log, 357 bytes):
  `ERROR: brief run failed: structured output failed validation and raw
  text could not be parsed as a Brief. Raw text (first 500 chars):
  "briefagent: I couldn't provide a grounded current finance answer
  because Missing live-data evidence for a freshness-sensitive answer..
  Please retry with live data available so I can answer with sources
  and an exact date."` Exit code 1. **No brief was saved.**
- What happened (verified from SDK source + server logs, not guessed):
  - Three `/api/chat` requests, all HTTP 200 (3m20s, 1m50s, 22s).
  - **Zero `[approval]` lines in the log — the agent never called any
    tool.** Same in run #2: zero approval lines in either Ollama run,
    even though `forced_tools=["fetch_prices"]` is set. (By contrast the
    stub-server run DID execute `fetch_prices` with live CoinGecko data.)
  - The refusal text is the SDK's own message, not model text:
    `openminion/modules/brain/runtime/verification/policy.py:286`
    (`verify_freshness_answer` → `build_freshness_failure_message`).
    The freshness verifier rejects a time-sensitive answer when the
    action result contains no structured tool evidence
    (`_has_structured_evidence` false) — and with no tool call, there
    is none. The SDK then substitutes the refusal as the answer text,
    which fails `Brief` validation, which the `_fallback_parse` cannot
    salvage (not JSON) → `BriefRunError`.
  - A second artifact from run #3's session: `"[act] closure judgment
    unavailable; turn marked unverified and stopped. Inspect the closure
    judge before retrying; earlier tool side effects may exist."`
    (`.openminion/retrieve/blobs/...`, created 22:25:49 UTC).
  - Open question (NOT verified): whether the 1.5B model failed to emit
    a tool call at all, or emitted a malformed one the SDK dropped
    before the approval callback. The raw request/response was not
    captured. Either way the observable outcome is identical: no tool
    call reached the approval path.
- **New findings for BUILDING_BLOCKS.md (proposed F-11/F-12):**
  - **F-11. Freshness gate vs tool-less turn:** when the model answers
    without calling any tool, the freshness verifier vetoes the answer
    and the SDK returns its own refusal text as the answer — which then
    fails structured-output validation. A small local model that cannot
    reliably emit tool calls can therefore NEVER complete a
    freshness-sensitive turn, no matter the timeout. The failure is
    silent about its real cause (the CLI error looks like a model
    formatting failure; the tool-call failure is only visible as the
    absence of `[approval]` lines).
  - **F-12. Closure judge unavailable:** the closure-judgement turn can
    come back unavailable, marking the turn unverified and stopping it.
- Consequence for the demo: the Ollama 1.5B path needs either (a) a
  retry — tool-call emission may be non-deterministic, (b) a model that
  emits tool calls reliably (3B on GPU, or a hosted provider), or
  (c) a prompt/config change that makes the first tool call unavoidable
  (to be tested, not assumed).

## Run #4 — Ollama `briefagent-15b`, timeout 3600 s — TIMED OUT (7 Des ~05:33–06:33 WIB)

- Command: same as run #3 (PID 35463, started 22:33:30 UTC; log
  `/tmp/briefagent-run4.log`). One retry, unchanged, to test whether
  tool-call emission is non-deterministic.
- Result: **turn timed out after 3600 s** — verified from on-disk
  evidence (the CLI log itself is LOST: `/tmp` was wiped by a VM restart
  ~03:42 UTC / 10:42 WIB, so the exact CLI stderr text cannot be quoted).
  Telemetry (`.openminion/telemetry/telemetry.db`): `chat.phase_timing`
  at 23:33:35 UTC records `total_turn_ms: 3600452` (= 3600,45 s, exactly
  the timeout), followed by `component.stopped` 23:33:36 UTC; no
  `.openminion` file was written after 23:33 UTC. **No brief was saved**
  (`data/briefs/` still empty). **Zero tool calls** — no tool-run
  directory from run #4 (newest is 22:11 UTC, run #3 era); at the 22:53
  UTC interim check the run was still in its FIRST `/api/chat` request
  (4.836 tokens generated @ ~4,3 tok/s, log 0 bytes). Exit code presumed
  1 with `TurnTimeoutError` (same path as run #2) — inferred, not
  observed, because the log is gone.
- The process did NOT survive until the VM restart: activity ended
  23:33 UTC, the restart was ~03:42 UTC, ~4 hours later.
- **Verdict: tool-call emission is NOT non-deterministic luck — the 1.5B
  model never emits a tool call on this path in 4/4 runs.** Diagnosis
  (see BUILDING_BLOCKS.md F-13, proposed): with the default
  `tool_call_strategy="fallback"` the Ollama adapter never sends
  `payload["tools"]` — the model never receives the tool schema, only a
  text nudge; `forced_tools` only narrows the offered tool set, it
  cannot force a call (Ollama `/api/chat` has no `tool_choice`). Do NOT
  retry the 1.5B unchanged. Next: enable native tool strategy, or a
  model/hosted provider that emits tool calls reliably.

## Reference: stub server is a pipeline PROBE only — NOT end-to-end (corrected 7 Des ~05:35 WIB)

> **KOREKSI terhadap klaim lama:** STATUS.md (dan draf awal RUN_LOG ini)
> menyebut "pipeline end-to-end terverifikasi via stub server". Klaim itu
> **TIDAK mereproduksi pada `openminion==0.1.25`** — dibuktikan tim
> paralel 7 Des 22:12 UTC (BUILDING_BLOCKS.md **F-11**): run stub berhenti
> di finalisasi, antara `[act] closure judgment unavailable; turn marked
> unverified and stopped` atau freshness refusal (`Missing exact-date
> evidence`). Penyebab (dari source SDK): `verify_freshness_answer`
> mengabaikan teks jawaban dan mencari dated evidence di action-result
> outputs; hasil tool tiba sebagai JSON string dan jawaban stub tidak
> tersimpan sebagai structured output — stub tidak pernah bisa lolos.
> Stub tetap berguna sebagai probe (eksekusi tool + parsing), BUKAN
> bukti end-to-end. Jangan klaim E2E dari stub sampai F-11 resolved.
>
> Yang TETAP terverifikasi: tools live dipanggil langsung (CoinGecko,
> gold-api, Bitget — § "Live tool checks" di bawah), 20 unit test
> offline, echo smoke test, dan `openminion doctor --check-turn`.
> Satu-satunya bukti end-to-end yang sah adalah SATU run demo Ollama
> yang selesai dengan brief tersimpan — yang sampai run #4 belum ada
> (0/4 run menghasilkan brief).

Example brief format (from the stub probe — the SHAPE of the output,
not a completed run; no real brief exists yet):

```markdown
# Daily Brief — 2026-12-07
## BTC — $46,774.00 (+8.97% 24h)
- **Direction:** bullish
- **Support:** $42,530.00
- **Resistance:** $47,139.00
```

Live tool checks re-verified 7 Des ~05:10 WIB (fresh, this session):
BTC **$46,396 (+5.64%)**, XAU **$3,795.15**, BTC funding **0.000042**.
Unit tests: **20 passed** (19 offline + 1 echo smoke; see
`SKILL-APPLICATION.md` §4 for the fresh evidence).

## How to re-run the demo

```bash
python -m pytest -q
python -m briefagent.cli brief BTC --config agents.ollama-15b.json --auto-approve --timeout 3600
ls -l data/briefs/
```

On a GPU box or a hosted provider the same run takes minutes; on this
CPU-only shared VM budget 30–60 min per brief and keep the timeout at
3600 s. Do NOT retry the 1.5B unchanged (runs #2–#4 prove it never emits
a tool call with the default `fallback` strategy) — the next run uses
`agents.ollama-15b-native.json` (`tool_call_strategy: "native"`, see
BUILDING_BLOCKS.md F-13). Important run logs live in `demo/logs/`, never
in `/tmp` (the VM restart of 7 Des wiped `/tmp`, including the run #4 log).

## Run #5 — BLOCKED on RAM (8 Des ~14:27–14:29 WIB, NOT attempted)

- RAM at check: total 7997 MB; available **1441 MB** (14:27), then 2496 MB,
  then 2266 MB within ~2 min — volatile, driven by buff/cache churn.
  Swap 1023 MB total / ~600 MB free. Load average 2.44 → 3.60 → 2.53
  (1-min), on a 1.5-CPU cell — NOT low. A sibling ffmpeg render was
  burning 124% CPU at the same time, plus live Zoa ladder + agent-arena
  agents. Gate in the task (available >2–3 GB AND load low) NOT met.
- Decision: **do NOT force the run** — a 30–60 min CPU-bound inference
  under this load risks thrash/OOM and could take down the live ladder
  agent. Run #2 proved the 986 MB model loads without OOM, so the
  blocker is contention, not the model itself.
- Prepared so the run can start immediately when RAM is free:
  - `run-5.sh` (repo root, syntax-checked): preflight gate (aborts if
    available <2000 MB), starts `ollama serve` with
    `OLLAMA_MODELS=build/.ollama-models`, waits for `/api/tags`, runs
    `.venv/bin/python -m briefagent.cli brief BTC --config
    agents.ollama-15b-native.json --auto-approve --timeout 3600`,
    logs everything to `demo/logs/run-5.log` (never /tmp).
  - `demo/logs/` created. Tests re-verified: **20 passed**.
  - `data/briefs/` still empty — zero real briefs to date.
- Suggested retry: off-peak **~02:00–05:00 WIB** (fewest sibling jobs),
  or any moment `free -m` shows available ≥3000 MB sustained + load1
  <1.0 for several minutes. Run: `bash run-5.sh` (it self-gates).

## Run #5 — SECOND gate abort (8 Des ~18:24 WIB, NOT attempted)

- `bash run-5.sh` executed 18:24 WIB (11:24 UTC), exit code **2** (gate
  abort, by design — no Ollama started, no model loaded).
- RAM at check: total 7997 MB; available **1252 MB** (free 218 MB, swap
  416/1023 MB used); load average 1.85/1.92/1.99 on a 1.5-CPU cell.
  Gate needs available ≥2000 MB. Full output in `demo/logs/run-5.log`.
- Top RAM (18:23 WIB, read-only `ps`): hatch daemon 671 MB RSS
  (runtime infra, untouchable), agent-arena tsx ~108 MB, Zoa ladder
  tsx ~70 MB — all live user agents, MUST NOT be killed. No safe
  memory to reclaim: buff/cache 1567 MB already counted in "available".
- Pattern today: available 1441 MB (14:27) → 2496/2266 MB briefly
  (~14:29) → 1104 MB (18:22) → 1252–1314 MB (18:23–18:24). The brief
  >2000 MB window at ~14:29 was missed; RAM does NOT reliably loosen
  while the ladder + arena agents run 24/7. "Wait for off-peak" is a
  weak plan — the dependable paths are: (a) run 02:00–05:00 WIB and
  hope the window holds for the full 30–60 min run, or (b) a hosted
  free-tier model (Z.ai / OpenRouter free, as Emberfall does) with a
  human-provided key — the most reliable route to a finished demo.
- **Result unchanged: 0/5 runs produced a brief; `data/briefs/` still
  empty.** The native-config hypothesis (F-13) is still UNTESTED.
