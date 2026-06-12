"""
Write operations for Things 3.

Routing:
  add-todo (no checklist) → AppleScript → UUID returned directly
  add-todo (with checklist) → Things URL scheme + UUID recovery from DB
  all other writes → AppleScript

Every write is automatically preceded by a daily backup (first write of the day)
and logged to the session journal for undo support.
"""

import os
import sqlite3
import subprocess
import sys
import time
import urllib.parse
import datetime

_SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _SKILL_DIR)
sys.path.insert(0, os.path.join(_SKILL_DIR, "vendor"))

from lib import applescript as _as
from lib import backup as _backup
from lib import journal as _journal
from lib.config import get_db_path
import things


def _pre_write():
    """Auto-backup on first write of the day; return today's session date."""
    today = datetime.date.today().isoformat()
    _backup.auto_backup_if_needed()
    return today


def _read_item_state(uuid: str) -> dict:
    """Capture current item state for the undo journal."""
    try:
        item = things.get(uuid, filepath=get_db_path())
        return item or {}
    except Exception:
        return {}


# ------------------------------------------------------------------
# Create operations
# ------------------------------------------------------------------

def add_todo(title: str, notes: str = None, when: str = None,
             deadline: str = None, tags: list = None,
             list_name: str = None, checklist: list = None) -> dict:
    """
    Create a to-do. Returns {"uuid": ..., "title": ...}.

    If checklist items are provided, uses the Things URL scheme for native
    checklist creation (brief focus switch to Things), then recovers the
    UUID from the DB. Otherwise uses AppleScript (no focus switch).
    """
    session = _pre_write()

    if checklist:
        uuid = _add_todo_via_url_scheme(title, notes, when, deadline, tags, list_name, checklist)
    else:
        uuid = _as.add_todo(title=title, notes=notes, when=when,
                            deadline=deadline, tags=tags, list_name=list_name)

    result = {"uuid": uuid, "title": title}
    _journal.log(session, "add-todo", uuid, pre_state=None, args={
        "title": title, "notes": notes, "when": when,
        "deadline": deadline, "tags": tags, "list_name": list_name,
        "checklist": checklist,
    })
    return result


def add_project(title: str, area: str = None, notes: str = None,
                when: str = None) -> dict:
    """Create a project. Returns {"uuid": ..., "title": ...}."""
    session = _pre_write()
    uuid = _as.add_project(title=title, area=area, notes=notes, when=when)
    result = {"uuid": uuid, "title": title}
    _journal.log(session, "add-project", uuid, pre_state=None,
                 args={"title": title, "area": area, "notes": notes, "when": when})
    return result


def add_area(title: str) -> dict:
    """Create an area. Returns {"uuid": ..., "title": ...}."""
    session = _pre_write()
    uuid = _as.add_area(title=title)
    result = {"uuid": uuid, "title": title}
    _journal.log(session, "add-area", uuid, pre_state=None, args={"title": title})
    return result


# ------------------------------------------------------------------
# Update operations
# ------------------------------------------------------------------

def update(uuid: str, title: str = None, notes: str = None,
           when: str = None, deadline: str = None,
           add_tags: list = None, remove_tags: list = None,
           move_to: str = None) -> dict:
    """Update a to-do. Returns {"uuid": ..., "updated": [list of changed fields]}."""
    session = _pre_write()
    pre_state = _read_item_state(uuid)

    _as.update_todo(uuid=uuid, title=title, notes=notes, when=when,
                    deadline=deadline, add_tags=add_tags,
                    remove_tags=remove_tags, move_to=move_to)

    updated = [k for k, v in {
        "title": title, "notes": notes, "when": when,
        "deadline": deadline, "add_tags": add_tags,
        "remove_tags": remove_tags, "move_to": move_to,
    }.items() if v is not None]

    _journal.log(session, "update", uuid, pre_state=pre_state, args={
        "title": title, "notes": notes, "when": when, "deadline": deadline,
        "add_tags": add_tags, "remove_tags": remove_tags, "move_to": move_to,
    })
    return {"uuid": uuid, "updated": updated}


def complete(uuid: str) -> dict:
    """Mark a to-do as complete."""
    session = _pre_write()
    pre_state = _read_item_state(uuid)
    _as.complete_todo(uuid)
    _journal.log(session, "complete", uuid, pre_state=pre_state, args={})
    return {"uuid": uuid, "status": "completed"}


def cancel(uuid: str) -> dict:
    """Mark a to-do as canceled."""
    session = _pre_write()
    pre_state = _read_item_state(uuid)
    _as.cancel_todo(uuid)
    _journal.log(session, "cancel", uuid, pre_state=pre_state, args={})
    return {"uuid": uuid, "status": "canceled"}


def reopen(uuid: str) -> dict:
    """Reopen a completed or canceled to-do."""
    session = _pre_write()
    pre_state = _read_item_state(uuid)
    _as.reopen_todo(uuid)
    _journal.log(session, "reopen", uuid, pre_state=pre_state, args={})
    return {"uuid": uuid, "status": "incomplete"}


