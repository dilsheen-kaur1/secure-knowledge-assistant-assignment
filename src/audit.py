"""Append-only audit log for tool calls and POST /ask.

Each line is one JSON object. The line stores the team, the tool, a short
query, and the outcome. It never stores an API key or document text.
"""

import json
import threading
from datetime import datetime, timezone
from pathlib import Path

AUDIT_PATH = Path(__file__).resolve().parents[1] / "data" / "audit.log"
QUERY_LIMIT = 200
OUTCOMES = {"ok", "not_found", "unauthorized", "error"}
_TEAMS = {"hr", "finance", "general", "anonymous"}
_LOCK = threading.Lock()


def record_call(team: str, tool: str, query: str, outcome: str) -> None:
    """Append one audit line. Unknown team labels are stored as anonymous."""
    if outcome not in OUTCOMES:
        raise ValueError(f"Unknown audit outcome: {outcome!r}")
    line = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "team": _team_label(team),
        "tool": tool,
        "query": (query or "")[:QUERY_LIMIT],
        "outcome": outcome,
    }
    AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(line, ensure_ascii=True) + "\n"
    with _LOCK:
        with AUDIT_PATH.open("a", encoding="utf-8") as handle:
            handle.write(encoded)


def _team_label(team: str) -> str:
    label = str(team).strip().lower()
    if label in _TEAMS:
        return label
    return "anonymous"
