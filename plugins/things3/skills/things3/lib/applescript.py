"""AppleScript builders and execution helpers for Things 3 writes."""

import datetime
import subprocess


def run(script: str) -> str:
    """Execute AppleScript, return stdout. Raise RuntimeError on failure."""
    result = subprocess.run(
        ["osascript", "-e", script],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(f"AppleScript error: {result.stderr.strip()}")
    return result.stdout.strip()


def esc(s: str) -> str:
    """Escape a string for AppleScript double-quoted context."""
    return (s.replace("\\", "\\\\").replace('"', '\\"')
             .replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t"))


def as_list_literal(items: list) -> str:
    """Convert Python list of strings to AppleScript list literal, e.g. {"a", "b"}."""
    quoted = ", ".join(f'"{esc(item)}"' for item in items)
    return "{" + quoted + "}"


def _iso_to_as_date(iso: str) -> str:
    """Convert a YYYY-MM-DD string to an AppleScript date literal. Raises ValueError on bad input."""
    d = datetime.date.fromisoformat(iso)
    months = [
        "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December",
    ]
    return f'date "{months[d.month - 1]} {d.day}, {d.year}"'


def as_date_expr(when: str) -> str:
    """
    Map a --when string to an AppleScript expression string.

    Returns None for 'anytime' and 'someday' (handled via list movement).
    """
    w = when.lower()
    if w in ("anytime", "someday"):
        return None
    if w == "today":
        return "current date"
    if w == "tomorrow":
        return "((current date) + (1 * days))"
    if w in ("evening", "tonight"):
        return "current date"
    try:
        return _iso_to_as_date(when)
    except ValueError:
        raise ValueError(
            f"Invalid --when value: {when!r}. "
            "Use: today, tomorrow, evening, anytime, someday, or YYYY-MM-DD"
        )


def as_deadline_expr(deadline: str) -> str:
    """Map a YYYY-MM-DD deadline string to an AppleScript date expression."""
    try:
        return _iso_to_as_date(deadline)
    except ValueError:
        raise ValueError(f"Invalid --deadline value: {deadline!r}. Use YYYY-MM-DD.")


# ------------------------------------------------------------------
# High-level write operations
# ------------------------------------------------------------------

def add_todo(title: str, notes: str = None, when: str = None,
             deadline: str = None, tags: list = None,
             list_name: str = None, list_kind: str = None) -> str:
    """Create a to-do via AppleScript. Returns the new item's UUID.

    list_kind: 'project' or 'area' — required when list_name is set.
    """
    lines = ['tell application "Things3"']
    lines.append(f'    set newTodo to make new to do with properties {{name: "{esc(title)}"}}')

    if notes:
        lines.append(f'    set notes of newTodo to "{esc(notes)}"')
    if deadline:
        lines.append(f'    set due date of newTodo to {as_deadline_expr(deadline)}')
    if tags:
        _ensure_tags(lines, tags)
        lines.append(f'    set tag names of newTodo to "{esc(",".join(tags))}"')
    if when:
        _apply_when(lines, "newTodo", when)
    if list_name:
        _move_to_list(lines, "newTodo", list_name, list_kind or "project")

    lines.append('    return id of newTodo')
    lines.append('end tell')
    return run("\n".join(lines))


def add_project(title: str, area: str = None, notes: str = None,
                when: str = None) -> str:
    """Create a project via AppleScript. Returns the new project's UUID."""
    lines = ['tell application "Things3"']
    lines.append(
        f'    set newProject to make new project with properties {{name: "{esc(title)}"}}'
    )

    if notes:
        lines.append(f'    set notes of newProject to "{esc(notes)}"')
    if when:
        w = when.lower()
        if w not in ("anytime", "someday"):
            date_expr = as_date_expr(when)
            if date_expr:
                lines.append(f'    schedule newProject for {date_expr}')
    if area:
        lines.append(f'    move newProject to area named "{esc(area)}"')

    lines.append('    return id of newProject')
    lines.append('end tell')
    return run("\n".join(lines))


def add_area(title: str) -> str:
    """Create an area via AppleScript. Returns the new area's UUID."""
    script = (
        f'tell application "Things3"\n'
        f'    set newArea to make new area with properties {{name: "{esc(title)}"}}\n'
        f'    return id of newArea\n'
        f'end tell'
    )
    return run(script)


def update_todo(uuid: str, title: str = None, notes: str = None,
                when: str = None, deadline: str = None,
                add_tags: list = None, set_tags: list = None,
                move_to: str = None, move_to_kind: str = None) -> None:
    """Update an existing to-do via AppleScript.

    add_tags: append these tags (auto-created if missing).
    set_tags: replace tag names entirely with this list (used by remove_tags logic in writes.py).
    move_to_kind: 'project' or 'area' — required when move_to is set.
    """
    lines = ['tell application "Things3"']
    lines.append(f'    set theTodo to to do id "{esc(uuid)}"')

    if title is not None:
        lines.append(f'    set name of theTodo to "{esc(title)}"')
    if notes is not None:
        lines.append(f'    set notes of theTodo to "{esc(notes)}"')
    if deadline is not None:
        if deadline == "":
            lines.append('    set due date of theTodo to missing value')
        else:
            lines.append(f'    set due date of theTodo to {as_deadline_expr(deadline)}')
    if add_tags:
        _ensure_tags(lines, add_tags)
        add_str = esc(",".join(add_tags))
        lines.append(
            f'    if (tag names of theTodo) is "" then\n'
            f'        set tag names of theTodo to "{add_str}"\n'
            f'    else\n'
            f'        set tag names of theTodo to (tag names of theTodo) & ",{add_str}"\n'
            f'    end if'
        )
    if set_tags is not None:
        if set_tags:
            _ensure_tags(lines, set_tags)
            lines.append(f'    set tag names of theTodo to "{esc(",".join(set_tags))}"')
        else:
            lines.append('    set tag names of theTodo to ""')
    if when is not None:
        _apply_when(lines, "theTodo", when)
    if move_to is not None:
        _move_to_list(lines, "theTodo", move_to, move_to_kind or "project")

    lines.append('end tell')
    run("\n".join(lines))


def complete_todo(uuid: str) -> None:
    run(
        f'tell application "Things3"\n'
        f'    set status of to do id "{esc(uuid)}" to completed\n'
        f'end tell'
    )


def cancel_todo(uuid: str) -> None:
    run(
        f'tell application "Things3"\n'
        f'    set status of to do id "{esc(uuid)}" to canceled\n'
        f'end tell'
    )


def reopen_todo(uuid: str) -> None:
    run(
        f'tell application "Things3"\n'
        f'    set status of to do id "{esc(uuid)}" to open\n'
        f'end tell'
    )


def trash_todo(uuid: str) -> None:
    """Move a to-do to Trash (Things keeps it recoverable)."""
    run(
        f'tell application "Things3"\n'
        f'    delete to do id "{esc(uuid)}"\n'
        f'end tell'
    )


# ------------------------------------------------------------------
# Internal helpers
# ------------------------------------------------------------------

def _ensure_tags(lines: list, tags: list) -> None:
    """Emit AppleScript to create any tags that don't already exist."""
    for tag in tags:
        lines.append(
            f'    if not (exists tag named "{esc(tag)}") then '
            f'make new tag with properties {{name:"{esc(tag)}"}}'
        )


def _apply_when(lines: list, var: str, when: str) -> None:
    """Append AppleScript lines to schedule `var` according to `when`."""
    w = when.lower()
    if w == "someday":
        lines.append(f'    move {var} to list "Someday"')
    elif w == "anytime":
        lines.append(f'    move {var} to list "Anytime"')
    else:
        date_expr = as_date_expr(when)
        if date_expr:
            lines.append(f'    schedule {var} for {date_expr}')


def _move_to_list(lines: list, var: str, list_name: str, kind: str) -> None:
    """Append AppleScript to file `var` under a named project or area.

    kind must be 'project' or 'area' — resolved by writes.py before this is called,
    so no fallback try/on-error needed here.
    """
    if kind == "project":
        lines.append(f'    set project of {var} to project named "{esc(list_name)}"')
    else:
        lines.append(f'    set area of {var} to area named "{esc(list_name)}"')