def trash(uuid: str) -> dict:
    """Move a to-do to Trash."""
    session = _pre_write()
    pre_state = _read_item_state(uuid)
    _as.trash_todo(uuid)
    _journal.log(session, "trash", uuid, pre_state=pre_state, args={})
    return {"uuid": uuid, "trashed": True}


# ------------------------------------------------------------------
# Undo support
# ------------------------------------------------------------------

def undo_session(date: str = None) -> dict:
    """
    Replay the write journal in reverse and apply compensating operations.

    date: YYYY-MM-DD session to undo (default: today).
    Returns a summary of what was undone and what couldn't be reversed.
    """
    target = date or datetime.date.today().isoformat()
    entries = _journal.load_session(target)
    if not entries:
        return {"session": target, "undone": [], "skipped": [], "message": "No writes found for this session."}

    undone = []
    skipped = []

    for entry in reversed(entries):
        op = entry["op"]
        uuid = entry["uuid"]
        pre = entry.get("pre_state") or {}
        args = entry.get("args") or {}
        try:
            if op == "add-todo":
                _as.trash_todo(uuid)
                undone.append({"op": op, "uuid": uuid, "action": "trashed"})
            elif op in ("add-project", "add-area"):
                # Best-effort: try to delete the created project/area
                try:
                    _as.run(f'tell application "Things3"\n    delete to do id "{_as.esc(uuid)}"\nend tell')
                    undone.append({"op": op, "uuid": uuid, "action": "deleted"})
                except Exception as e:
                    skipped.append({"op": op, "uuid": uuid, "reason": str(e)})
            elif op == "update":
                # Restore pre-state fields
                _as.update_todo(
                    uuid=uuid,
                    title=pre.get("title"),
                    notes=pre.get("notes"),
                    when=pre.get("start_date"),
                    deadline=pre.get("deadline"),
                    move_to=pre.get("project_title") or pre.get("area_title"),
                )
                undone.append({"op": op, "uuid": uuid, "action": "restored"})
            elif op == "complete":
                _as.reopen_todo(uuid)
                undone.append({"op": op, "uuid": uuid, "action": "reopened"})
            elif op == "cancel":
                _as.reopen_todo(uuid)
                undone.append({"op": op, "uuid": uuid, "action": "reopened"})
            elif op == "reopen":
                prev_status = pre.get("status", "incomplete")
                if prev_status == "completed":
                    _as.complete_todo(uuid)
                elif prev_status == "canceled":
                    _as.cancel_todo(uuid)
                undone.append({"op": op, "uuid": uuid, "action": f"restored to {prev_status}"})
            elif op == "trash":
                prev_list = pre.get("project_title") or pre.get("area_title")
                _as.untrash_todo(uuid, move_to=prev_list)
                undone.append({"op": op, "uuid": uuid, "action": "untrashed"})
            else:
                skipped.append({"op": op, "uuid": uuid, "reason": "unknown op"})
        except Exception as e:
            skipped.append({"op": op, "uuid": uuid, "reason": str(e)})

    return {
        "session": target,
        "undone": undone,
        "skipped": skipped,
        "message": f"Reversed {len(undone)} write(s). {len(skipped)} could not be reversed.",
    }


# ------------------------------------------------------------------
# Internal: URL scheme add with UUID recovery
# ------------------------------------------------------------------

def _add_todo_via_url_scheme(title: str, notes: str, when: str, deadline: str,
                              tags: list, list_name: str, checklist: list) -> str:
    """
    Create a to-do with native checklist items via the Things URL scheme.
    Returns the UUID, recovered from the DB by timestamp.
    """
    params = {"title": title}
    if notes:
        params["notes"] = notes
    if when:
        params["when"] = when
    if deadline:
        params["deadline"] = deadline
    if tags:
        params["tags"] = ",".join(tags)
    if list_name:
        params["list"] = list_name
    if checklist:
        params["checklist-items"] = "\n".join(checklist)

    url = "things:///add?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)

    # Record timestamp before creation
    before = time.time() - 1.0  # 1-second buffer for clock skew

    subprocess.run(["open", url], check=True)
    time.sleep(2.0)  # Wait for Things to process the URL

    # Recover UUID from DB: newest todo with this title created after `before`
    db_path = get_db_path()
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        cur = con.cursor()
        cur.execute(
            "SELECT uuid FROM TMTask WHERE title = ? AND creationDate > ? "
            "ORDER BY creationDate DESC LIMIT 1",
            (title, before)
        )
        row = cur.fetchone()
    finally:
        con.close()

    if not row:
        raise RuntimeError(
            f"Created to-do '{title}' via URL scheme but could not recover its UUID. "
            "The to-do was created in Things — check the Inbox."
        )
    return row[0]
