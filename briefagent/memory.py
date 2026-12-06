"""Memory: approved briefs are stored as JSON + Markdown under data/briefs/.

One file per brief: <date>_<symbols>.json (+ .md rendering). The tool
load_yesterday_brief() reads the newest file, so each day's brief can build
on the previous day's — that is the agent's cross-day memory.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .models import Brief
from .render import render_markdown

DEFAULT_DIR = Path(__file__).resolve().parent.parent / "data" / "briefs"

# The brief's audience is in WIB (Asia/Jakarta); the VM clock is UTC.
# Date the brief in the audience's timezone, not the server's.
BRIEF_TZ = ZoneInfo("Asia/Jakarta")


def brief_filename(brief: Brief, symbols: str) -> str:
    slug = "-".join(s.strip().upper() for s in symbols.split(",") if s.strip()) or "BRIEF"
    return f"{brief.date}_{slug}"


def save_brief(brief: Brief, symbols: str, directory: Path | str = DEFAULT_DIR) -> tuple[Path, Path]:
    """Persist an approved brief. Returns (json_path, md_path)."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    stem = brief_filename(brief, symbols)
    json_path = directory / f"{stem}.json"
    md_path = directory / f"{stem}.md"
    json_path.write_text(brief.model_dump_json(indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(brief), encoding="utf-8")
    return json_path, md_path


def latest_brief(directory: Path | str = DEFAULT_DIR) -> dict | None:
    """Return the newest stored brief as a dict, or None."""
    directory = Path(directory)
    if not directory.exists():
        return None
    files = sorted(directory.glob("*.json"))
    if not files:
        return None
    try:
        return json.loads(files[-1].read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def today_str() -> str:
    return datetime.now(BRIEF_TZ).date().isoformat()
