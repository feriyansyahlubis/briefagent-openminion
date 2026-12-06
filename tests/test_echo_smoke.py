"""Smoke test: Agent wiring against the echo provider (no model, no network).

Echo verifies configuration, storage and the local runtime. It does NOT call
a model and cannot prove model-selected tool use — that is what the live
demo run (demo/run-demo.sh, Ollama) is for.
"""

from __future__ import annotations

import os
from pathlib import Path

from openminion import Agent

ECHO_CONFIG = str(Path(__file__).resolve().parent.parent / "agents.echo.json")


def test_echo_agent_runs():
    with Agent(
        instructions="Answer in one sentence.",
        session_id="briefagent-smoke-test",
        config_path=ECHO_CONFIG,
    ) as agent:
        result = agent.run("Say hello.", timeout_seconds=60)
    assert result.text
    assert result.session_id == "briefagent-smoke-test"
