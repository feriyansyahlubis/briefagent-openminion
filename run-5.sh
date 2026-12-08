#!/usr/bin/env bash
# Run #5 — BriefAgent first real brief (Ollama briefagent-15b, native tool strategy).
# Prepared 8 Des 2026 ~14:30 WIB; BLOCKED on RAM at prep time (available 1441 MB).
# Gate: run ONLY when `free -m` shows available >= 2000 MB AND load average low.
# Everything logs to demo/logs/run-5.log (NEVER /tmp — VM restart wiped run #4 log).
set -uo pipefail
cd "$(dirname "$0")"
BUILD="$PWD"
LOG="$BUILD/demo/logs/run-5.log"
OLLAMA_BIN="$HOME/workspace/.local/ollama/bin/ollama"
export OLLAMA_MODELS="$BUILD/.ollama-models"
export OLLAMA_NUM_PARALLEL=1

mkdir -p "$BUILD/demo/logs"
exec > >(tee -a "$LOG") 2>&1

echo "=== Run #5 start: $(date '+%F %T %Z') ==="
free -m
uptime
AVAIL_MB=$(free -m | awk '/^Mem:/ {print $7}')
LOAD1=$(awk '{print $1}' /proc/loadavg)
echo "available=${AVAIL_MB} MB load1=${LOAD1}"
if [ "$AVAIL_MB" -lt 2000 ]; then
  echo "ABORT: available ${AVAIL_MB} MB < 2000 MB gate — RAM still too tight, do not force."
  exit 2
fi

echo "--- starting ollama serve ---"
"$OLLAMA_BIN" serve &
OLLAMA_PID=$!
trap 'kill $OLLAMA_PID 2>/dev/null; wait $OLLAMA_PID 2>/dev/null' EXIT
for i in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then break; fi
  sleep 2
done
"$OLLAMA_BIN" list
echo "--- pre-run: briefs before ---"
ls -l data/briefs/ || true
echo "--- running brief (timeout 3600 s, native config) ---"
.venv/bin/python -m briefagent.cli brief BTC \
  --config agents.ollama-15b-native.json --auto-approve --timeout 3600
RC=$?
echo "--- brief exit code: $RC ---"
echo "--- briefs after ---"
ls -l data/briefs/ || true
echo "=== Run #5 end: $(date '+%F %T %Z') exit=$RC ==="
exit $RC
