"""Append-only write history for audit visibility. No replay support."""

import datetime
import json
import os
import sys

_SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _SKILL_DIR)

from lib.config import HISTORY_DIR, ensure_dirs


def _path(date: str) -> str:
    ensure_dirs()
    return os.path.join(HISTORY_DIR, f"{date}.jsonl")


def log(op: str, uuid: str, args: dict) -> None:
    today = datetime.date.today().isoformat()
    entry = {
        "ts": datetime.datetime.now().isoformat(),
        "op": op,
        "uuid": uuid,
        "args": {k: v for k, v in (args or {}).items() if v is not None},
    }
    with open(_path(today), "a") as f:
        f.write(json.dumps(entry) + "\n")


def list_entries(date: str = None):
    ensure_dirs()
    if date:
        path = _path(date)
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

    results = []
    if not os.path.exists(HISTORY_DIR):
        return results
    for fname in sorted(os.listdir(HISTORY_DIR), reverse=True):
        if fname.endswith(".jsonl"):
            path = os.path.join(HISTORY_DIR, fname)
            with open(path) as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            results.append(json.loads(line))
                        except json.JSONDecodeError:
                            pass
    return results
