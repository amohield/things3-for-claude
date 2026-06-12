"""
DB backup and guided restore for Things 3.

Backup uses SQLite's online-backup API — consistent, no app quit needed.
Snapshots are gzipped. Restore is guided because Things Cloud will overwrite a naive DB swap.
"""

import datetime
import gzip
import json
import os
import shlex
import shutil
import sqlite3
import sys

_SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _SKILL_DIR)

from lib.config import BACKUP_DIR, ensure_dirs, get_db_path


def snapshot(reason: str, args: dict) -> dict:
    """
    Gzipped snapshot of the Things DB to ~/.things3-claude/backups/<timestamp>/.
    Writes meta.json with reason and args. Prunes old snapshots after.
    Returns the meta dict. Raises on any failure (caller should abort the write).
    """
    ensure_dirs()
    ts = datetime.datetime.now().strftime("%Y-%m-%dT%H-%M-%S")
    snap_dir = os.path.join(BACKUP_DIR, ts)
    os.makedirs(snap_dir, exist_ok=True)

    db_path = get_db_path()
    tmp_path = os.path.join(snap_dir, "main.sqlite")
    gz_path = os.path.join(snap_dir, "main.sqlite.gz")

    src = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    dst = sqlite3.connect(tmp_path)
    try:
        src.backup(dst)
    finally:
        src.close()
        dst.close()

    with open(tmp_path, "rb") as f_in, gzip.open(gz_path, "wb") as f_out:
        shutil.copyfileobj(f_in, f_out)
    os.remove(tmp_path)

    size = os.path.getsize(gz_path)
    meta = {
        "timestamp": ts,
        "path": gz_path,
        "size_bytes": size,
        "reason": reason,
        "args": {k: v for k, v in (args or {}).items() if v is not None},
        "source": db_path,
    }
    with open(os.path.join(snap_dir, "meta.json"), "w") as f:
        json.dump(meta, f, indent=2)

    prune()
    return meta


def prune(keep: int = 50, retention_days: int = 7) -> None:
    """
    Delete snapshots that are both older than retention_days and not among the most recent keep.
    Called automatically after each snapshot.
    """
    ensure_dirs()
    entries = sorted(
        [e for e in os.listdir(BACKUP_DIR) if os.path.isdir(os.path.join(BACKUP_DIR, e))],
        reverse=True,
    )
    cutoff = datetime.datetime.now() - datetime.timedelta(days=retention_days)

    to_keep = set(entries[:keep])
    for e in entries:
        try:
            ts = datetime.datetime.strptime(e[:19], "%Y-%m-%dT%H-%M-%S")
            if ts >= cutoff:
                to_keep.add(e)
        except ValueError:
            to_keep.add(e)  # keep unrecognized dir names

    for e in entries:
        if e not in to_keep:
            shutil.rmtree(os.path.join(BACKUP_DIR, e), ignore_errors=True)


def create_backup() -> dict:
    """User-facing backup command. Takes a manual snapshot."""
    return snapshot(reason="manual", args={})


def list_backups() -> list:
    """Return list of available snapshots, newest first."""
    ensure_dirs()
    results = []
    for entry in sorted(os.listdir(BACKUP_DIR), reverse=True):
        snap_dir = os.path.join(BACKUP_DIR, entry)
        meta_path = os.path.join(snap_dir, "meta.json")
        if os.path.exists(meta_path):
            with open(meta_path) as f:
                results.append(json.load(f))
        else:
            # Legacy uncompressed backup
            db_path = os.path.join(snap_dir, "main.sqlite")
            if os.path.exists(db_path):
                results.append({
                    "timestamp": entry,
                    "path": db_path,
                    "size_bytes": os.path.getsize(db_path),
                    "reason": "legacy",
                    "args": {},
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
    backup_path = backup["path"]
    is_gz = backup_path.endswith(".gz")

    qdb = shlex.quote(db_path)
    qbak = shlex.quote(backup_path)
    step3 = [
        f"3. In Terminal, run these commands to swap the database:",
        f"   cp {qdb} {qdb}.before-restore",
    ]
    if is_gz:
        step3.append(f"   gunzip -c {qbak} > {qdb}")
    else:
        step3.append(f"   cp {qbak} {qdb}")

    return {
        "backup_timestamp": backup["timestamp"],
        "backup_path": backup_path,
        "backup_size_bytes": backup["size_bytes"],
        "backup_reason": backup.get("reason"),
        "instructions": [
            "IMPORTANT: Read all steps before starting.",
            "",
            "1. In Things: Things menu → Settings → Things Cloud.",
            "   If Things Cloud is ON, turn it OFF now.",
            "",
            "2. Quit Things completely (Cmd+Q or Things menu → Quit Things).",
            "",
        ] + step3 + [
            "",
            "4. Reopen Things. Verify your data looks correct.",
            "",
            "5. If Things Cloud was ON:",
            "   Go to Things Settings → Things Cloud → turn it back ON.",
            "   CRITICAL: When prompted, choose 'Keep only the to-dos from this device'.",
            "   Choosing 'Keep to-dos from Things Cloud' will OVERWRITE your restore.",
            "",
            "6. If the restore looks wrong, reverse it with:",
            f"   cp {qdb}.before-restore {qdb}",
            "   Then reopen Things.",
        ],
        "warning": (
            "This is a manual process. The most common mistake is choosing "
            "'Keep to-dos from Things Cloud' instead of 'Keep only the to-dos "
            "from this device' when reconnecting — that discards your restore."
        ),
    }
