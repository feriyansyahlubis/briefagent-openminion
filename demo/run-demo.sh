#!/usr/bin/env bash
# Reproduce the demo end to end (non-interactive; auto-approves the draft).
# Requires: venv with requirements installed, Ollama running, qwen2.5:3b pulled.
set -euo pipefail
cd "$(dirname "$0")/.."
python -m pytest -q
python -m briefagent.cli brief BTC --auto-approve
echo "--- saved briefs ---"
ls -l data/briefs/
