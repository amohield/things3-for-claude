"""
Write operations for Things 3.

Routing:
  add-todo (no checklist) → AppleScript → UUID returned directly
  add-todo (with checklist) → Things URL scheme + UUID recovery from DB
  all other writes → AppleScript

Every write takes a gzipped snapshot first; snapshot failure aborts with no mutation.
UUID-targeting writes require expect_title for safety verification.
"""

import os
import sqlite3
import subprocess
import sys
import time
import urllib.parse

_SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _SKILL_DIR)
sys.path.insert(0, os.path.join(_SKILL_DIR, "vendor"))

from lib import applescript as _as
from lib import backup as _backup
from lib import history as _history
from lib.config import get_db_path
import things


def _pre_write(op: str, args: dict) -> None:
    """Snapshot the DB before every write. Propagates failure — no mutation on snapshot error."""
    try:
        _backup.snapshot(op, args)
    except Exception as err:
        raise RuntimeError(
            f"Aborting {op}: pre-write snapshot failed — {err}. No changes made."
        )


def _verify_title(uuid: str, expect_title: str) -> dict:
    """Abort if uuid is unknown or title doesn't match expect_title (case-insensitive trim).
    Returns the item dict so callers can reuse it without a second DB fetch."""
    item = things.get(uuid, filepath=get_db_path())
    if not item:
        raise ValueError(f"No item found with uuid {uuid!r}.")
    actual = (item.get("title") or "").strip()
    if actual.lower() != expect_title.strip().lower():
        raise ValueError(
            f"Title mismatch: --expect-title {expect_title!r} but item {uuid!r} is titled {actual!r}. "
            "Aborting; no changes made."
        )
    return item


def _validate_list_name(name: str) -> str:
    """Check name is a known project or area. Returns 'project' or 'area'. Raises ValueError if not found."""
    from lib import reads
    project_names = {p.get("title", "") for p in reads.projects()}
    if name in project_names:
        return "project"
    area_names = {a.get("title", "") for a in reads.areas()}
    if name in area_names:
        return "area"
    raise ValueError(f"No project or area named {name!r}.")


def _validate_tags(tags: list) -> None:
    """Reject tag names containing commas — Things 3 uses commas as tag separators."""
    if not tags:
        return
    for tag in tags:
        if "," in tag:
            raise ValueError(
                f"Tag name {tag!r} contains a comma. "
                "Things 3 uses commas as tag separators — use separate tag names."
            )


def _compute_remove_tags(current_tags: list, remove_tags: list) -> list:
    """Return current_tags with remove_tags filtered out (case-insensitive)."""
    remove_lower = {t.lower() for t in remove_tags}
    return [t for t in current_tags if t.lower() not in remove_lower]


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
    _validate_tags(tags)
    # Validate when/deadline upfront so both the AppleScript and URL-scheme paths
    # reject bad input with the same error (the URL scheme passes unknown values through silently).
    if when:
        _as.as_date_expr(when)
    if deadline:
        _as.as_deadline_expr(deadline)
    list_kind = None
    if list_name:
        list_kind = _validate_list_name(list_name)
    _pre_write("add-todo", {
        "title": title, "notes": notes, "when": when,
        "deadline": deadline, "tags": tags, "list_name": list_name,
        "checklist": checklist,
    })

    if checklist:
        uuid = _add_todo_via_url_scheme(title, notes, when, deadline, tags, list_name, checklist)
    else:
        uuid = _as.add_todo(title=title, notes=notes, when=when,
                            deadline=deadline, tags=tags,
                            list_name=list_name, list_kind=list_kind)

    _history.log("add-todo", uuid, {
        "title": title, "notes": notes, "when": when,
        "deadline": deadline, "tags": tags, "list_name": list_name,
        "checklist": checklist,
    })
    return {"uuid": uuid, "title": title}


def add_project(title: str, area: str = None, notes: str = None,
                when: str = None) -> dict:
    """Create a project. Returns {"uuid": ..., "title": ...}."""
    _pre_write("add-project", {"title": title, "area": area, "notes": notes, "when": when})
    uuid = _as.add_project(title=title, area=area, notes=notes, when=when)
    _history.log("add-project", uuid, {"title": title, "area": area, "notes": notes, "when": when})
    return {"uuid": uuid, "title": title}


def add_area(title: str) -> dict:
    """Create an area. Returns {"uuid": ..., "title": ...}."""
    _pre_write("add-area", {"title": title})
    uuid = _as.add_area(title=title)
    _history.log("add-area", uuid, {"title": title})
    return {"uuid": uuid, "title": title}


# ------------------------------------------------------------------
# Update operations
# ------------------------------------------------------------------

