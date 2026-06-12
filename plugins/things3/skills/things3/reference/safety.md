# Safety: Backup, Restore, and Undo

## Two layers of protection

1. **DB snapshot** — a consistent point-in-time copy of the entire Things database,
   taken before the first write of each day. Full restore is guided (Things Cloud aware).

2. **Operation-level undo journal** — every CLI write is logged with its pre-state.
   `undo-session` replays the journal in reverse and issues compensating AppleScript
   commands. Granular, sync-safe, and instant.

Use the **undo journal** for everyday mistakes (wrong move, accidental complete).
Use the **DB snapshot** when the journal can't help (many destructive changes, or
changes made outside this CLI that you want to roll back).

## Backup

```bash
python3 "$SKILL_DIR/bin/things" backup
```

- Creates a consistent snapshot using SQLite's online-backup API — **no app quit needed**.
- Saved to `~/.things3-claude/backups/<timestamp>/main.sqlite`.
- The first write of each day auto-triggers a backup if none exists for today.
- Things also keeps its own daily backups in the container (`ThingsData-*/Backups/`).

```bash
python3 "$SKILL_DIR/bin/things" list-backups
```

## Restore (guided — do NOT skip steps)

```bash
python3 "$SKILL_DIR/bin/things" restore [<timestamp>]
```

This prints step-by-step instructions. The short version:

1. **Turn Things Cloud OFF** in Things → Settings → Things Cloud.
2. **Quit Things** (Cmd+Q).
3. **Copy backup file** over `Things Database.thingsdatabase/main.sqlite`.
4. **Reopen Things**. Verify your data.
5. If Things Cloud was ON: re-enable it. When prompted, choose
   **"Keep only the to-dos from this device"** — NOT "Keep to-dos from Things Cloud".
6. If the restore looks wrong, reverse it: the current DB was backed up to
   `<db-path>.before-restore` by the restore instructions.

**The most common mistake:** reconnecting to Things Cloud and choosing the wrong option,
which silently overwrites your restore with the cloud data.

## Undo session

```bash
python3 "$SKILL_DIR/bin/things" undo-session
python3 "$SKILL_DIR/bin/things" undo-session --date 2026-06-11  # specific day
python3 "$SKILL_DIR/bin/things" list-sessions                   # available sessions
```

The journal is stored at `~/.things3-claude/sessions/YYYY-MM-DD.jsonl`.
Each entry records: timestamp, operation type, UUID, pre-state (captured before the write).

### What undo can reverse

| Operation     | Compensating action |
|--------------|---------------------|
| `add-todo`   | trash the created item |
| `add-project`| delete the created project |
| `add-area`   | delete the created area |
| `update`     | restore pre-state title, notes, when, tags, project/area |
| `complete`   | reopen |
| `cancel`     | reopen |
| `reopen`     | re-complete or re-cancel (restores previous status) |
| `trash`      | untrash and restore to previous project/area |

### What undo cannot reverse

- Checklist items created via URL scheme (the checklist is on the item; only the item can be trashed)
- Changes made directly in the Things app (not via this CLI) — use DB restore for those
- Tags added by Things automatically (e.g. auto-tag rules)

The undo output reports anything that could not be reversed with a reason.

## ~/.things3-claude/ layout

```
~/.things3-claude/
  backups/
    2026-06-12T14-30-00-auto/
      main.sqlite       ← DB snapshot
      meta.json         ← timestamp, path, size
  sessions/
    2026-06-12.jsonl    ← write journal (one line per operation)
    2026-06-11.jsonl
```

This directory is never committed to the repo (it contains personal data).
