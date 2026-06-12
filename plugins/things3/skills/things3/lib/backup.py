"""
DB backup and guided restore for Things 3.

Backup uses SQLite's online-backup API — consistent, no app quit needed.
Restore is guided because Things Cloud will overwrite a naive DB swap.
"""

import datetime
import json
import os
import shutil
import sqlite3
import sys

_SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _SKILL_DIR)

from lib.config import BACKUP_DIR, ensure_dirs, get_db_path


def create_backup(label: str = None) -> dict:
    """
    Snapshot the Things DB to ~/.things3-claude/backups/<timestamp>/.
    Returns {"path": ..., "timestamp": ..., "size_bytes": ...}.
    """
    ensure_dirs()
    ts = datetime.datetime.now().strftime("%Y-%m-%dT%H-%M-%S")
    if label:
        ts = f"{ts}-{label}"
    backup_path = os.path.join(BACKUP_DIR, ts, "main.sqlite")
    os.makedirs(os.path.dirname(backup_path), exist_ok=True)

    db_path = get_db_path()
    src = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    dst = sqlite3.connect(backup_path)
    try:
        src.backup(dst)
    finally:
        src.close()
        dst.close()

    size = os.path.getsize(backup_path)
    meta = {"timestamp": ts, "path": backup_path, "size_bytes": size, "source": db_path}

    # Write metadata sidecar
    with open(os.path.join(os.path.dirname(backup_path), "meta.json"), "w") as f:
        json.dump(meta, f, indent=2)

    return meta


def auto_backup_if_needed() -> None:
    """Create a backup if none exists with today's date prefix."""
    ensure_dirs()
    today = datetime.date.today().isoformat()
    existing = [d for d in os.listdir(BACKUP_DIR) if d.startswith(today)]
    if not existing:
        create_backup(label="auto")


def list_backups() -> list:
    """Return list of available backups, newest first."""
    ensure_dirs()
    results = []
    for entry in sorted(os.listdir(BACKUP_DIR), reverse=True):
        meta_path = os.path.join(BACKUP_DIR, entry, "meta.json")
        if os.path.exists(meta_path):
            with open(meta_path) as f:
                results.append(json.load(f))
        else:
            db_path = os.path.join(BACKUP_DIR, entry, "main.sqlite")
            if os.path.exists(db_path):
                results.append({
                    "timestamp": entry,
                    "path": db_path,
                    "size_bytes": os.path.getsize(db_path),
                })
    return results


def restore_instructions(timestamp: str = None) -> dict:
    """
    Return guided restore instructions. Does NOT perform the restore automatically
    because Things Cloud sync requires manual steps.

    If timestamp is provided, uses that backup; otherwise uses the most recent.
    """
    backups = list_backups()
    if not backups:
        return {"error": "No backups found. Run: things backup"}

    if timestamp:
        matching = [b for b in backups if b["timestamp"].startswith(timestamp)]
        if not matching:
            return {"error": f"No backup found matching: {timestamp}"}
        backup = matching[0]
    else:
        backup = backups[0]

    db_path = get_db_path()
    db_dir = os.path.dirname(db_path)

    return {
        "backup_timestamp": backup["timestamp"],
        "backup_path": backup["path"],
        "backup_size_bytes": backup["size_bytes"],
        "instructions": [
            "IMPORTANT: Read all steps before starting.",
            "",
            "1. In Things: Things menu → Settings → Things Cloud.",
            "   If Things Cloud is ON, turn it OFF now.",
            "",
            "2. Quit Things completely (Cmd+Q or Things menu → Quit Things).",
            "",
            f"3. In Terminal, run this command to swap the database:",
            f"   cp '{db_path}' '{db_path}.before-restore'",
            f"   cp '{backup['path']}' '{db_path}'",
            "",
            "4. Reopen Things. Verify your data looks correct.",
            "",
            "5. If Things Cloud was ON:",
            "   Go to Things Settings → Things Cloud → turn it back ON.",
            "   CRITICAL: When prompted, choose 'Keep only the to-dos from this device'.",
            "   Choosing 'Keep to-dos from Things Cloud' will OVERWRITE your restore.",
            "",
            "6. If the restore looks wrong, reverse it with:",
            f"   cp '{db_path}.before-restore' '{db_path}'",
            "   Then reopen Things.",
        ],
        "warning": (
            "This is a manual process. The most common mistake is choosing "
            "'Keep to-dos from Things Cloud' instead of 'Keep only the to-dos "
            "from this device' when reconnecting — that discards your restore."
        ),
    }
