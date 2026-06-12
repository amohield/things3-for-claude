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
    return s.replace("\\", "\\\\").replace('"', '\\"')


def as_list_literal(items: list) -> str:
    """Convert Python list of strings to AppleScript list literal, e.g. {"a", "b"}."""
    quoted = ", ".join(f'"{esc(item)}"' for item in items)
    return "{" + quoted + "}"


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
        # Evening is a Things UI concept; scheduling for today is closest AS equivalent
        return "current date"
    try:
        d = datetime.date.fromisoformat(when)
        month_names = [
            "January", "February", "March", "April", "May", "June",
            "July", "August", "September", "October", "November", "December"
        ]
        return f'date "{month_names[d.month - 1]} {d.day}, {d.year}"'
    except ValueError:
        raise ValueError(
            f"Invalid --when value: {when!r}. "
            "Use: today, tomorrow, evening, anytime, someday, or YYYY-MM-DD"
        )


def as_deadline_expr(deadline: str) -> str:
    """Map a YYYY-MM-DD deadline string to an AppleScript date expression."""
    try:
        d = datetime.date.fromisoformat(deadline)
        month_names = [
            "January", "February", "March", "April", "May", "June",
            "July", "August", "September", "October", "November", "December"
        ]
        return f'date "{month_names[d.month - 1]} {d.day}, {d.year}"'
    except ValueError:
        raise ValueError(f"Invalid --deadline value: {deadline!r}. Use YYYY-MM-DD.")


# ------------------------------------------------------------------
# High-level write operations
# ------------------------------------------------------------------

def add_todo(title: str, notes: str = None, when: str = None,
             deadline: str = None, tags: list = None, list_name: str = None) -> str:
    """Create a to-do via AppleScript. Returns the new item's UUID."""
    lines = ['tell application "Things3"']
    lines.append(f'    set newTodo to make new to do with properties {{name: "{esc(title)}"}}'
    )

    if notes:
        lines.append(f'    set notes of newTodo to "{esc(notes)}"')
    if deadline:
        lines.append(f'    set due date of newTodo to {as_deadline_expr(deadline)}')
    if tags:
        lines.append(f'    set tag names of newTodo to {as_list_literal(tags)}')
    if when:
        _apply_when(lines, "newTodo", when)
    if list_name:
        _move_to_list(lines, "newTodo", list_name)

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
                add_tags: list = None, remove_tags: list = None,
                move_to: str = None) -> None:
    """Update an existing to-do via AppleScript."""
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
        lines.append(
            f'    set tag names of theTodo to (tag names of theTodo) & {as_list_literal(add_tags)}'
        )
    if remove_tags:
        remove_set = as_list_literal(remove_tags)
        lines.append(
            f'    set currentTags to tag names of theTodo\n'
            f'    set newTags to {{}}\n'
            f'    repeat with t in currentTags\n'
            f'        if {remove_set} does not contain (t as text) then\n'
            f'            set newTags to newTags & {{t as text}}\n'
            f'        end if\n'
            f'    end repeat\n'
            f'    set tag names of theTodo to newTags'
        )
    if when is not None:
        _apply_when(lines, "theTodo", when)
    if move_to is not None:
        _move_to_list(lines, "theTodo", move_to)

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


def untrash_todo(uuid: str, move_to: str = None) -> None:
    """Restore a trashed to-do, optionally to a named project/area."""
    lines = ['tell application "Things3"']
    lines.append(f'    set theTodo to to do id "{esc(uuid)}"')
    if move_to:
        _move_to_list(lines, "theTodo", move_to)
    else:
        lines.append('    move theTodo to list "Anytime"')
    lines.append('end tell')
    run("\n".join(lines))


# ------------------------------------------------------------------
# Internal helpers
# ------------------------------------------------------------------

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


def _move_to_list(lines: list, var: str, list_name: str) -> None:
    """Append AppleScript lines to move `var` to a named project or area."""
    lines.append(
        f'    try\n'
        f'        move {var} to first project whose name is "{esc(list_name)}"\n'
        f'    on error\n'
        f'        try\n'
        f'            move {var} to first area whose name is "{esc(list_name)}"\n'
        f'        on error\n'
        f'            -- list not found; leave item in current location\n'
        f'        end try\n'
        f'    end try'
    )