def update(uuid: str, expect_title: str, title: str = None, notes: str = None,
           when: str = None, deadline: str = None,
           add_tags: list = None, remove_tags: list = None,
           move_to: str = None) -> dict:
    """Update a to-do. Returns {"uuid": ..., "updated": [list of changed fields]}."""
    _validate_tags(add_tags)
    item_data = _verify_title(uuid, expect_title)  # returns item; reuse below to avoid re-fetch
    move_to_kind = None
    if move_to is not None:
        move_to_kind = _validate_list_name(move_to)

    # Pre-compute tag removal in Python using the already-fetched item to avoid a second DB call
    # and eliminate the race where a re-fetch could return None and wipe all tags.
    set_tags = None
    if remove_tags:
        current_tags = item_data.get("tags") or []
        set_tags = _compute_remove_tags(current_tags, remove_tags)

    _pre_write("update", {
        "uuid": uuid, "expect_title": expect_title, "title": title, "notes": notes,
        "when": when, "deadline": deadline, "add_tags": add_tags,
        "remove_tags": remove_tags, "move_to": move_to,
    })

    _as.update_todo(uuid=uuid, title=title, notes=notes, when=when,
                    deadline=deadline, add_tags=add_tags,
                    set_tags=set_tags, move_to=move_to, move_to_kind=move_to_kind)

    updated = [k for k, v in {
        "title": title, "notes": notes, "when": when,
        "deadline": deadline, "add_tags": add_tags,
        "remove_tags": remove_tags, "move_to": move_to,
    }.items() if v is not None]

    _history.log("update", uuid, {
        "expect_title": expect_title, "title": title, "notes": notes, "when": when,
        "deadline": deadline, "add_tags": add_tags, "remove_tags": remove_tags,
        "move_to": move_to,
    })
    return {"uuid": uuid, "updated": updated}


def complete(uuid: str, expect_title: str) -> dict:
    """Mark a to-do as complete."""
    _verify_title(uuid, expect_title)
    _pre_write("complete", {"uuid": uuid, "expect_title": expect_title})
    _as.complete_todo(uuid)
    _history.log("complete", uuid, {"expect_title": expect_title})
    return {"uuid": uuid, "status": "completed"}


def cancel(uuid: str, expect_title: str) -> dict:
    """Mark a to-do as canceled."""
    _verify_title(uuid, expect_title)
    _pre_write("cancel", {"uuid": uuid, "expect_title": expect_title})
    _as.cancel_todo(uuid)
    _history.log("cancel", uuid, {"expect_title": expect_title})
    return {"uuid": uuid, "status": "canceled"}


def reopen(uuid: str, expect_title: str) -> dict:
    """Reopen a completed or canceled to-do."""
    _verify_title(uuid, expect_title)
    _pre_write("reopen", {"uuid": uuid, "expect_title": expect_title})
    _as.reopen_todo(uuid)
    _history.log("reopen", uuid, {"expect_title": expect_title})
    return {"uuid": uuid, "status": "incomplete"}


def trash(uuid: str, expect_title: str) -> dict:
    """Move a to-do to Trash."""
    _verify_title(uuid, expect_title)
    _pre_write("trash", {"uuid": uuid, "expect_title": expect_title})
    _as.trash_todo(uuid)
    _history.log("trash", uuid, {"expect_title": expect_title})
    return {"uuid": uuid, "trashed": True}


# ------------------------------------------------------------------
# Internal: URL scheme add with UUID recovery
# ------------------------------------------------------------------

def _add_todo_via_url_scheme(title: str, notes: str, when: str, deadline: str,
                              tags: list, list_name: str, checklist: list) -> str:
    """
    Create a to-do with native checklist items via the Things URL scheme.
    Returns the UUID, recovered from the DB by polling for up to ~10 seconds.

    The extended timeout handles a cold Things 3 launch (app needs a few seconds
    to start and flush the new row). The initial 1-second sleep prevents hammering
    the DB before Things has had any time to process the URL.

    Note: if two identical titles are created within the same second, the newest
    matching row is returned (ambiguous but unavoidable with timestamp recovery).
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

    before = time.time() - 1.0  # 1-second buffer for clock skew

    subprocess.run(["open", url], check=True)

    # Initial pause to give Things time to launch and process the URL
    # before we start hammering the DB with read queries.
    time.sleep(1.0)

    db_path = get_db_path()
    deadline_ts = time.time() + 10.0
    while time.time() < deadline_ts:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        try:
            cur = con.cursor()
            cur.execute(
                "SELECT uuid FROM TMTask WHERE title = ? AND creationDate > ? "
                "ORDER BY creationDate DESC LIMIT 1",
                (title, before),
            )
            row = cur.fetchone()
        finally:
            con.close()
        if row:
            return row[0]
        time.sleep(0.25)

    raise RuntimeError(
        f"Created to-do '{title}' via URL scheme but could not recover its UUID within 10s. "
        "The to-do was created in Things — check the Inbox."
    )
