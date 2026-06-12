"""
Append-only write journal for undo support.

Each write operation is logged to ~/.things3-claude/sessions/YYYY-MM-DD.jsonl.
Session = current calendar day (all writes on a given day share a journal).
"""

import datetime
import json
import os
import sys

_SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _SKILL_DIR)

from lib.config import SESSION_DIR, ensure_dirs


def _session_path(date: str) -> str:
    ensure_dirs()
    return os.path.join(SESSION_DIR, f"{date}.jsonl")


def log(session: str, op: str, uuid: str, pre_state: dict, args: dict) -> None:
    """Append a write entry to the session journal."""
    entry = {
        "ts": datetime.datetime.now().isoformat(),
        "session": session,
        "op": op,
        "uuid": uuid,
        "pre_state": pre_state,
        "args": {k: v for k, v in (args or {}).items() if v is not None},
    }
    path = _session_path(session)
    with open(path, "a") as f:
        f.write(json.dumps(entry) + "\n")


def load_session(date: str) -> list:
    """Load all journal entries for a given date session."""
    path = _session_path(date)
    if not os.path.exists(path):
        return []
    entries = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    entries.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return entries


def list_sessions() -> list:
    """List available session dates (newest first)."""
    ensure_dirs()
    sessions = []
    for fname in sorted(os.listdir(SESSION_DIR), reverse=True):
        if fname.endswith(".jsonl"):
            date = fname[:-6]
            path = os.path.join(SESSION_DIR, fname)
            entries = load_session(date)
            sessions.append({
                "date": date,
                "write_count": len(entries),
                "ops": list({e["op"] for e in entries}),
                "path": path,
            })
    return sessions
