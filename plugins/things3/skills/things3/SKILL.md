---
name: things3
description: >
  Use this skill when the user wants to interact with Things 3: grooming the inbox,
  filing or updating to-dos, running a GTD weekly review, managing projects and areas,
  working with tags, or archiving items out of Things. Trigger phrases include "Things",
  "inbox", "to-do", "GTD review", "weekly review", "groom", "file this", "add to Things",
  "Things 3", or any request to read, create, update, complete, or organize tasks.
version: 1.0.0
---

# Things 3 Skill

Interact with the user's Things 3 database from Claude Code via a CLI.
Reads query the local SQLite DB directly (fast, no app interaction).
Writes go through AppleScript (officially supported; returns UUIDs).

## CLI

The CLI lives at `bin/things` relative to this file's directory.

```
# Resolve SKILL_DIR at runtime
SKILL_DIR=$(dirname "$(realpath "${BASH_SOURCE[0]}")")   # if sourced
# Or detect via: find ~/.claude -name SKILL.md -path "*/things3/*" -print -quit | xargs dirname
```

Run every command as:
```
python3 "$SKILL_DIR/bin/things" <command> [options]
```

## SAFETY RULE

**Before the first write of any session, run:**
```
python3 "$SKILL_DIR/bin/things" backup
```
This snapshots the DB. If anything goes wrong, run:
```
python3 "$SKILL_DIR/bin/things" undo-session          # reverse today's writes
python3 "$SKILL_DIR/bin/things" restore               # print guided DB restore steps
```

## Command cheat-sheet

### Reads (no side effects)
```
counts                          # item counts per list — start every review here
inbox                           # list inbox items
today                           # list today's items
upcoming / anytime / someday    # list by bucket
logbook                         # completed + canceled
list-trash                      # items in trash
todos [--project UUID] [--area UUID] [--tag TAG] [--status incomplete|completed|canceled]
projects [--area UUID]
areas
tags
get <UUID>                      # full detail: notes, checklist, tags, dates
search <query>                  # full-text over titles and notes
```

### Writes (logged to session journal; auto-backup on first write of the day)
```
add-todo --title "..." [--notes "..."] [--when today|tomorrow|evening|anytime|someday|YYYY-MM-DD]
         [--deadline YYYY-MM-DD] [--tags tag1,tag2] [--list "Project or Area Name"]
         [--checklist "item1;item2"]      # native checklist items (brief focus switch)
         [--notes-checklist]             # use markdown checkboxes in notes instead

add-project --title "..." [--area "Area Name"] [--notes "..."] [--when ...]
add-area    --title "..."

update <UUID> [--title "..."] [--notes "..."] [--when ...] [--deadline YYYY-MM-DD|""]
              [--add-tags tag1,tag2] [--remove-tags tag1,tag2] [--move-to "Name"]

complete <UUID>    cancel <UUID>    reopen <UUID>    trash <UUID>
```

### Safety
```
backup                          # snapshot DB now → ~/.things3-claude/backups/
list-backups                    # list available snapshots
restore [timestamp]             # print guided restore instructions (Things Cloud aware)
undo-session [--date YYYY-MM-DD]  # reverse all writes from today (or a given date)
list-sessions                   # list available undo sessions
```

## Workflow playbooks

See `reference/workflows.md` for step-by-step playbooks:
- **Inbox grooming** — read, converse, file
- **Weekly GTD review** — counts → stale items → priorities → schedule
- **Ideas archive** — read Ideas area, write markdown, trash after confirmation

See `reference/data-model.md` for field names, status codes, date formats.
See `reference/writes.md` for AppleScript mechanics and known limitations.
See `reference/safety.md` for backup/restore and undo details.

## Key conventions

- Always use UUIDs (not names) when passing items between commands.
- Prefer `--move-to` over recreating items when filing.
- Create new projects/areas conservatively — ask the user first.
- `--add-tags` appends; existing tags are preserved. Use `--remove-tags` to remove specific ones.
- Confirm before `trash` and before bulk operations.
- `--checklist` creates native Things checklist items (requires Things to briefly take focus).
  Use `--notes-checklist` for a quieter alternative.
