# Write Mechanics

## Overview

All writes except `add-todo --checklist` go through **AppleScript** via `osascript`.
This is the officially supported automation path for Things 3 on macOS.

`add-todo --checklist` uses the **Things URL scheme** (`things:///add?...`) because
AppleScript cannot create native checklist items. The URL scheme `add` command does not
require an auth token.

## AppleScript write operations

| Operation | AppleScript mechanism |
|-----------|----------------------|
| `add-todo` (no checklist) | `make new to do with properties {...}` → returns `id` |
| `add-project` | `make new project with properties {...}` → returns `id` |
| `add-area` | `make new area with properties {...}` → returns `id` |
| `update` | `set name/notes/due date/tag names of to do id "UUID"` |
| `update --when` | `schedule to do id "UUID" for <date>` or `move ... to list "Someday"` |
| `update --move-to` | `move to do id "UUID" to first project/area whose name is "..."` |
| `complete` | `set status of to do id "UUID" to completed` |
| `cancel` | `set status of to do id "UUID" to canceled` |
| `reopen` | `set status of to do id "UUID" to open` |
| `trash` | `delete to do id "UUID"` (moves to Trash; recoverable) |

## String escaping

All string values are passed through `esc()` before embedding in AppleScript double-quoted
strings. It handles: backslash, double-quote, newline (`\n`), carriage return (`\r`), and
tab (`\t`). Multi-line notes round-trip correctly.

## Tag pre-creation

Things' `set tag names` does **not** auto-create tags — assigning an unknown tag silently
does nothing. The CLI emits AppleScript to create any missing tags before setting them:

```applescript
if not (exists tag named "newtag") then make new tag with properties {name:"newtag"}
set tag names of newTodo to {"newtag"}
```

This applies to both `add-todo --tags` and `update --add-tags`.

## URL scheme: native checklists

When `--checklist "item1;item2"` is passed to `add-todo`, the CLI:
1. Notes the current timestamp.
2. Opens `things:///add?title=...&checklist-items=item1%0aitem2&...` via `open`.
3. Things briefly takes focus to process the URL.
4. Polls the DB every 250ms for up to 5 seconds until the new item's UUID appears.
5. Returns the recovered UUID.

**Things may flash to focus briefly** during checklist creation. This is unavoidable
with the URL scheme approach. Use `--notes-checklist` to suppress this (uses markdown
checkboxes in the notes field instead; no focus switch).

## Auth token

The Things URL scheme auth token is **only required for `update` and `update-project`**
URL scheme commands. Since this CLI uses AppleScript for all updates, **no token is
needed**. The one unsupported operation is editing the native checklist of an
*already-existing* to-do — there's no AppleScript API and updating via URL scheme
requires the token. Workaround: `update --notes` to add items as markdown checkboxes.

## macOS Automation permission

The first write triggers a macOS consent prompt:
> "Claude Code" wants to control "Things3". Allow?

Click **OK**. If you accidentally denied it, go to:
System Settings → Privacy & Security → Automation → Claude Code → Things3 → enable.

## Known limitations

- **`--when evening`**: Things' "Evening" is a UI flag not exposed to AppleScript.
  The CLI schedules the item for today instead. Set Evening manually in the app if needed.
- **Editing native checklists on existing todos**: not supported (needs auth token for
  URL scheme update). Workaround: use `update --notes` with markdown checkboxes.
- **Recurring tasks**: reads return only non-recurring tasks (this is `things.py`'s default).
  Recurrence rules are not modifiable via this CLI.
- **`--move-to` by name**: If two projects/areas share a name, the first match wins.
  Use the exact name shown in Things, or rename to disambiguate.
