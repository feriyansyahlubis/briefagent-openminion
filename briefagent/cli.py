"""BriefAgent CLI.

Usage:
    python -m briefagent.cli brief BTC
    python -m briefagent.cli brief BTC,ETH --model ollama:qwen2.5:3b
    python -m briefagent.cli brief XAU --auto-approve
    python -m briefagent.cli brief BTC --config agents.echo.json   # wiring test, no model
    python -m briefagent.cli brief BTC --config agents.pollinations.json

The human approval gate: after the agent drafts the brief, the CLI prints
the draft and asks "Publish this brief? [y/N]". Nothing is written to
data/briefs/ until the operator approves. --auto-approve skips the prompt
(for scheduled / demo runs) and logs that it did so.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from .agent import BriefRunError, log_run, run_brief
from .memory import save_brief
from .render import render_markdown

DEFAULT_CONFIG = str(Path(__file__).resolve().parent.parent / ".openminion" / "agents.json")


def _ask_approval(draft_md: str) -> bool:
    print("\n" + "=" * 72)
    print("DRAFT BRIEF — approval required before publishing")
    print("=" * 72)
    print(draft_md)
    print("=" * 72)
    answer = input("Publish this brief? [y/N] ").strip().lower()
    return answer in {"y", "yes"}


def cmd_brief(args: argparse.Namespace) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    try:
        brief, metadata = run_brief(
            args.symbols,
            config_path=args.config,
            model=args.model,
            timeout_seconds=args.timeout,
        )
    except BriefRunError as exc:
        print(f"ERROR: brief run failed: {exc}", file=sys.stderr)
        return 1
    print(log_run(metadata, brief))
    print(json.dumps(metadata, indent=2, default=str))
    draft_md = render_markdown(brief)
    approved = True
    if args.auto_approve:
        print("[approval gate] --auto-approve: draft auto-approved for non-interactive run")
    else:
        approved = _ask_approval(draft_md)
    if not approved:
        print("Brief NOT published (operator declined). Draft discarded.")
        return 2
    json_path, md_path = save_brief(brief, args.symbols)
    print(f"Published: {json_path}")
    print(f"Published: {md_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="briefagent", description="Daily crypto/XAU research briefs on OpenMinion 0.1")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("brief", help="Generate one daily brief")
    p.add_argument("symbols", help="Comma-separated symbols, e.g. BTC or BTC,ETH or XAU")
    p.add_argument("--config", default=DEFAULT_CONFIG, help="OpenMinion agents.json config path")
    p.add_argument("--model", default=None, help="Model override, e.g. 'ollama:qwen2.5:3b'")
    p.add_argument("--timeout", type=float, default=300, help="Per-run timeout in seconds (default 300)")
    p.add_argument("--auto-approve", action="store_true", help="Skip the human approval prompt (logs that it did)")
    p.set_defaults(func=cmd_brief)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
